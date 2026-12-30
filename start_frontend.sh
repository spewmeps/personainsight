#!/usr/bin/env bash
# Standalone Next.js development server. No Python environment required.
set -Eeuo pipefail
stage=参数检查
trap 'rc=$?; printf "错误：%s失败（第 %s 行，退出码 %s）\n" "$stage" "$LINENO" "$rc" >&2; exit "$rc"' ERR
fail() { printf '错误：%s\n' "$*" >&2; exit 1; }
debug=0
with_api=0
restart=0
action=start
for arg in "$@"; do
  case "$arg" in
    --debug) debug=1 ;;
    --with-api) with_api=1 ;;
    --restart) restart=1 ;;
    --check|--status|--stop|--logs|--foreground)
      [[ $action == start ]] || fail "一次只能指定一个操作"
      action=$arg ;;
    -h|--help)
      echo "用法：bash start_frontend.sh [--debug] [--with-api] [--restart] [--foreground|--check|--status|--logs|--stop]"
      echo "--check 只读检查版本和服务状态。--restart 强制重启前端，加 --with-api 同时重启本机 API。"
      echo "默认后台启动 Next.js，--foreground 前台运行。可设置 MEM0_DASHBOARD_PORT 和 MEM0_API_PORT。"
      exit 0 ;;
    *) fail "未知选项 $arg，请使用 --help" ;;
  esac
done

cd "$(dirname "${BASH_SOURCE[0]}")"
if (( restart )) && [[ $action != start && $action != --foreground ]]; then
  fail "--restart 仅用于启动"
fi
if (( with_api )) && [[ $action != --check ]]; then
  [[ $action == start || $action == --foreground ]] || fail "--with-api 仅用于启动"
  args=(start-api)
  if (( restart )); then args+=(--restart); fi
  if (( debug )); then args+=(--debug); fi
  stage=后端启动与管理员初始化
  bash example/run_demo.sh "${args[@]}"
elif [[ $action == start || $action == --foreground ]]; then
  echo "仅启动前端。需要同时检查或启动 PersonaInsight 后端时请加 --with-api。"
