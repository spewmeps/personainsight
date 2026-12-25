#!/usr/bin/env bash
# Build with an existing CPython 3.13 Linux runtime, the locked local venv and installed pnpm modules.
set -euo pipefail
cd "$(dirname "$0")/../.."
base=${OFFLINE_BASE:-profile-python:cp313}
docker image inspect "$base" >/dev/null
uv pip check
make check-lock
.venv/bin/python -m tests.integration.test_upstream
mkdir -p .runtime
work=$(mktemp -d "$PWD/.runtime/images.XXXXXXXX")
trap 'python3 -c "import shutil,sys; shutil.rmtree(sys.argv[1])" "$work"' EXIT
mkdir -p "$work"/{backend/app,backend/cache/mem0-demo,console,ui}
archive=$(.venv/bin/python -c 'from personainsight.providers.memory.mem0.upstream import server_archive; print(server_archive())')
cp "$archive" "$work/backend/cache/mem0-demo"
.venv/bin/python scripts/release/export_runtime.py "$work/backend/packages"
tar --exclude=__pycache__ --exclude=.ruff_cache --exclude=".env*" -cf - personainsight-api/src db/core db/console licenses config/*.yaml config/memory/*.yaml | tar -C "$work/backend/app" -xf -
chmod -R a+rX "$work/backend"
cat > "$work/backend/Dockerfile" <<'EOF'
ARG BASE=python:3.13-slim
FROM ${BASE}
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HOME=/tmp XDG_CACHE_HOME=/opt/cache MEM0_TELEMETRY=false PYTHONPATH=/app/personainsight-api/src:/opt/packages
COPY packages /opt/packages
COPY cache /opt/cache
COPY app/ ./
RUN mkdir -p .runtime .demo-data && chown -R 10001:10001 .runtime .demo-data
USER 10001:10001
CMD ["python","-m","personainsight"]
EOF
version=$(.venv/bin/python -c 'from personainsight.core.config import os; print(os.getenv("PERSONA_VERSION","local"))')
docker build --build-arg BASE="$base" -t "personainsight-backend:$version" "$work/backend"
[[ ${1:-} == backend ]] && exit 0
tar -C personainsight-console --exclude=node_modules --exclude=.next --exclude='.env*' -cf - . | tar -C "$work/ui" -xf -
cp -a personainsight-console/node_modules "$work/ui/"
(cd "$work/ui"; env -i PATH="$PATH" HOME="$HOME" CONTAINER_BUILD=1 NEXT_TELEMETRY_DISABLED=1 NEXT_PUBLIC_API_URL=/mem0-api API_INTERNAL_URL=http://backend:8000 ./node_modules/.bin/next build)
cp "$(command -v node)" "$work/console/node"
cp -a "$work/ui/.next/standalone" "$work/console/app"
cp -a "$work/ui/.next/static" "$work/console/app/.next/"
cp -a personainsight-console/public personainsight-console/LICENSE "$work/console/app/"
cat > "$work/console/Dockerfile" <<'EOF'
ARG BASE=python:3.13-slim
FROM ${BASE}
COPY node /usr/local/bin/node
COPY app /app
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 HOSTNAME=0.0.0.0 PORT=3000 API_INTERNAL_URL=http://backend:8000
USER 10001:10001
CMD ["/usr/local/bin/node","server.js"]
EOF
docker build --build-arg BASE="$base" -t "personainsight-dashboard:$version" "$work/console"
