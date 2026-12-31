#!/usr/bin/env bash
# Standalone API deployment. Never build or start the dashboard or a database.
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
name=${BACKEND_NAME:-personainsight-backend}
version=${BACKEND_VERSION:-standalone}
image=personainsight-backend:$version
file=${BACKEND_ENV_FILE:-$root/.env}
out=${BACKEND_OUTPUT_DIR:-/tmp/images}
label=personainsight.backend.standalone
fail() { echo "错误：$*" >&2; exit 1; }
managed() {
  [[ $(docker container inspect -f "{{index .Config.Labels \"$label\"}}" "$name") == true ]] ||
    fail "未找到本脚本管理的容器 $name，未做更改"
}
status() { docker container inspect -f '{{.State.Status}} {{.State.Health.Status}}' "$name"; }
stop() { docker stop "$name" && docker rm "$name"; }
action=${1:---package}
(( $# <= 1 )) || fail "请查看 --help"
case $action in
  -h|--help)
    cat <<'HELP'
./deploy_backend_docker.sh [--package|--start|--deploy|--status|--logs|--stop]
  --package  离线构建并导出后端镜像（默认），不启动服务
  --start    使用已导入的本地镜像，加载 .env，启动或替换独立后端
  --deploy   离线构建后启动，不导出
  --status / --logs / --stop  查看状态、跟踪日志、停止并删除容器（保留数据卷）
可设置 BACKEND_NAME、BACKEND_VERSION、BACKEND_ENV_FILE、BACKEND_OUTPUT_DIR。
HELP
    exit ;;
  --status) managed; status; exit ;;
  --logs) managed; exec docker logs --tail 100 -f "$name" ;;
  --stop) managed; stop; exit ;;
  --package|--deploy|--start) ;;
  *) fail "未知参数，请查看 --help" ;;
esac
[[ $version =~ ^[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,127}$ ]] || fail "BACKEND_VERSION 无效"
if [[ $action != --start ]]; then
  docker image inspect python:3.12.10-slim-bookworm >/dev/null || fail "请先导入项目离线 Python 基础镜像"
  docker build --pull=false --network=none --build-arg PERSONA_VERSION="$version" \
    -f "$root/personainsight-api/Dockerfile" -t "$image" "$root"
  for mode in Centralized Distributed; do
    docker run --rm --pull=never --network=none --read-only -e MEM0_DB_DRIVER=gaussdb \
      -e "MEM0_GAUSSDB_MODE=$mode" "$image" python -c '
from personainsight.repositories.db_driver import driver, gaussdb_lib_dir
db = driver()
from gaussdb.conninfo import conninfo_to_dict
conninfo_to_dict("host=localhost port=5432 dbname=test")
print("GaussDB", db.__version__, gaussdb_lib_dir())
'
  done
fi
docker image inspect "$image" >/dev/null || fail "请先用 docker load 导入 $image"
if [[ $action == --package ]]; then
  mkdir -p "$out"
  archive="personainsight-backend-$version.tar.gz"
  tmp=$(mktemp -d "$out/.backend.XXXXXXXX")
  trap 'rm -r -- "$tmp"' EXIT
  docker save "$image" | gzip -6 > "$tmp/$archive"
  (cd "$tmp" && sha256sum "$archive" > "$archive.sha256")
  install -m 755 "$root/deploy_backend_docker.sh" "$tmp/deploy_backend_docker.sh"
  install -m 644 "$root/.env.example" "$tmp/backend.env.example"
  mv "$tmp"/* "$out/"
  echo "已导出 $image 到 $out/$archive，另附校验文件、启动脚本和配置模板。"
  exit
fi

[[ -r $file ]] || fail "请准备后端配置文件 $file"
if docker container inspect "$name" >/dev/null 2>&1; then managed; fi
# Docker --env-file keeps surrounding quotes. Parse project dotenv syntax in the image.
envfile=$(mktemp)
trap 'rm -- "$envfile"' EXIT
docker run --pull=never --rm -i --network=none "$image" python -c '
import sys
from dotenv import dotenv_values
values = dotenv_values(stream=sys.stdin)
if not (values.get("MEM0_DB_DSN") or "").strip():
    sys.exit("独立部署需要设置 MEM0_DB_DSN，指向容器可访问的外部数据库")
for key, value in values.items():
    if value is None:
        continue
    if not key.isidentifier() or any(c in value for c in "\r\n\0"):
        sys.exit("配置项名称无效或含有多行值")
    print(f"{key}={value}")
' < "$file" > "$envfile"
host=${MEM0_API_HOST:-$(sed -n 's/^MEM0_API_HOST=//p' "$envfile")}
port=${MEM0_API_PORT:-$(sed -n 's/^MEM0_API_PORT=//p' "$envfile")}
host=${host:-127.0.0.1}
[[ $host != localhost ]] || host=127.0.0.1
port=${port:-28888}
[[ $port =~ ^[1-9][0-9]{0,4}$ && $port -le 65535 ]] || fail "MEM0_API_PORT 无效"
env_args=(--env-file "$envfile" -e MEM0_API_HOST=0.0.0.0 -e MEM0_API_PORT=8000
  -e MEM0_SERVER_URL= -e MEM0_DATA_DIR=/app/.demo-data -e PERSONA_DEMO=0 -e MEM0_AUTO_DB=0)
docker run --rm --pull=never "${env_args[@]}" "$image" python -c '
from ipaddress import IPv4Address
import sys
from personainsight.core.config import configure
from personainsight.repositories.database import connect
IPv4Address(sys.argv[1])
configure()
try:
    connect().close()
except Exception as exc:
    sys.exit(f"数据库连接或模式检查失败 ({type(exc).__name__})，请检查 MEM0_DB_DSN、MEM0_DB_SCHEMA 和驱动配置")
' "$host"
if docker container inspect "$name" >/dev/null 2>&1; then managed; stop; fi
docker run -d --pull=never --name "$name" --label "$label=true" --restart unless-stopped \
  --init --read-only --tmpfs /tmp:mode=1777 --cap-drop ALL --security-opt no-new-privileges \
  --stop-timeout 600 -p "$host:$port:8000" "${env_args[@]}" \
  -v "$name-state:/app/.runtime" -v "$name-data:/app/.demo-data" \
  --health-cmd="python -c \"import http.client as h; c=h.HTTPConnection('127.0.0.1',8000,timeout=4); c.request('GET','/ready'); exit(c.getresponse().status!=200)\"" \
  --health-interval=5s --health-timeout=5s --health-start-period=60s "$image"
for ((i=0; i<360; i++)); do
  case $(status) in
    "running healthy") echo "后端已就绪，宿主机监听 $host:$port"; exit ;;
    "running starting") sleep 1 ;;
    *) fail "后端启动异常，请用 --logs 查看日志" ;;
  esac
done
fail "后端就绪超时，请用 --logs 查看日志"
