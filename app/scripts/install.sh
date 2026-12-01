#!/bin/bash
# Install or update Dealfinder on Unraid. Run over SSH:
#   curl -fsSL https://raw.githubusercontent.com/bennybanano/norwegian-deals/main/app/scripts/install.sh | bash
# Optional: PORT=8085 (default 8080), REEFAPI_KEY=... (optional full-history checks)
set -euo pipefail
REPO="bennybanano/norwegian-deals"
SRC=/mnt/user/appdata/dealfinder-src
DATA=/mnt/user/appdata/dealfinder
PORT="${PORT:-8080}"

echo "==> Downloading the latest code"
rm -rf "$SRC" && mkdir -p "$SRC" "$DATA"
curl -fsSL "https://github.com/$REPO/archive/refs/heads/main.tar.gz" | tar xz -C "$SRC" --strip-components=1

echo "==> Building the image (first time takes a few minutes)"
docker build -q -t dealfinder:latest "$SRC/app" >/dev/null

echo "==> Starting the container on port $PORT"
chown -R 99:100 "$DATA"
docker rm -f dealfinder >/dev/null 2>&1 || true
docker run -d --name dealfinder --restart unless-stopped \
  -p "$PORT:8080" -v "$DATA:/data" -e TZ=Europe/Oslo \
  ${REEFAPI_KEY:+-e REEFAPI_KEY="$REEFAPI_KEY"} dealfinder:latest >/dev/null

echo -n "==> Waiting for it to start"
for i in $(seq 1 30); do curl -fs "http://localhost:$PORT/healthz" >/dev/null 2>&1 && break; echo -n "."; sleep 2; done; echo
curl -fs "http://localhost:$PORT/healthz" >/dev/null || { echo "Did not start. Logs:"; docker logs --tail 30 dealfinder; exit 1; }

if [ ! -f "$DATA/.first-update-started" ]; then
  curl -fs -X POST "http://localhost:$PORT/settings/refresh" >/dev/null && touch "$DATA/.first-update-started"
  echo "==> First data update started in the background (about an hour)."
fi
IP=$(hostname -I 2>/dev/null | awk '{print $1}')
echo "==> Done. Open http://${IP:-<server-ip>}:$PORT"
