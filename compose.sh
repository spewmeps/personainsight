#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
files=(-f compose.yaml)
if [[ $(.venv/bin/python -c 'import os; import backend.common.config; print(int(bool(os.getenv("MEM0_DB_DSN"))))') == 0 ]]; then
  export LOCAL_UID=$(id -u postgres) LOCAL_GID=$(id -g postgres)
  files+=(-f deploy/local.yaml)
  if [[ ${1:-} == up || ${1:-} == run ]]; then
    if [[ ${1:-} == up && -z ${PERSONA_OVERRIDE:-} ]]; then
      .venv/bin/python -c 'from backend.common.config import configure; configure()'
    fi
    ./scripts/run_opengauss.sh
    install -d -m 700 -o postgres -g postgres .runtime/compose/{state,data}
    install -m 400 -o postgres -g postgres .runtime/og.password .runtime/compose/og.password
  fi
fi
if [[ -n ${PERSONA_OVERRIDE:-} ]]; then files+=(-f "$PERSONA_OVERRIDE"); fi
exec docker compose "${files[@]}" "$@"
