#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

# Conda often activates base automatically. Prefer the project venv in that case.
if [[ -n ${PYTHON:-} ]]; then
  python_bin=$PYTHON
elif [[ -n ${VIRTUAL_ENV:-} ]]; then
  python_bin="$VIRTUAL_ENV/bin/python"
elif [[ -n ${CONDA_PREFIX:-} && ${CONDA_DEFAULT_ENV:-} != base ]]; then
  python_bin="$CONDA_PREFIX/bin/python"
elif [[ -x .venv/bin/python ]]; then
  python_bin=.venv/bin/python
elif ! python_bin=$(command -v python || command -v python3); then
  echo "未找到 Python，请激活 Python 3.12 或 3.13 环境或设置 PYTHON。" >&2
  exit 127
fi

# Both the CLI and its stdio MCP child must import this checkout.
export PYTHONPATH="$PWD/personainsight-api/src${PYTHONPATH:+:$PYTHONPATH}"
exec "$python_bin" -m example "$@"
