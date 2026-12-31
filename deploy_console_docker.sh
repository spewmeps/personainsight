#!/usr/bin/env bash
# Run only the production console with Docker, without Compose.
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
file=${CONSOLE_ENV_FILE:-$root/.env}
name=${CONSOLE_NAME:-personainsight-console}
label=personainsight.console.standalone
fail() { echo "错误：$*" >&2; exit 1; }

case ${1:-} in
  -h|--help)
    echo "用法：./deploy_console_docker.sh [--stop|--logs|--status]"
    echo "一键构建 Docker 镜像并部署控制台。构建和配置校验通过后替换本脚本启动的同名容器。"
    echo "可设置 CONSOLE_ENV_FILE、CONSOLE_IMAGE、CONSOLE_NAME。"
    exit 0 ;;
  --stop|--logs|--status)
    [[ $(docker inspect --type container -f "{{index .Config.Labels \"$label\"}}" "$name") == true ]] ||
      fail "未找到本脚本管理的容器 $name"
    case $1 in
      --stop) docker stop "$name" && docker rm "$name" ;;
      --logs) exec docker logs --tail 100 -f "$name" ;;
      --status) exec docker inspect -f '{{.State.Status}} {{.State.Health.Status}}' "$name" ;;
    esac
    exit ;;
  "") ;;
  *) fail "未知参数，请查看 --help" ;;
esac

# Read literal values only. Do not source .env or pass backend secrets to Docker.
setting() {
  local key=$1 value=${!1-}
  if [[ ! -v $key && -f $file ]]; then
    value=$(awk -v key="$key" '
      $0 ~ "^[[:space:]]*(export[[:space:]]+)?" key "[[:space:]]*=" {
        sub(/^[^=]*=[[:space:]]*/, ""); sub(/[[:space:]]+#.*$/, ""); sub(/[[:space:]]+$/, "")
        if ($0 ~ /^".*"$/ || $0 ~ /^\047.*\047$/) $0=substr($0,2,length($0)-2)
        result=$0
      } END {print result}' "$file")
  fi
  printf '%s' "${value:-$2}"
}
api=$(setting API_INTERNAL_URL "")
[[ -n $api ]] || fail "请在 $file 或环境变量中设置 API_INTERNAL_URL"
host=$(setting MEM0_DASHBOARD_HOST 127.0.0.1)
port=$(setting MEM0_DASHBOARD_PORT 28999)
[[ $port =~ ^[1-9][0-9]{0,4}$ && $port -le 65535 ]] || fail "MEM0_DASHBOARD_PORT 无效"
url=$(setting DASHBOARD_URL "http://127.0.0.1:$port")
image=${CONSOLE_IMAGE:-personainsight-dashboard:$(setting PERSONA_VERSION local)}
docker build -f "$root/personainsight-console/Dockerfile" -t "$image" "$root/personainsight-console"
# Validate before stopping the previous deployment.
docker run --rm -e "API_INTERNAL_URL=$api" -e "DASHBOARD_URL=$url" "$image" node --version
if docker container inspect "$name" >/dev/null 2>&1; then
  [[ $(docker inspect --type container -f "{{index .Config.Labels \"$label\"}}" "$name") == true ]] ||
    fail "同名容器 $name 不属于本脚本，已保留"
  docker stop "$name"
  docker rm "$name"
fi
docker run -d --name "$name" --label "$label=true" --restart unless-stopped \
  --init --read-only --tmpfs /tmp:mode=1777 --cap-drop ALL --security-opt no-new-privileges \
  -p "$host:$port:3000" -e "API_INTERNAL_URL=$api" -e "DASHBOARD_URL=$url" \
  --health-cmd="node -e \"fetch('http://127.0.0.1:3000/api/health').then(r=>process.exit(r.ok?0:1))\"" \
  --health-interval=5s --health-timeout=5s "$image"
for ((i=0; i<60; i++)); do
  state=$(docker inspect -f '{{.State.Status}} {{.State.Health.Status}}' "$name")
  case $state in
    "running healthy") break ;;
    "running starting") sleep 1 ;;
    *) fail "控制台状态为 $state，请用 --logs 查看日志" ;;
  esac
done
[[ $state == "running healthy" ]] || fail "等待控制台就绪超时，请用 --logs 查看日志"
echo "控制台容器已启动，访问地址 $url 。用 --status 检查状态，访问 $url/mem0-api/ready 验证后端。"
