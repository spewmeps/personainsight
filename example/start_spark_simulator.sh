#!/usr/bin/env bash
# Linux / WSL2. Manage the example writer independently of the sync worker.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
umask 077
base=.runtime/spark-writer
script=example/spark_simulator.py
fail() { echo "$*" >&2; exit 1; }
action=${1:-start}
if (($#)); then shift; fi
case "$action" in
  help|-h|--help)
    cat <<HELP
bash $(printf %q "$0") [start|stop|restart|status|logs|config|once|dry-run]
不带参数时立即后台启动。logs 持续显示日志，Ctrl+C 退出查看。
config 查看配置，config --interval 120 --batch-size 5 保存执行间隔（秒）和每轮人数。
运行中修改配置后请 restart。once 写一批，dry-run 仅预览。
HELP
    exit ;;
  start|stop|restart|status|logs|config|once|dry-run) ;;
  *) fail "未知命令 $action，请使用 --help" ;;
esac
if [[ $action != config && $# != 0 ]]; then fail "请使用 config 设置参数，详见 --help"; fi
if [[ $action == logs ]]; then
  [[ -f $base.log ]] || fail "暂无日志"
  exec tail -n 60 -F "$base.log"
fi
mkdir -p .runtime
exec 9>"$base.lock"
flock -w 10 9 || fail "其他管理命令正在执行"

running() {
  [[ -s $base.pid ]] || return 1
  pid=$(<"$base.pid")
  [[ $pid =~ ^[1-9][0-9]*$ ]] || fail "PID 文件无效，请检查 $base.pid"
  local -a argv=()
  if [[ $(readlink "/proc/$pid/cwd" 2>/dev/null) == "$PWD" ]] &&
      mapfile -d '' -t argv < "/proc/$pid/cmdline" &&
      [[ ${argv[1]:-} == -u && ( ${argv[2]:-} == "$script" || ${argv[2]:-} == "$PWD/$script" ) ]]; then
    current_args="${argv[*]:3}"
    return 0
  fi
  if ! kill -0 "$pid" 2>/dev/null || grep -q ') Z ' "/proc/$pid/stat" 2>/dev/null; then
    rm -f "$base.pid"
    return 1
  fi
  fail "PID=$pid 不属于本项目写入进程，请检查 $base.pid"
}

if [[ $action == stop || $action == restart ]]; then
  if running; then
    kill -TERM "$pid"
    for ((i=0;i<50;i++)); do
      if ! running; then break; fi
      sleep 0.1
    done
    if running; then fail "停止超时，PID=$pid"; fi
  fi
  echo "Spark 定时写入已停止"
  if [[ $action == stop ]]; then exit 0; fi
fi

interval=120
size=5
if [[ -f $base.conf ]]; then
  read -r interval size < "$base.conf" || fail "无法读取 $base.conf"
fi
save=0
while (($#)); do
  (($#>=2)) || fail "$1 缺少参数"
  case "$1" in
    --interval) interval=$2 ;;
    --batch-size) size=$2 ;;
    *) fail "未知配置 $1" ;;
  esac
  save=1
  shift 2
done
[[ $interval =~ ^[1-9][0-9]{0,8}$ ]] || fail "间隔应为正整数秒（最多 9 位）"
[[ $size =~ ^([1-9][0-9]?|100)$ ]] || fail "每轮人数应为 1 至 100"
if [[ $action == config || $action == status ]]; then
  if ((save)); then
    printf '%s %s\n' "$interval" "$size" > "$base.conf.tmp"
    mv "$base.conf.tmp" "$base.conf"
    echo "配置已保存，运行中请执行 restart 生效"
  fi
  echo "启动配置：每 $interval 秒写入 $size 人"
  if [[ $action == status ]]; then
    if running; then
      echo "运行中 PID=$pid，当前参数 $current_args"
    else
      echo "已停止"
    fi
    if [[ -f $base.log ]]; then tail -n 2 "$base.log"; fi
  fi
  exit 0
fi

if [[ $action != dry-run ]] && running; then
  if [[ $action == once ]]; then fail "定时写入正在运行，请先停止"; fi
  echo "已在运行，PID=$pid"
  exit 0
fi
if [[ -n ${PYTHON:-} ]]; then
  python_bin=$PYTHON
elif [[ -n ${VIRTUAL_ENV:-} ]]; then
  python_bin=$VIRTUAL_ENV/bin/python
elif [[ -n ${CONDA_PREFIX:-} && ${CONDA_DEFAULT_ENV:-} != base ]]; then
  python_bin=$CONDA_PREFIX/bin/python
elif [[ -x .venv/bin/python ]]; then
  python_bin=.venv/bin/python
else
  python_bin=python3
fi
export PYTHONPATH="$PWD/personainsight-api/src${PYTHONPATH:+:$PYTHONPATH}"
source scripts/database/gaussdb/env.sh "$python_bin"
cmd=("$python_bin" -u "$script" --interval "$interval" --batch-size "$size")
if [[ $action == once || $action == dry-run ]]; then
  exec "${cmd[@]}" "--$action"
fi
nohup setsid "${cmd[@]}" </dev/null >>"$base.log" 2>&1 9>&- &
echo $! > "$base.pid"
sleep 1
if ! running; then
  tail -n 15 "$base.log" >&2
  fail "启动失败，请检查 $base.log"
fi
echo "Spark 写入进程已启动，PID=$pid，每 $interval 秒写入 $size 人"
printf '查看写入结果：bash %q logs\n' "$0"
