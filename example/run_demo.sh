#!/usr/bin/env bash
# Run from example/ with the original mem0_demo command line.
set -euo pipefail
cd "$(dirname "$0")"
if [[ ${1:-} =~ ^(events|message|changes|questions)$ && -f ${2:-} ]]; then
  set -- "$1" "$(realpath "$2")" "${@:3}"
fi
exec ../scripts/run_example.sh "$@"
