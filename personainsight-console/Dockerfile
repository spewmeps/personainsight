FROM node:22-bookworm-slim AS build
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1 CONTAINER_BUILD=1 NEXT_PUBLIC_API_URL=/mem0-api
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
RUN corepack enable && pnpm install --frozen-lockfile
COPY . .
RUN pnpm build

FROM node:22-bookworm-slim
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 HOSTNAME=0.0.0.0 PORT=3000
COPY --from=build --chown=node:node /app/.next/standalone/ ./
COPY --from=build --chown=node:node /app/.next/static/ ./.next/static/
COPY --from=build --chown=node:node /app/public/ ./public/
COPY --from=build --chown=node:node /app/LICENSE ./LICENSE
COPY --chmod=755 entrypoint.sh ./entrypoint.sh
USER node
ARG PERSONA_VERSION=local
LABEL org.opencontainers.image.title="personainsight-dashboard" org.opencontainers.image.version="${PERSONA_VERSION}"
RUN node --check server.js && test -f .next/server/app/api/auth/refresh/route.js
EXPOSE 3000
ENTRYPOINT ["/app/entrypoint.sh"]
CMD ["node", "server.js"]
