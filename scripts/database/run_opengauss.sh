#!/usr/bin/env bash
# Local Ubuntu 22.04 / x86_64 demo. Keep the database and its libraries private.
set -euo pipefail
cd "$(dirname "$0")/../.."
[[ $EUID == 0 && $(uname -m) == x86_64 ]] || { echo "需要 Linux x86_64 root 和 postgres 系统用户" >&2; exit 1; }
source ./scripts/dev/launch_env.sh
if [[ ${1:-} != stop ]]; then load_launch_env db; fi
id postgres >/dev/null
umask 022
mkdir -p .runtime/og8
cd .runtime/og8
exec 8>start.lock
flock 8
export GAUSSHOME="$PWD/app"
og() {
  runuser -u postgres -- env GAUSSHOME="$GAUSSHOME" OPENBLAS_NUM_THREADS=1 \
    LD_LIBRARY_PATH="$GAUSSHOME/lib:$PWD/deps/usr/lib/x86_64-linux-gnu/openblas-pthread:$PWD/deps/usr/lib/x86_64-linux-gnu" \
    LD_PRELOAD=liblapacke.so.3 PATH="$GAUSSHOME/bin:/usr/bin:/bin" "$@" 8>&- 9>&-
}
if [[ ${1:-} == stop ]]; then
  if [[ -f db/data/PG_VERSION ]] && og gs_ctl status -D "$PWD/db/data" >/dev/null; then
    og gs_ctl stop -D "$PWD/db/data" -m fast -w
  fi
  exit 0
fi
sql() {
  local file
  file=$(mktemp "$PWD/db/init.XXXXXX")
  cat >"$file"
  chown postgres "$file"
  og gsql -2 -X -v ON_ERROR_STOP=1 -h "$PWD/db" -p "$MEM0_DB_PORT" -d "$1" -f "$file" <db/pw
  rm -f "$file"
}
if [[ ! -f db/data/PG_VERSION ]]; then
  umask 022
  mkdir -p app dist
  base=https://download.opengauss.org/archive_test/8.0.0-RC1/openGauss8.0.0-RC1.B012/openEuler22.03/x86
  pkg=openGauss-Lite-8.0.0-RC1-openEuler22.03-x86_64
  download() {
    local url=$1 file=$2 sum=$3
    if ! echo "$sum  $file" | sha256sum --check --status 2>/dev/null; then
      curl --noproxy '*' --retry 3 -fsSL "$url" -o "$file.part"
      echo "$sum  $file.part" | sha256sum -c -
      mv "$file.part" "$file"
    fi
  }
  download "$base/$pkg.tar.gz" dist/server.tar.gz a640592d22605ad64d137417d3c05531b5bf823596a4da1c30c2ddc34c51ad47
  tar xzf dist/server.tar.gz -C dist
  tar xzf "dist/$pkg.bin" -C app
  for lib in libopenblas0-pthread liblapacke libtmglib3; do
    meta=$(apt-cache show "$lib")
    filename=$(awk '/^Filename:/{print $2;exit}' <<<"$meta")
    sum=$(awk '/^SHA256:/{print $2;exit}' <<<"$meta")
    download "https://archive.ubuntu.com/ubuntu/$filename" "$lib.deb" "$sum"
    dpkg-deb -x "$lib.deb" deps
  done
  ln -sf /lib/x86_64-linux-gnu/libedit.so.2 app/lib/libedit.so.0
  install -d -m 700 -o postgres db
  umask 077
  printf 'Mg!7%s\n' "$(openssl rand -hex 12)" >db/pw
  chown postgres db/pw
  og gs_initdb -D "$PWD/db/data" --nodename=m0 --pwfile="$PWD/db/pw" --encoding=UTF8 --locale=C
  cat dist/opengauss_lite.conf >>db/data/postgresql.conf
  cat >>db/data/postgresql.conf <<EOF

