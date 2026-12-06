#!/bin/bash
set -euo pipefail

GEYSER_HOME="${GEYSER_HOME:-/var/lib/geyser}"

mkdir -p "${GEYSER_HOME}/extensions"

# Link embedded extensions. -f replaces existing links and -n stops ln from
# following an existing directory link, so restarts with a persisted volume work.
find /opt/geyser/extensions/ -mindepth 1 -maxdepth 1 \
  -exec ln -sfn "{}" "${GEYSER_HOME}/extensions/" \;

cd "${GEYSER_HOME}"

exec /usr/bin/java \
  -Xms"${GEYSER_MIN_MEM:-1G}" \
  -Xmx"${GEYSER_MAX_MEM:-2G}" \
  -jar /opt/geyser/Geyser-Standalone.jar --nogui
