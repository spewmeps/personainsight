#!/usr/bin/env bash
# Queries default to local mode. See mcp.toml and --tool-mode in --help.
set -euo pipefail
export PERSONA_DEMO_CALLER_DIR="$PWD"
cd "$(dirname "$0")"
if [[ ${1:-} =~ ^(events|message|changes|questions)$ && -f ${2:-} ]]; then
  set -- "$1" "$(realpath "$2")" "${@:3}"
fi
exec ../scripts/run_example.sh "$@"