port=$MEM0_DB_PORT
listen_addresses='127.0.0.1'
unix_socket_directory='$PWD/db'
max_connections=50
password_encryption_type=1
EOF
  printf 'local all postgres sha256\nlocal "%s" "%s" md5\n' "$MEM0_DB_NAME" "$MEM0_DB_USER" >db/data/pg_hba.conf
fi
umask 077
if ! og gs_ctl status -D "$PWD/db/data" >/dev/null; then
  sed -i "s/^port=.*/port=$MEM0_DB_PORT/" db/data/postgresql.conf
  og gs_ctl start -D "$PWD/db/data" -Z single_node -l "$PWD/db/log" -w
elif [[ ! -S "db/.s.PGSQL.$MEM0_DB_PORT" ]]; then
  echo "本地 openGauss 正在其他端口运行，请先停止数据库后再切换端口" >&2
  exit 1
fi
if grep -qx "local all postgres trust" db/data/pg_hba.conf; then
  sed -i 's/^local all postgres trust$/local all postgres sha256/' db/data/pg_hba.conf
  og gs_ctl reload -D "$PWD/db/data"
  sleep 1
fi
if [[ ${1:-} == backup ]]; then
  name="${MEM0_DB_NAME}-$(date -u +%Y%m%dT%H%M%SZ).dump"
  og gs_dump --pipeline -h "$PWD/db" -p "$MEM0_DB_PORT" -F c -f "$PWD/db/$name" "$MEM0_DB_NAME" <db/pw
  og gs_restore -l "$PWD/db/$name" >/dev/null
  mkdir -p ../backups
  mv "db/$name" "../backups/$name"
  sha256sum "../backups/$name"
  exit 0
fi
if [[ ! -s ../og.password ]]; then
  printf 'Mo!9%s' "$(openssl rand -hex 12)" >../og.password
fi
if [[ ! -e db/provisioned ]]; then
  admin() { og gsql -2 -X -At -h "$PWD/db" -p "$MEM0_DB_PORT" -d postgres -c "$1" <db/pw; }
  if [[ $(admin "select count(*) from pg_roles where rolname='$MEM0_DB_USER'") == 0 ]]; then
    printf "CREATE USER \"%s\" PASSWORD '%s';\n" "$MEM0_DB_USER" "$(cat ../og.password)" | sql postgres
  fi
  if [[ $(admin "select count(*) from pg_database where datname='$MEM0_DB_NAME'") == 0 ]]; then
    echo "CREATE DATABASE \"$MEM0_DB_NAME\" OWNER \"$MEM0_DB_USER\" DBCOMPATIBILITY 'PG';" | sql postgres
  fi
  echo "CREATE SCHEMA IF NOT EXISTS \"$MEM0_DB_SCHEMA\" AUTHORIZATION \"$MEM0_DB_USER\";" | sql "$MEM0_DB_NAME"
  echo "password_encryption_type=2" >>db/data/postgresql.conf
  og gs_ctl reload -D "$PWD/db/data"
  touch db/provisioned
fi
source_query() { og gsql -2 -X -At -v ON_ERROR_STOP=1 -h "$PWD/db" -p "$MEM0_DB_PORT" -d "$MEM0_DB_NAME" -c "$1" <db/pw; }
if [[ $(source_query "SELECT count(*) FROM pg_tables WHERE schemaname='$MEM0_SPARK_SCHEMA' AND tablename IN ('spark_ai_assistant_user_portrait','spark_ai_assistant_user_portrait_feed')") != 2 ]]; then
  if [[ $(source_query "SELECT count(*) FROM pg_roles WHERE rolname='spark'") == 0 ]]; then
    printf "CREATE ROLE spark NOLOGIN PASSWORD 'Sp!9%s';\n" "$(openssl rand -hex 12)" | sql "$MEM0_DB_NAME"
  fi
  ../../.venv/bin/python ../../scripts/database/build_init_sql.py --source | sql "$MEM0_DB_NAME"
fi
