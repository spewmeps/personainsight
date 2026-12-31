#!/usr/bin/env bash
# Build a reusable dependency image from a clean, locally tagged CPython runtime.
set -euo pipefail
cd "$(dirname "$0")/../.."
base=${OFFLINE_BASE:-profile-python:cp312}
image=python:3.12.10-slim-bookworm
out=${BACKEND_OUTPUT_DIR:-/tmp/images}
export UV_OFFLINE=1
docker image inspect "$base" >/dev/null
docker run --rm --pull=never --network=none "$base" python -c 'import platform; assert platform.python_version()=="3.12.10" and platform.machine()=="x86_64"'
make check-lock
mkdir -p .runtime "$out"
work=$(mktemp -d "$PWD/.runtime/python-base.XXXXXXXX")
tmp=$(mktemp -d "$out/.python-base.XXXXXXXX")
trap 'rm -r -- "$work" "$tmp"' EXIT
.venv/bin/python scripts/release/export_runtime.py "$work/packages"
.venv/bin/python scripts/database/gaussdb/export_client.py "${GAUSSDB_KIT_DIR:-.runtime/gaussdb-check}" "$work"
install -m 755 scripts/database/gaussdb/container.sh "$work/entrypoint.sh"
chmod -R a+rX "$work/packages" "$work/gaussdb"
cat > "$work/Dockerfile" <<'EOF'
ARG BASE=profile-python:cp312
FROM ${BASE}
ENV PIP_NO_INDEX=1 PIP_DISABLE_PIP_VERSION_CHECK=1 LD_LIBRARY_PATH=/opt/gaussdb/Centralized/lib
COPY packages/ /usr/local/lib/python3.12/site-packages/
COPY gaussdb/ /opt/gaussdb/
COPY entrypoint.sh /usr/local/bin/backend-entrypoint
# Register libpq for ctypes.find_library. The entrypoint selects the client at runtime.
RUN ln -s /opt/gaussdb/Centralized/lib/libpq.so.5 /usr/local/lib/libpq.so.5 && ldconfig && python -m pip check
RUN for mode in Centralized Distributed; do \
    MEM0_DB_DRIVER=gaussdb MEM0_GAUSSDB_MODE="$mode" backend-entrypoint python -B -c 'import gaussdb, os; from gaussdb.conninfo import conninfo_to_dict; assert gaussdb.__version__ == "1.0.4"; assert os.environ["MEM0_GAUSSDB_LIB_DIR"] + "/libpq.so." in open("/proc/self/maps").read(); print(gaussdb.__version__, gaussdb.pq.version(), conninfo_to_dict("host=localhost dbname=test"))' || exit 1; done
LABEL org.opencontainers.image.title="PersonaInsight offline Python 3.12.10 with GaussDB 1.0.4"
ENTRYPOINT ["/usr/local/bin/backend-entrypoint"]
CMD ["python3"]
EOF
docker build --network=none --pull=false --build-arg BASE="$base" -t "$image" "$work"
archive=python-3.12.10-slim-bookworm-linux-amd64.tar.gz
docker save "$image" | gzip -6 > "$tmp/$archive"
(cd "$tmp" && sha256sum "$archive" > "$archive.sha256")
mv "$tmp"/* "$out/"
echo "$image -> $out/$archive"
