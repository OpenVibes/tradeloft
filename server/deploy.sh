#!/bin/bash
# Copy the project to a server over SSH, build, run the tests inside the image, then (re)start it.
# Usage: server/deploy.sh [ssh-host]   (default: $TRADELOFT_HOST or "my-server")
set -euo pipefail
cd "$(dirname "$0")/.."
HOST="${1:-${TRADELOFT_HOST:-my-server}}"
DIR="${TRADELOFT_DIR:-Desktop/tradeloft}"
rsync -az --delete --exclude .git --exclude .venv --exclude __pycache__ --exclude '*.egg-info' --exclude .pytest_cache \
  --exclude server/.env --exclude android/ --exclude ios/ --exclude site/ --exclude brand/ --exclude node_modules/ \
  --exclude tools/ --exclude dist/ ./ "$HOST:$DIR/"
ssh "$HOST" bash -s -- "$DIR" "${TRADELOFT_PORT:-8720}" <<'REMOTE'
set -euo pipefail
cd ~/"$1/server"; PORT="$2"
if [ -f .env ]; then set -a; . ./.env; set +a; fi
docker compose build -q
if ! docker run --rm --network none --entrypoint python tradeloft-api -m pytest -q -p no:cacheprovider /src/tests > /tmp/tradeloft-tests.log 2>&1; then
  tail -15 /tmp/tradeloft-tests.log; echo "Tests failed, not restarting. See /tmp/tradeloft-tests.log on the server."; exit 1
fi
tail -1 /tmp/tradeloft-tests.log
docker compose up -d 2>&1 | tail -1
want=$(docker image inspect -f '{{.Id}}' tradeloft-api); got=$(docker inspect -f '{{.Image}}' tradeloft-api-1)
[ "$want" = "$got" ] || { echo "The running container isn't the new build."; exit 1; }
for _ in $(seq 1 20); do
  h=$(curl -fsS -m 3 "http://127.0.0.1:$PORT/api/v1/health" 2>/dev/null || true)
  case "$h" in *tradeloft*) echo "$h"; exit 0;; esac
  sleep 2
done
echo "Tradeloft isn't answering on port $PORT (got: $h). See: docker logs tradeloft-api-1"; exit 1
REMOTE
