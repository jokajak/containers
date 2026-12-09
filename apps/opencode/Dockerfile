ARG VERSION=2.5.1
FROM ghcr.io/anomalyco/opencode:${VERSION}
USER root
RUN apk add --no-cache git github-cli python3 py3-pip py3-virtualenv bash curl nodejs npm ca-certificates \
    && git config --system credential.https://github.com.helper '' \
    && git config --system --add credential.https://github.com.helper '!gh auth git-credential'
RUN mkdir -p /home/opencode \
    && chown 1000:1000 /home/opencode
ENV HOME=/home/opencode
USER 1000:1000
