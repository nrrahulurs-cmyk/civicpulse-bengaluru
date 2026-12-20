FROM node:22-alpine AS builder

ARG WORKSPACE_NAME
WORKDIR /workspace

COPY package.json package-lock.json* tsconfig.base.json ./
COPY packages/ ./packages/
COPY frontend/css/tokens.css ./frontend/css/
COPY frontend/css/fonts/ ./frontend/css/fonts/
COPY frontend/css/brand/ ./frontend/css/brand/
COPY apps/citizen-web/ ./apps/citizen-web/
COPY apps/gov-web/ ./apps/gov-web/

RUN npm ci --no-audit --no-fund
RUN npm --workspace=${WORKSPACE_NAME} run build

FROM node:22-alpine AS runner
ARG WORKSPACE_DIR
ARG APP_PORT=3000
WORKDIR /workspace

ENV NODE_ENV=production
RUN addgroup -S civic && adduser -S civic -G civic

COPY --from=builder /workspace/node_modules ./node_modules
COPY --from=builder /workspace/packages ./packages
COPY --from=builder /workspace/${WORKSPACE_DIR} ./${WORKSPACE_DIR}

USER civic
EXPOSE ${APP_PORT}

CMD ["sh", "-c", "npm --workspace=${WORKSPACE_NAME} run start"]
