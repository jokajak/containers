FROM debian:bookworm-slim

# Versions must match apps/geyser-mc/metadata.yaml (checked by .github/scripts/apps.py).
# The jars are pinned to a specific build and verified against their SHA-256 digest.
ARG DEBIAN_FRONTEND=noninteractive
ARG GEYSER_PORT=19132/udp
ARG GEYSER_VERSION=2.7.0
ARG GEYSER_BUILD=822
ARG GEYSER_SHA256=74963cfc5bc1c19a0df6f2cafb690bc61a729bf9a274a6d8b0516c8733ac0421
ARG GEYSER_CONNECT_VERSION=1.0.0
ARG GEYSER_CONNECT_BUILD=36
ARG GEYSER_CONNECT_SHA256=32c27d621bfebe64c40a2ff88efeb4a804e10afa5dcf5bccce018fc11c064727
ARG GEYSER_URL_BASE=https://download.geysermc.org/v2/projects
ARG GEYSER_UID=1001
ARG GEYSER_GID=1001

# openjdk-17 is the Java release Debian bookworm ships; it is the runtime Geyser 2.7 targets.
RUN apt-get update \
  && apt-get install --yes --no-install-recommends \
  openjdk-17-jre-headless \
  curl \
  ncat \
  unzip \
  vim \
  && apt-get clean \
  && rm --recursive --force /var/lib/apt/lists/* /tmp/* /var/tmp/*

RUN mkdir -p /opt/geyser/extensions \
  && curl --fail --location --silent --show-error \
    --output /opt/geyser/Geyser-Standalone.jar \
    "${GEYSER_URL_BASE}/geyser/versions/${GEYSER_VERSION}/builds/${GEYSER_BUILD}/downloads/standalone" \
  && echo "${GEYSER_SHA256}  /opt/geyser/Geyser-Standalone.jar" | sha256sum --check --strict \
  && curl --fail --location --silent --show-error \
    --output /opt/geyser/extensions/GeyserConnect.jar \
    "${GEYSER_URL_BASE}/geyserconnect/versions/${GEYSER_CONNECT_VERSION}/builds/${GEYSER_CONNECT_BUILD}/downloads/geyserconnect" \
  && echo "${GEYSER_CONNECT_SHA256}  /opt/geyser/extensions/GeyserConnect.jar" | sha256sum --check --strict

COPY entrypoint.sh /opt/geyser/entrypoint.sh

# The service user is created before the data directory so the directory can be owned by it.
RUN groupadd --system --gid "${GEYSER_GID}" geyser \
  && useradd --system --no-create-home --home-dir /var/lib/geyser --shell /usr/sbin/nologin \
    --uid "${GEYSER_UID}" --gid "${GEYSER_GID}" geyser \
  && install --directory --owner geyser --group geyser --mode 0750 /var/lib/geyser /var/lib/geyser/extensions

ENV GEYSER_HOME=/var/lib/geyser
WORKDIR /var/lib/geyser

# Declared after the directory is owned by geyser, so fresh named volumes inherit that ownership.
VOLUME /var/lib/geyser

USER geyser

EXPOSE ${GEYSER_PORT}

CMD ["/opt/geyser/entrypoint.sh"]
