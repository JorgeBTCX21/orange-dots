# Stage 1: bundle the pinned JS libraries so the image works without any CDN.
FROM node:26.15.1-alpine AS vendor
WORKDIR /build
COPY package.json package-lock.json build.mjs ./
RUN npm ci --no-audit --no-fund && mkdir -p app && node build.mjs

# Stage 2: tiny runtime (Python standard library only).
FROM python:3.12-alpine
WORKDIR /srv
COPY server.py direct.py home.py electrum.py tor.py auth.py ./
COPY app ./app
COPY --from=vendor /build/app/vendor ./app/vendor

# Defaults = desktop behavior (mempool.space, your node or your Electrum server).
# The Umbrel package sets SOURCES=node.
# ALLOWED_HOSTS=*: on Umbrel the page arrives as umbrel.local, its IP or its Tailscale name,
# behind Umbrel's own login proxy. The standalone docker-compose.yml sets it back to local names.
# TOR=false: there is no Tor proxy inside the container (set TOR=auto and TOR_PROXY to use one).
# AUTH_FILE: a password set in the page is kept (as a hash) in /data; mount a volume there
# to keep it across restarts, or set APP_PASSWORD.
ENV HOST=0.0.0.0 \
    ALLOWED_HOSTS=* \
    TOR=false \
    AUTH_FILE=/data/auth.json \
    PORT=8735 \
    SOURCES=public,node,electrum \
    ELECTRUM_URL=tcp://umbrel.local:50001 \
    NODE_URL=http://umbrel.local:3006 \
    PYTHONUNBUFFERED=1

EXPOSE 8735
RUN mkdir -p /data && chown 1000:1000 /data
USER 1000:1000
CMD ["python", "server.py", "--no-browser"]
