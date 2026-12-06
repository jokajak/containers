#!/usr/bin/env bash
# Builds the geyser-mc image and checks non-root startup against a fresh named volume.
#
# Requires a running Docker daemon. Set SKIP_BUILD=1 with IMAGE=<ref> to test an
# image that already exists locally.
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RUN_ID="$$"
IMAGE="${IMAGE:-geyser-mc:startup-test-${RUN_ID}}"
VOLUME="geyser-startup-${RUN_ID}"
CONTAINER="geyser-startup-${RUN_ID}"
EXPECTED_UID="${EXPECTED_UID:-1001}"
STARTUP_SECONDS="${STARTUP_SECONDS:-30}"

cleanup() {
  docker rm --force "${CONTAINER}" >/dev/null 2>&1 || true
  docker volume rm "${VOLUME}" >/dev/null 2>&1 || true
}
trap cleanup EXIT

fail() {
  echo "FAIL: $*" >&2
  docker logs "${CONTAINER}" 2>&1 | tail -n 50 >&2 || true
  exit 1
}

if ! docker info >/dev/null 2>&1; then
  echo "Docker daemon is not reachable; this test needs Docker." >&2
  exit 2
fi

if [[ "${SKIP_BUILD:-0}" != "1" ]]; then
  docker build --tag "${IMAGE}" "${APP_DIR}"
fi

docker volume create "${VOLUME}" >/dev/null
docker run --detach --name "${CONTAINER}" --volume "${VOLUME}:/var/lib/geyser" "${IMAGE}" >/dev/null

sleep "${STARTUP_SECONDS}"
[[ "$(docker inspect --format '{{.State.Running}}' "${CONTAINER}")" == "true" ]] \
  || fail "container exited during startup"

uid="$(docker exec "${CONTAINER}" id -u)"
[[ "${uid}" == "${EXPECTED_UID}" ]] || fail "expected uid ${EXPECTED_UID}, got ${uid}"
[[ "${uid}" != "0" ]] || fail "container runs as root"

docker exec "${CONTAINER}" sh -c 'test "$(stat -c %U /var/lib/geyser)" = geyser' \
  || fail "/var/lib/geyser is not owned by geyser"
docker exec "${CONTAINER}" sh -c 'test -w /var/lib/geyser/extensions' \
  || fail "/var/lib/geyser/extensions is not writable by the service user"
docker exec "${CONTAINER}" sh -c 'test -L /var/lib/geyser/extensions/GeyserConnect.jar' \
  || fail "GeyserConnect.jar was not linked into the data volume"

# Restarting against the same volume must succeed: the symlinks already exist.
docker restart "${CONTAINER}" >/dev/null
sleep "${STARTUP_SECONDS}"
[[ "$(docker inspect --format '{{.State.Running}}' "${CONTAINER}")" == "true" ]] \
  || fail "container did not stay up after restart (symlink handling?)"
docker exec "${CONTAINER}" sh -c 'test -L /var/lib/geyser/extensions/GeyserConnect.jar' \
  || fail "symlink missing after restart"

echo "geyser-mc startup test passed (uid ${uid}, fresh volume ${VOLUME})"
