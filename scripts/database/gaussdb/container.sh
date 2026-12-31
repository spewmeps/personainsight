#!/bin/sh
set -eu
# Host-side repair paths do not exist inside the standalone image.
if [ "${MEM0_DB_DRIVER:-psycopg2}" = gaussdb ]; then
  case "${MEM0_GAUSSDB_MODE:-Centralized}" in
    Centralized|Distributed) ;;
    *) echo 'MEM0_GAUSSDB_MODE 必须为 Centralized 或 Distributed' >&2; exit 1 ;;
  esac
  export MEM0_GAUSSDB_LIB_DIR="/opt/gaussdb/${MEM0_GAUSSDB_MODE:-Centralized}/lib"
  export LD_LIBRARY_PATH="$MEM0_GAUSSDB_LIB_DIR"
fi
exec "$@"
