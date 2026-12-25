#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
export PERSONA_DEMO=1
exec "${PYTHON:-.venv/bin/python}" -m tests.e2e.test_live
