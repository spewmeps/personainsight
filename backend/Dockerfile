FROM python:3.13-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HOME=/tmp XDG_CACHE_HOME=/opt/cache MEM0_TELEMETRY=false
COPY backend/requirements.txt backend/requirements.lock ./
RUN pip install --no-cache-dir -r requirements.txt -c requirements.lock && pip check
COPY backend/ backend/
RUN python -c 'from backend.server.upstream import server_archive; server_archive()' && chmod -R a+rX /opt/cache
COPY data/fixtures/ data/fixtures/
COPY data/user_data/ data/user_data/
COPY config/ config/
COPY LICENSE.mem0 ./
RUN mkdir -p .runtime .demo-data && chown -R 10001:10001 .runtime .demo-data
USER 10001:10001
EXPOSE 8000
CMD ["python","-m","backend"]
