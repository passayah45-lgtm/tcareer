FROM livekit/livekit-server@sha256:25cd902de7cacbd5f1f779f6a6ac1eae20ba8f56b0935934ce6b0ab80d1e3d20 AS media
FROM node:22-alpine
COPY --from=media /livekit-server /usr/local/bin/livekit-server
WORKDIR /app
COPY boundary.mjs presenter.mjs media-origins.mjs ./
USER node
ENTRYPOINT ["node","boundary.mjs"]
