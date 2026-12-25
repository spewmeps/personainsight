#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
if [[ -n ${1:-} ]]; then export MEM0_DASHBOARD_PORT="$1"; fi
export PERSONA_DEMO=1
source ./scripts/dev/launch_env.sh
load_launch_env stack
mkdir -p .runtime
chmod 711 .runtime
umask 077
exec 9>.runtime/start.lock
flock 9
start() {
  local name=$1 url=$2 marker=$3 pid deadline=$((SECONDS + START_TIMEOUT))
  shift 3
  ready() { curl --noproxy '*' -fsS --max-time 3 "$url" 2>/dev/null | grep -qF "$marker"; }
  if ready; then
    pid=$(cat ".runtime/$name.pid" 2>/dev/null || true)
    if [[ "$pid" =~ ^[0-9]+$ && $(readlink "/proc/$pid/cwd") == "$PWD"* ]]; then return; fi
    echo "端口已被未托管服务占用 $url" >&2
    exit 1
  fi
  if curl --noproxy '*' -s --max-time 2 "$url" >/dev/null; then
    echo "端口已有其他服务 $url" >&2
    exit 1
  fi
  nohup setsid "$@" 9>&- >".runtime/$name.log" 2>&1 </dev/null &
  pid=$!
  echo "$pid" >".runtime/$name.pid"
  echo "正在启动 $name，日志 .runtime/$name.log"
  until ready; do
    if ! kill -0 "$pid" 2>/dev/null || (( SECONDS >= deadline )); then
      echo "$name 启动失败或超时，请检查 .runtime/$name.log" >&2
      exit 1
    fi
    sleep 1
  done
}
if (( START_API )); then .venv/bin/python -m tests.integration.test_upstream; fi
if (( START_DB )); then ./scripts/database/run_opengauss.sh; fi
if (( START_API )); then
  start mem0 "$API_INTERNAL_URL/auth/setup-status" needsSetup .venv/bin/python -m example.api
  if (( BOOTSTRAP )); then
    .venv/bin/python -m personainsight.cli.bootstrap_admin
    echo '初始账号 admin@example.com，初始密码请执行 cat .runtime/dashboard.password'
  fi
  echo "Mem0 API   $API_INTERNAL_URL/docs"
fi
if (( START_DASHBOARD )); then
  start "dashboard-$MEM0_DASHBOARD_PORT" "$DASHBOARD_LOCAL_URL/api/health" status ./scripts/dev/run_dashboard.sh
  echo "Dashboard  $DASHBOARD_URL/"
fi
if (( START_WORKER )); then
  pid=$(cat .runtime/worker.pid 2>/dev/null || true)
  if ! [[ "$pid" =~ ^[0-9]+$ && $(readlink "/proc/$pid/cwd") == "$PWD" && $(tr '\0' ' ' <"/proc/$pid/cmdline") == *"-m personainsight.workers.scheduler"* ]]; then
    nohup setsid .venv/bin/python -m personainsight.workers.scheduler 9>&- >.runtime/worker.log 2>&1 </dev/null &
    echo "$!" >.runtime/worker.pid
    echo "正在启动统一 Worker，日志 .runtime/worker.log"
  fi
fi
