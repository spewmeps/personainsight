#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ -n ${PYTHON:-} ]]; then
  python_bin=$PYTHON
elif [[ -x .venv/bin/python ]]; then
  python_bin=.venv/bin/python
elif [[ -n ${VIRTUAL_ENV:-} ]]; then
  python_bin="$VIRTUAL_ENV/bin/python"
elif [[ -n ${CONDA_PREFIX:-} && ${CONDA_DEFAULT_ENV:-} != base ]]; then
  python_bin="$CONDA_PREFIX/bin/python"
else
  python_bin=$(command -v python || command -v python3)
fi

# Keep local demo credentials on loopback, even with a remote API in .env.
export PERSONA_DEMO=1 MEM0_SERVER_URL='' MEM0_API_HOST=127.0.0.1
export PYTHONPATH="$PWD/personainsight-api/src${PYTHONPATH:+:$PYTHONPATH}"
source scripts/database/gaussdb/env.sh "$python_bin"
exec "$python_bin" -m example.start_mcp "$@"