fi
stage=环境检查
# Read only numeric port settings. Never source backend credentials into Node.
read_port() {
  local name=$1 value=${!1:-}
  if [[ -z $value && -f .env ]]; then
    value=$(awk -v key="$name" '
      $0 ~ "^[[:space:]]*(export[[:space:]]+)?" key "[[:space:]]*=" {
        sub(/^[^=]*=[[:space:]]*/, ""); sub(/[[:space:]]*(#.*)?$/, "")
        if ($0 ~ /^"[0-9]+"$/ || $0 ~ /^\047[0-9]+\047$/) $0=substr($0,2,length($0)-2)
        port=$0
      } END {print port}' .env)
  fi
  value=${value:-$2}
  [[ $value =~ ^[1-9][0-9]{0,4}$ ]] && (( value <= 65535 )) || fail "$name 端口无效"
  printf '%s' "$value"
}
port=$(read_port MEM0_DASHBOARD_PORT 28999)
url="http://127.0.0.1:$port"
runtime="$PWD/.runtime"
pidfile="$runtime/frontend-$port.pid"
log="$runtime/frontend-$port.log"
if [[ $action == --logs ]]; then
  [[ -f $log ]] || fail "没有启动日志 $log"
  exec tail -n 80 -F "$log"
fi
if [[ $action == --check ]]; then
  rc=0
  bash example/run_demo.sh check-api || rc=1
  if curl -fsS --noproxy '*' --max-time 5 "$url/api/health" | grep -Eq '"status"[[:space:]]*:[[:space:]]*"ok"'; then
    echo "前端 $url 已就绪"
  else
    echo "前端 $url 未就绪"
    rc=1
  fi
  exit "$rc"
fi
mkdir -p "$runtime"
exec 9>"$runtime/frontend-$port.lock"
flock -w 120 9 || fail "等待前端启动锁超时"
managed() {
  [[ $pid =~ ^[1-9][0-9]*$ && $(readlink "/proc/$pid/cwd") == "$PWD" ]] &&
    grep -Fqxz -- "PERSONA_FRONTEND_PORT=$port" "/proc/$pid/environ" 2>/dev/null
}
ready() {
  curl -fsS --noproxy '*' --max-time 3 "$url/api/health" 2>/dev/null |
    grep -Eq '"status"[[:space:]]*:[[:space:]]*"ok"'
}
cd personainsight-console
pid=""
if [[ -f $pidfile ]]; then pid=$(cat "$pidfile"); fi
if managed; then
  if [[ $action == --stop ]] || (( restart )); then
    kill -TERM "$pid"
    for ((i=0; i<100; i++)); do
      if ! managed; then
        rm -f "$pidfile"
        echo "前端已停止，PID=$pid"
        if [[ $action == --stop ]]; then exit 0; fi
        break
      fi
      sleep 0.2
    done
    if managed; then fail "前端进程仍在退出，PID=$pid，请检查 $log"; fi
  else
    ready || fail "前端进程存在但未就绪，PID=$pid，请检查 $log"
    echo "前端已运行，复用 $url ，PID=$pid，日志 $log"
    exit 0
  fi
fi
rm -f "$pidfile"
case "$action" in
  --stop) echo "该端口没有本脚本启动的前端"; exit 0 ;;
  --status) echo "本脚本管理的前端未运行，端口 $port"; exit 1 ;;
esac
command -v node >/dev/null || fail "未找到 Node.js，请安装 Node.js 22（含 npm）。"
node -e 'const [major, minor] = process.versions.node.split(".").map(Number);
  if (major < 18 || (major === 18 && minor < 18) || (major === 19 && minor < 8)) process.exit(1)' ||
  fail "当前 Node.js $(node -v) 不兼容 Next.js，请使用 Node.js 22。"

cd ..
api_port=$(read_port MEM0_API_PORT 28888)
[[ $port != "$api_port" ]] || fail "前端和后端不能使用同一端口"
cd personainsight-console
frontend=(env -i PATH="$PATH" HOME="$HOME" NEXT_TELEMETRY_DISABLED=1
  NEXT_PUBLIC_API_URL=/mem0-api API_INTERNAL_URL="http://127.0.0.1:$api_port"
  DASHBOARD_URL="http://127.0.0.1:$port")
install_env=("${frontend[@]}" npm_config_manage_package_manager_versions=false)
for key in HTTP_PROXY HTTPS_PROXY NO_PROXY http_proxy https_proxy no_proxy NODE_EXTRA_CA_CERTS npm_config_registry NPM_CONFIG_REGISTRY; do
  if [[ -n ${!key:-} ]]; then install_env+=("$key=${!key}"); fi
done

echo "[1/3] 检查 Node.js 和 pnpm"
if command -v pnpm >/dev/null && version=$("${install_env[@]}" pnpm --version) && [[ $version == 10.* ]]; then
  manager=(pnpm)
else
  command -v npm >/dev/null || fail "未找到 pnpm 10 或 npm，请安装 Node.js 22（含 npm）。"
  package=$(node -p "require('./package.json').packageManager")
  echo "使用 npm 临时运行 $package，首次运行需要下载。"
  manager=(npm exec --yes --package="$package" -- pnpm)
  version=$("${install_env[@]}" "${manager[@]}" --version)
fi
options=(install --frozen-lockfile)
if (( debug )); then
  printf '[debug] 目录=%s Node=%s (%s) pnpm=%s\n' "$PWD" "$(node -v)" "$(command -v node)" "$version"
  printf '[debug] /mem0-api 转发到 http://127.0.0.1:%s\n' "$api_port"
  options+=(--reporter=append-only --loglevel=debug)
  frontend+=(NODE_OPTIONS=--trace-warnings)
fi
stage=前端依赖安装
echo "[2/3] pnpm ${options[*]}"
"${install_env[@]}" "${manager[@]}" "${options[@]}"
stage=前端启动
[[ -x node_modules/.bin/next ]] || fail "缺少 node_modules/.bin/next，请检查上方安装日志。"
# Next dev can return zero on EADDRINUSE. Fail explicitly before launching.
"${frontend[@]}" node - "$port" <<'JS'
const port = Number(process.argv[2]);
const server = require("node:net").createServer();
server.on("error", err => {
  console.error("无法监听前端端口", err.message);
  if (err.code === "EADDRINUSE") console.error("请停止已有服务，或设置 MEM0_DASHBOARD_PORT 更换端口。");
  process.exitCode = 1;
});
server.listen(port, "127.0.0.1", () => server.close());
JS
command=(node ./node_modules/next/dist/bin/next dev -H 127.0.0.1 -p "$port")
if [[ $action == --foreground ]]; then
  echo "[3/3] 前台启动 $url ，按 Ctrl+C 停止"
  exec "${frontend[@]}" "${command[@]}" 9>&-
fi
for tool in nohup setsid curl; do
  command -v "$tool" >/dev/null || fail "缺少命令 $tool"
done
echo "[3/3] 后台启动 $url ，日志 $log"
nohup setsid "${frontend[@]}" PERSONA_FRONTEND_PORT="$port" "${command[@]}"   9>&- </dev/null >"$log" 2>&1 &
pid=$!
printf '%s\n' "$pid" >"$pidfile"
deadline=$((SECONDS + 120))
while kill -0 "$pid" 2>/dev/null && (( SECONDS < deadline )); do
  if ready && managed; then
    if (( debug )); then tail -n 30 "$log"; fi
    echo "前端已就绪 $url ，PID=$pid。脚本退出后服务继续运行。"
    echo "查看日志：bash start_frontend.sh --logs"
    echo "停止服务：bash start_frontend.sh --stop"
    exit 0
  fi
  sleep 1
done
if managed; then kill -TERM "$pid"; fi
rm -f "$pidfile"
tail -n 60 "$log" >&2
fail "前端启动失败或等待就绪超时，请检查 $log"
