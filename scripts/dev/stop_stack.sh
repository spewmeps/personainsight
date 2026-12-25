#!/usr/bin/env bash
# Only stop processes started by this checkout. Never connect to a remote database.
set -euo pipefail
cd "$(dirname "$0")/../.."
[[ -d .runtime ]] || exit 0
exec 9>.runtime/start.lock
flock 9
stop_service() {
  local file=$1 cwd=$2 pattern=$3 pid cmd
  [[ -f "$file" ]] || return 0
  read -r pid <"$file"
  [[ "$pid" =~ ^[1-9][0-9]*$ ]] || return 1
  if [[ -d /proc/$pid ]]; then
    cmd=$(tr '\0' ' ' <"/proc/$pid/cmdline")
    if [[ $(readlink "/proc/$pid/cwd") != "$cwd" || "$cmd" != *"$pattern"* ]]; then
      echo "PID 与项目进程不匹配，跳过 $file" >&2
      return 0
    fi
    kill -TERM "$pid"
    for ((i=0; i<600; i++)); do
      [[ -e /proc/$pid/cwd ]] || break
      sleep 1
    done
    if [[ -e /proc/$pid/cwd ]]; then echo "进程仍在退出 $pid" >&2; exit 1; fi
  fi
  rm -f "$file"
}
stop_service .runtime/worker.pid "$PWD" '-m personainsight.workers.scheduler'
for file in .runtime/dashboard-*.pid; do
  stop_service "$file" "$PWD/personainsight-console" 'next-server'
done
stop_service .runtime/mem0.pid "$PWD" '-m example.api'
if [[ ${1:-} == --db && -f .runtime/og8/db/data/PG_VERSION ]]; then
  ./scripts/database/run_opengauss.sh stop
fi
