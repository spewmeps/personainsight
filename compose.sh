#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
files=(--env-file "$PWD/.env" -f docker/compose.yaml)
if [[ ${1:-} == --dev ]]; then
  files+=(-f docker/compose.dev.yaml)
  shift
fi
external=$(.venv/bin/python -c 'import os; import personainsight.core.config; print(int(bool(os.getenv("MEM0_DB_DSN"))))')
if [[ $external == 0 ]]; then
  export LOCAL_UID=$(id -u postgres) LOCAL_GID=$(id -g postgres)
  files+=(-f docker/compose.local.yaml)
  if [[ ${1:-} == up || ${1:-} == run ]]; then
    if [[ ${1:-} == up && -z ${PERSONA_OVERRIDE:-} ]]; then
      .venv/bin/python -c 'from personainsight.core.config import configure; configure()'
    fi
    auto_db=$(.venv/bin/python -c 'from personainsight.core.resources import flag; print(int(flag("MEM0_AUTO_DB")))')
    if [[ $auto_db == 1 ]]; then
      ./scripts/database/run_opengauss.sh
    fi
    install -d -m 700 -o postgres -g postgres .runtime/compose/{state,data}
    install -m 400 -o postgres -g postgres .runtime/og.password .runtime/compose/og.password
  fi
fi
if [[ $external == 1 ]]; then
  gauss=$(.venv/bin/python -c 'from personainsight.repositories.db_driver import gaussdb_lib_dir, use_gaussdb
if use_gaussdb():
    print(gaussdb_lib_dir() or "-")')
  if [[ -n $gauss ]]; then
    files+=(-f docker/compose.gaussdb.yaml)
    if [[ $gauss != - ]]; then
      export MEM0_GAUSSDB_LIB_DIR="$gauss"
      files+=(-f docker/compose.gaussdb-lib.yaml)
    fi
  fi
fi
if [[ -n ${PERSONA_OVERRIDE:-} ]]; then files+=(-f "$PERSONA_OVERRIDE"); fi
exec docker compose "${files[@]}" "$@"
