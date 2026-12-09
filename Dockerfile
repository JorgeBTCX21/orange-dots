# Stage 1: bundle the pinned JS libraries so the image works without any CDN.
FROM node:20-alpine AS vendor
WORKDIR /build
COPY package.json build.mjs ./
RUN npm install --no-audit --no-fund && mkdir -p app && node build.mjs

# Stage 2: tiny runtime (Python standard library only).
FROM python:3.12-alpine
WORKDIR /srv
COPY server.py electrum.py ./
COPY app ./app
COPY --from=vendor /build/app/vendor ./app/vendor

# Defaults = desktop behaviour (mempool.space, your node or your Electrum server).
# The Umbrel package sets SOURCES=node.
ENV HOST=0.0.0.0 \
    PORT=8735 \
    SOURCES=public,node,electrum \
    ELECTRUM_URL=tcp://umbrel.local:50001 \
    NODE_URL=http://umbrel.local:3006 \
    PYTHONUNBUFFERED=1

EXPOSE 8735
USER 1000:1000
CMD ["python", "server.py", "--no-browser"]
