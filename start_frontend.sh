#!/usr/bin/env bash
# Standalone Next.js development server. No Python environment required.
set -Eeuo pipefail
stage=参数检查
trap 'rc=$?; printf "错误：%s失败（第 %s 行，退出码 %s）\n" "$stage" "$LINENO" "$rc" >&2; exit "$rc"' ERR
fail() { printf '错误：%s\n' "$*" >&2; exit 1; }
debug=0
for arg in "$@"; do
  case "$arg" in
    --debug) debug=1 ;;
    -h|--help)
      echo "用法：bash start_frontend.sh [--debug]"
      echo "安装前端依赖并在本机前台运行 Next.js。可设置 MEM0_DASHBOARD_PORT 和 MEM0_API_PORT。"
      exit 0 ;;
    *) fail "未知选项 $arg，请使用 --help" ;;
  esac
done

cd "$(dirname "${BASH_SOURCE[0]}")"
stage=环境检查
command -v node >/dev/null || fail "未找到 Node.js，请安装 Node.js 22（含 npm）。"
node -e 'const [major, minor] = process.versions.node.split(".").map(Number);
  if (major < 18 || (major === 18 && minor < 18) || (major === 19 && minor < 8)) process.exit(1)' ||
  fail "当前 Node.js $(node -v) 不兼容 Next.js，请使用 Node.js 22。"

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
echo "[3/3] 启动 http://127.0.0.1:$port ，按 Ctrl+C 停止"
"${frontend[@]}" ./node_modules/.bin/next dev -H 127.0.0.1 -p "$port"
