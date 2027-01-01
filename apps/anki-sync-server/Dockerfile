FROM rust:1.101.0-alpine3.23 AS builder

# Must match apps/anki-sync-server/metadata.yaml; checked by .github/scripts/apps.py.
ARG VERSION=26.11

RUN apk add --no-cache build-base protobuf

# --locked builds against the Cargo.lock that Anki released with, not newer crates.
RUN cargo install --locked --root /out \
  --git https://github.com/ankitects/anki.git --tag "${VERSION}" \
  anki-sync-server

FROM alpine:3.23

COPY --from=builder /out/bin/anki-sync-server /usr/local/bin/anki-sync-server

RUN install -d -o 1000 -g 1000 -m 0750 /config

# SYNC_USER1 (user:password) has no default on purpose: the server refuses to start without it.
ENV SYNC_BASE=/config \
  SYNC_HOST=0.0.0.0 \
  SYNC_PORT=8080

EXPOSE 8080

USER 1000:1000

# The server only shuts down cleanly on SIGINT, and as PID 1 it would ignore SIGTERM.
STOPSIGNAL SIGINT

CMD ["anki-sync-server"]
