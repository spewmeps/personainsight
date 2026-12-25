#!/usr/bin/env bash
# Deploy a locally built pair. Keep the previous immutable tag for rollback.
set -euo pipefail
cd "$(dirname "$0")/../.."
version=${1:?provide an existing image tag}
[[ $version =~ ^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,126}$ ]] || exit 2
for unit in backend dashboard; do docker image inspect "personainsight-$unit:$version" >/dev/null; done
mkdir -p .runtime
exec 9>.runtime/release.lock
flock 9
previous=$(cat .runtime/deployed-tag 2>/dev/null || true)
deploy() { PERSONA_VERSION="$1" ./compose.sh up -d --no-build --wait --wait-timeout 360; }
if deploy "$version"; then
  printf '%s\n' "$version" > .runtime/deployed-tag
else
  if [[ -n "$previous" && "$previous" != "$version" ]]; then deploy "$previous"; fi
  exit 1
fi
