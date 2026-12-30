#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

fail() { printf '部署中止：%s\n' "$*" >&2; exit 1; }
usage() {
  echo "用法：./deploy.sh [--conda | --compose] [--check] [--no-build] [--backup-confirmed | --backup-hook /绝对路径]"
  echo "仅用于已有的 v4/v5 环境。--conda 使用已激活的 Python 环境和远端数据库。"
  echo "--check 不停服、不迁移；Conda 模式会连接远端库核对版本。"
  echo "外部库必须确认已备份，或提供停服后执行的备份脚本。"
}

check=0
build=1
backup=
mode=
while (( $# )); do
  case "$1" in
    --conda|--compose)
      [[ -z $mode ]] || fail "只能选择一种部署模式"
      mode=${1#--} ;;
    --check) check=1 ;;
    --no-build) build=0 ;;
    --backup-confirmed|--backup-hook)
      [[ -z $backup ]] || fail "只能选择一种外部备份方式"
      backup=confirmed
      if [[ $1 == --backup-hook ]]; then
        shift
        [[ ${1:-} == /* && -f $1 && -x $1 ]] || fail "请指定可执行备份脚本的绝对路径"
        backup=$1
      fi
      ;;
    -h|--help) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
  esac
  shift
done

if [[ -z $mode && ! -x .venv/bin/python && -n ${CONDA_PREFIX:-} && ${CONDA_DEFAULT_ENV:-} != base ]]; then
  mode=conda
fi
if [[ $mode == conda ]]; then
  (( build )) || fail "--no-build 仅适用于 Compose"
  [[ -n ${CONDA_PREFIX:-} && -x $CONDA_PREFIX/bin/python ]] || fail "请先 conda activate 项目环境"
  export PYTHON="$CONDA_PREFIX/bin/python"
  export PYTHONPATH="$PWD/personainsight-api/src${PYTHONPATH:+:$PYTHONPATH}"
  source scripts/database/gaussdb/env.sh "$PYTHON"
  echo "本地 Conda 部署：$PYTHON"
  for tool in node curl flock; do command -v "$tool" >/dev/null || fail "缺少 $tool"; done
  command -v pnpm >/dev/null || command -v npm >/dev/null || fail "缺少 pnpm 或 npm"
  external=1
  backend_python() { "$PYTHON" - "$@"; }
else
  [[ -s .env ]] || fail "项目根目录缺少非空的 .env，请恢复原部署配置"
  [[ -x .venv/bin/python ]] || fail "Compose 需要 make install；本地部署请激活环境后使用 --conda"
  [[ -z ${PERSONA_OVERRIDE:-} ]] || fail "不支持自定义 Compose 覆盖文件，请按安装指南手动迁移"
  docker info >/dev/null
  ./compose.sh config --quiet
  external=$(.venv/bin/python -c 'import os; import personainsight.core.config; print(int(bool(os.getenv("MEM0_DB_DSN"))))')
  backend_python() { MEM0_AUTO_DB=0 ./compose.sh run --rm --no-deps -T backend python - "$@"; }
fi
if [[ $external == 0 ]]; then
  [[ -z $backup ]] || fail "当前为本地库，将自动备份，请移除外部备份参数"
  [[ $EUID == 0 ]] || fail "本地 openGauss 部署需 root 权限"
  [[ -f .runtime/og8/db/data/PG_VERSION && -f .runtime/og8/db/provisioned && -s .runtime/og.password ]] || fail "未找到已有本地库，拒绝初始化新库"
  echo "数据库：本地 openGauss，自动备份到 .runtime/backups/"
else
  echo "数据库：外部数据库"
  [[ -n $backup || $check == 1 ]] || fail "请先完成 DBA 备份后传入 --backup-confirmed，或指定 --backup-hook"
fi
if (( !build )); then
  images=$(./compose.sh config --images)
  while IFS= read -r image; do docker image inspect "$image" >/dev/null; done <<< "$images"
fi
if (( check )) && [[ $mode != conda ]]; then
  echo "本机配置检查通过。尚未连接数据库、构建镜像或更改服务。"
  exit 0
fi

if (( !check )); then
  mkdir -p .runtime
  exec 9>.runtime/release.lock
  flock -n 9 || fail "已有部署正在执行"
fi
stage=构建
trap 'result=$?; if (( result )); then echo "部署失败：$stage。请检查服务日志和数据库版本，不要直接降级。" >&2; fi' EXIT
if [[ $mode == conda ]]; then
  stage=本地环境检查
  echo "[1/5] 检查本地配置和 Python 依赖"
  "$PYTHON" - <<'PY'
import os
import sys
if sys.version_info[:2] not in ((3, 12), (3, 13)):
    raise SystemExit("请使用安装了项目依赖的 Python 3.12 或 3.13 Conda 环境")
from personainsight.core.config import ROOT, configure
from personainsight.core.resources import API_HOST, API_URL, SERVER_URL
from pathlib import Path
if ROOT.resolve() != Path.cwd():
    raise SystemExit("PERSONA_ROOT 未指向当前项目，拒绝部署")
if not os.getenv("MEM0_DB_DSN", "").strip():
    raise SystemExit("请在原 .env 或环境变量中配置 MEM0_DB_DSN，拒绝连接本地默认库")
if API_HOST != "127.0.0.1" or SERVER_URL != API_URL:
    raise SystemExit("请检查 MEM0_API_HOST 和 MEM0_SERVER_URL，必须使用本机 API")
configure()
from example import cli
from personainsight.cli import worker_service
PY
elif (( build )); then
  echo "[1/5] 构建新版镜像，现有服务继续运行"
  ./compose.sh build
else
  echo "[1/5] 使用本机已有镜像"
fi

echo "[2/5] 核对目标库和版本"
stage=数据库预检
backend_python "$external" <<'PY'
import os
import sys
from personainsight.repositories.database import SCHEMA_VERSION, transaction

if bool(os.getenv("MEM0_DB_DSN")) != (sys.argv[1] == "1"):
    raise SystemExit("容器与宿主机数据库配置不一致，拒绝迁移")
if SCHEMA_VERSION != 5:
    raise SystemExit("后端不是目标版本 5")
with transaction() as cur:
    cur.execute("SELECT current_database(), current_schema(), max(version) FROM spark_persona_core_schema_version")
    database, schema, version = cur.fetchone()
    print(f"目标库={database} 模式={schema} 版本={version} → 5")
    if version not in (4, 5):
        raise SystemExit("仅支持版本 4 升级或版本 5 重新部署")
PY
if (( check )); then
  echo "Conda 环境和远端数据库版本检查通过，未停服、未执行迁移。"
  exit 0
fi

echo "[3/5] 停止服务，检查备份"
stage=停服和备份
running=
if [[ $mode == conda ]]; then
  bash start_worker.sh --stop
  "$PYTHON" - <<'PY'
from example.api_start import stop_api
from personainsight.cli.worker import tenant_status
if tenant_status(quiet=True) is not False:
    raise SystemExit("无法确认租户调度锁已释放，请检查其他 Worker 和数据库连接")
stop_api(print)
PY
  bash start_frontend.sh --stop
else
  running=$(./compose.sh ps --services --status running)
  ./compose.sh stop
fi
backup_database() {
  if [[ $external == 0 ]]; then
    ./scripts/database/run_opengauss.sh backup
  elif [[ $backup == confirmed ]]; then
    echo "使用已确认的外部数据库备份"
  else
    "$backup"
  fi
}
if ! backup_database; then
  echo "备份失败，未执行迁移。请修复备份后重试。" >&2
  if [[ -n $running ]]; then
    mapfile -t services <<< "$running"
    ./compose.sh start "${services[@]}"
  fi
  exit 1
fi

echo "[4/5] 执行迁移并验证用户统计表"
stage=迁移和校验
backend_python "$external" <<'PY'
import os
import sys
from personainsight.core.config import configure
from personainsight.repositories.database import SCHEMA_VERSION, initialize, transaction

if bool(os.getenv("MEM0_DB_DSN")) != (sys.argv[1] == "1"):
    raise SystemExit("数据库连接模式发生变化，拒绝迁移")
if SCHEMA_VERSION != 5:
    raise SystemExit("迁移版本不符")
configure()
initialize()
with transaction() as cur:
    cur.execute("SELECT max(version) FROM spark_persona_core_schema_version")
    if cur.fetchone()[0] != 5:
        raise SystemExit("数据库版本校验失败")
    cur.execute("SELECT owner_id, revision, version_day, active_days FROM spark_persona_core_source_overview LIMIT 0")
PY

echo "[5/5] 启动并等待后端和控制台健康检查"
stage=启动和健康检查
if [[ $mode == conda ]]; then
  stage=启动本地API
  bash example/run_demo.sh start-api
  stage=启动本地Worker
  bash start_worker.sh
  stage=启动本地前端
  bash start_frontend.sh
else
  ./compose.sh up -d --no-build --wait --wait-timeout 360
  ./compose.sh ps
fi
echo "部署完成，数据库版本 5。用户总览由后台增量构建，可在页面查看进度。"
