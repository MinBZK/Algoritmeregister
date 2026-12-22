FROM node:22-alpine

# The runtime only runs `node`; the bundled package managers are unused here and
# only add scan surface (npm's copy of node-tar triggered CVE-2026-59873).
# nginx is used by the sidecar container, which runs this same image.
RUN rm -rf /usr/local/lib/node_modules/npm /usr/local/bin/npm /usr/local/bin/npx \
  /usr/local/lib/node_modules/corepack /usr/local/bin/corepack \
  /opt/yarn-v* /usr/local/bin/yarn /usr/local/bin/yarnpkg \
  && apk add --no-cache nginx \
  && addgroup -S nonroot \
  && adduser -S nonroot -G nonroot
USER nonroot

ENV APP_ROOT /app

COPY ./frontend/.output /app
CMD ["node", "/app/server/index.mjs"]

# Expose ports
EXPOSE 3000:3000
