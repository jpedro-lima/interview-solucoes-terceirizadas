FROM node:22-alpine AS build
WORKDIR /app

COPY --from=front package.json package-lock.json ./
RUN --mount=type=cache,target=/root/.npm \
    npm ci

COPY --from=front index.html vite.config.ts tsconfig.json tsconfig.app.json tsconfig.node.json ./
COPY --from=front public ./public
COPY --from=front src ./src
RUN npm run build

FROM nginx:alpine

RUN apk add --no-cache openssl
COPY nginx.conf /etc/nginx/conf.d/default.conf

COPY --chmod=755 generate-cert.sh /docker-entrypoint.d/40-generate-cert.sh
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 443
