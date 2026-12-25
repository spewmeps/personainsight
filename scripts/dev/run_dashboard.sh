#!/usr/bin/env bash
set -euo pipefail
umask 022
cd "$(dirname "$0")/../.."
if [[ -n ${1:-} ]]; then export MEM0_DASHBOARD_PORT="$1"; fi
source ./scripts/dev/launch_env.sh
load_launch_env dashboard
cd personainsight-console
# Do not give package scripts or the browser build access to backend secrets.
frontend=(env -i PATH="$PATH" HOME="$HOME" NEXT_TELEMETRY_DISABLED=1 NEXT_PUBLIC_API_URL=/mem0-api
  API_INTERNAL_URL="$API_INTERNAL_URL" DASHBOARD_URL="$DASHBOARD_URL"
  npm_config_manage_package_manager_versions=false)
if [[ ! -x node_modules/.bin/next ]]; then
  "${frontend[@]}" pnpm install --frozen-lockfile
fi
if [[ ! -f .next/BUILD_ID || $(cat .next/api-origin 2>/dev/null || true) != "$API_INTERNAL_URL" ]] ||
   [[ -n $(find src public next.config.mjs package.json pnpm-lock.yaml -newer .next/BUILD_ID -print -quit) ]]; then
  "${frontend[@]}" ./node_modules/.bin/next build
  printf '%s\n' "$API_INTERNAL_URL" >.next/api-origin
fi
exec "${frontend[@]}" ./node_modules/.bin/next start -H "$MEM0_DASHBOARD_HOST" -p "$MEM0_DASHBOARD_PORT"
