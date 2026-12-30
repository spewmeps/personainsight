#!/usr/bin/env bash
# Manage the local profile scheduler without starting the API or Dashboard.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
umask 077
if [[ -n ${PYTHON:-} ]]; then
  python_bin=$PYTHON
elif [[ -x .venv/bin/python ]]; then
  python_bin=.venv/bin/python
elif [[ -n ${VIRTUAL_ENV:-} ]]; then
  python_bin="$VIRTUAL_ENV/bin/python"
elif [[ -n ${CONDA_PREFIX:-} && ${CONDA_DEFAULT_ENV:-} != base ]]; then
  python_bin="$CONDA_PREFIX/bin/python"
else
  python_bin=$(command -v python3 || command -v python) || { echo "请激活 Python 环境" >&2; exit 1; }
fi
export PYTHONPATH="$PWD/personainsight-api/src${PYTHONPATH:+:$PYTHONPATH}"
source scripts/database/gaussdb/env.sh "$python_bin"
exec "$python_bin" -m personainsight.cli.worker "$@"
