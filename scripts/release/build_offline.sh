#!/usr/bin/env bash
# Build with an existing CPython 3.12.10 Linux runtime, the locked local venv and installed pnpm modules.
set -euo pipefail
cd "$(dirname "$0")/../.."
base=${OFFLINE_BASE:-profile-python:cp312}
docker image inspect "$base" >/dev/null
expected=$(cat .python-version)
actual=$(docker run --rm --pull=never --network=none --entrypoint python "$base" -c 'import platform; print(platform.python_version())')
[[ "$actual" == "$expected" ]] || { echo "Expected Python $expected in $base, found $actual" >&2; exit 1; }
uv pip check --python .venv/bin/python
make check-lock
mkdir -p .runtime
work=$(mktemp -d "$PWD/.runtime/images.XXXXXXXX")
trap 'python3 -c "import shutil,sys; shutil.rmtree(sys.argv[1])" "$work"' EXIT
mkdir -p "$work"/{backend/app,console,ui}
.venv/bin/python scripts/release/export_runtime.py "$work/backend/packages"
tar --exclude=__pycache__ --exclude=.ruff_cache --exclude=".env*" -cf - personainsight-api/src db/core db/console licenses config/*.yaml config/memory/*.yaml | tar -C "$work/backend/app" -xf -
chmod -R a+rX "$work/backend"
cat > "$work/backend/Dockerfile" <<'EOF'
ARG BASE=python:3.12.10-slim-bookworm
FROM ${BASE}
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HOME=/tmp MEM0_TELEMETRY=false PYTHONPATH=/app/personainsight-api/src:/opt/packages
COPY packages /opt/packages
COPY app/ ./
RUN mkdir -p .runtime .demo-data && chown -R 10001:10001 .runtime .demo-data
USER 10001:10001
ARG PERSONA_VERSION=local
LABEL org.opencontainers.image.title="personainsight-backend" org.opencontainers.image.version="${PERSONA_VERSION}"
RUN python -c "from mem0 import Memory; from personainsight.api.application import build_app; from personainsight.cli.bootstrap_admin import bootstrap_admin; from personainsight.mcp.server import create_server; build_app()"
EXPOSE 8000
CMD ["python","-m","personainsight"]
EOF
version=${PERSONA_VERSION:-$(.venv/bin/python -c 'from personainsight.core.config import os; print(os.getenv("PERSONA_VERSION","local"))')}
docker build --pull=false --network=none --build-arg BASE="$base" --build-arg PERSONA_VERSION="$version" -t "personainsight-backend:$version" "$work/backend"
[[ ${1:-} == backend ]] && exit 0
tar -C personainsight-console --exclude=node_modules --exclude=.next --exclude='.env*' -cf - . | tar -C "$work/ui" -xf -
cp -a personainsight-console/node_modules "$work/ui/"
(cd "$work/ui"; env -i PATH="$PATH" HOME="$HOME" CONTAINER_BUILD=1 NEXT_TELEMETRY_DISABLED=1 NEXT_PUBLIC_API_URL=/mem0-api API_INTERNAL_URL=http://backend:8000 ./node_modules/.bin/next build)
cp "$(command -v node)" "$work/console/node"
cp -a "$work/ui/.next/standalone" "$work/console/app"
cp -a "$work/ui/.next/static" "$work/console/app/.next/"
cp -a personainsight-console/public personainsight-console/LICENSE "$work/console/app/"
cat > "$work/console/Dockerfile" <<'EOF'
ARG BASE=python:3.12.10-slim-bookworm
FROM ${BASE}
COPY node /usr/local/bin/node
COPY app /app
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 HOSTNAME=0.0.0.0 PORT=3000 API_INTERNAL_URL=http://backend:8000
USER 10001:10001
ARG PERSONA_VERSION=local
LABEL org.opencontainers.image.title="personainsight-dashboard" org.opencontainers.image.version="${PERSONA_VERSION}"
RUN node --check server.js && test -f .next/server/app/api/auth/refresh/route.js
EXPOSE 3000
CMD ["/usr/local/bin/node","server.js"]
EOF
docker build --network=none --build-arg BASE="$base" --build-arg PERSONA_VERSION="$version" -t "personainsight-dashboard:$version" "$work/console"
