FROM python:3.12.10-slim-bookworm
WORKDIR /app
ARG WITH_GAUSSDB=0
# Provide system libpq when no external client directory is mounted.
RUN if [ "$WITH_GAUSSDB" = "1" ]; then apt-get update && \
    apt-get install -y --no-install-recommends libpq5 libkeyutils1 libstdc++6 && \
    rm -rf /var/lib/apt/lists/*; fi
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HOME=/tmp MEM0_TELEMETRY=false
COPY personainsight-api/requirements.lock ./
RUN pip install --no-cache-dir --require-hashes -r requirements.lock && pip check
COPY personainsight-api/requirements-gaussdb.txt ./
RUN if [ "$WITH_GAUSSDB" = "1" ]; then pip install --no-cache-dir --no-deps --require-hashes -r requirements-gaussdb.txt && pip check; fi
COPY personainsight-api/src/ personainsight-api/src/
COPY licenses/ licenses/
ENV PYTHONPATH=/app/personainsight-api/src
COPY config/ config/
COPY db/core/ db/core/
COPY db/console/ db/console/
RUN mkdir -p .runtime .demo-data && chown -R 10001:10001 .runtime .demo-data
USER 10001:10001
ARG PERSONA_VERSION=local
LABEL org.opencontainers.image.title="personainsight-backend" org.opencontainers.image.version="${PERSONA_VERSION}"
RUN python -c "from mem0 import Memory; from personainsight.api.application import build_app; from personainsight.cli.bootstrap_admin import bootstrap_admin; from personainsight.mcp.server import create_server; build_app()"
EXPOSE 8000
CMD ["python","-m","personainsight"]
