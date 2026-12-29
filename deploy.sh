#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

fail() { printf '部署中止：%s\n' "$*" >&2; exit 1; }
usage() {
  echo "用法：./deploy.sh [--check] [--no-build] [--backup-confirmed | --backup-hook /绝对路径]"
  echo "仅用于已有的 v4/v5 Compose 环境。--check 只检查本机配置，不停服、不迁移。"
  echo "外部库必须确认已备份，或提供停服后执行的备份脚本。"
}

check=0
build=1
backup=
while (( $# )); do
  case "$1" in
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

[[ -s .env && -x .venv/bin/python ]] || fail "请先准备 .env 并执行 make install"
[[ -z ${PERSONA_OVERRIDE:-} ]] || fail "不支持自定义 Compose 覆盖文件，请按安装指南手动迁移"
docker info >/dev/null
./compose.sh config --quiet
external=$(.venv/bin/python -c 'import os; import personainsight.core.config; print(int(bool(os.getenv("MEM0_DB_DSN"))))')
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
if (( check )); then
  echo "本机配置检查通过。尚未连接数据库、构建镜像或更改服务。"
  exit 0
fi

mkdir -p .runtime
exec 9>.runtime/release.lock
flock -n 9 || fail "已有部署正在执行"
stage=构建
trap 'result=$?; if (( result )); then echo "部署失败：$stage。请检查 ./compose.sh ps 和日志；不要直接降级数据库或启动旧镜像。" >&2; fi' EXIT
if (( build )); then
  echo "[1/5] 构建新版镜像，现有服务继续运行"
  ./compose.sh build
else
  echo "[1/5] 使用本机已有镜像"
fi

echo "[2/5] 核对镜像、目标库和版本"
stage=数据库预检
MEM0_AUTO_DB=0 ./compose.sh run --rm --no-deps -T backend python - "$external" <<'PY'
import os
import sys
from personainsight.repositories.database import SCHEMA_VERSION, transaction

if bool(os.getenv("MEM0_DB_DSN")) != (sys.argv[1] == "1"):
    raise SystemExit("容器与宿主机数据库配置不一致，拒绝迁移")
if SCHEMA_VERSION != 5:
    raise SystemExit("后端镜像不是目标版本 5")
with transaction() as cur:
    cur.execute("SELECT current_database(), current_schema(), max(version) FROM spark_persona_core_schema_version")
    database, schema, version = cur.fetchone()
    print(f"目标库={database} 模式={schema} 版本={version} → 5")
    if version not in (4, 5):
        raise SystemExit("仅支持版本 4 升级或版本 5 重新部署")
PY

echo "[3/5] 停止 Compose 服务，检查备份"
stage=停服和备份
running=$(./compose.sh ps --services --status running)
./compose.sh stop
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
  echo "备份失败，未执行迁移，尝试恢复原容器" >&2
  if [[ -n $running ]]; then
    mapfile -t services <<< "$running"
    ./compose.sh start "${services[@]}"
  fi
  exit 1
fi

echo "[4/5] 执行迁移并验证用户统计表"
stage=迁移和校验
MEM0_AUTO_DB=0 ./compose.sh run --rm --no-deps -T backend python - <<'PY'
from personainsight.repositories.database import SCHEMA_VERSION, initialize, transaction

if SCHEMA_VERSION != 5:
    raise SystemExit("迁移镜像版本不符")
initialize()
with transaction() as cur:
    cur.execute("SELECT max(version) FROM spark_persona_core_schema_version")
    if cur.fetchone()[0] != 5:
        raise SystemExit("数据库版本校验失败")
    cur.execute("SELECT owner_id, revision, version_day, active_days FROM spark_persona_core_source_overview LIMIT 0")
PY

echo "[5/5] 启动并等待后端和控制台健康检查"
stage=启动和健康检查
./compose.sh up -d --no-build --wait --wait-timeout 360
./compose.sh ps
echo "部署完成，数据库版本 5。用户总览由后台增量构建，可在页面查看进度。"
