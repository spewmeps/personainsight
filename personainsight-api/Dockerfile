FROM python:3.13-slim
WORKDIR /app
ARG WITH_GAUSSDB=0
# The vendor GSSAPI libraries depend on these system runtimes.
RUN if [ "$WITH_GAUSSDB" = "1" ]; then apt-get update && \
    apt-get install -y --no-install-recommends libkeyutils1 libstdc++6 && \
    rm -rf /var/lib/apt/lists/*; fi
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HOME=/tmp XDG_CACHE_HOME=/opt/cache MEM0_TELEMETRY=false
COPY personainsight-api/requirements.lock ./
RUN pip install --no-cache-dir --require-hashes -r requirements.lock && pip check
COPY personainsight-api/src/ personainsight-api/src/
COPY licenses/ licenses/
ENV PYTHONPATH=/app/personainsight-api/src
RUN python -c 'from personainsight.providers.memory.mem0.upstream import server_archive; server_archive()' && chmod -R a+rX /opt/cache
COPY config/ config/
COPY db/core/ db/core/
COPY db/console/ db/console/
RUN mkdir -p .runtime .demo-data && chown -R 10001:10001 .runtime .demo-data
USER 10001:10001
EXPOSE 8000
CMD ["python","-m","personainsight"]
