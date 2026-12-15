# Root of the reviewed manifest only. No desktop node_modules or Next build cache.
ARG NODE_IMAGE
FROM ${NODE_IMAGE}
WORKDIR /srv/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --omit=dev --ignore-scripts --no-audit --no-fund
COPY frontend/classroom/ ./classroom/
COPY tools/classroom/media-origins.mjs /srv/tools/classroom/media-origins.mjs
RUN node --input-type=module -e "await Promise.all(['ws','yjs','y-prosemirror','prosemirror-model'].map(name=>import(name)))"
USER node
ENTRYPOINT ["node", "classroom/sync.mjs"]
