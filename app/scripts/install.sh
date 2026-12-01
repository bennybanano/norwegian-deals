#!/bin/bash
# Install or update Dealfinder on Unraid. Run over SSH:
#   curl -fsSL https://raw.githubusercontent.com/bennybanano/norwegian-deals/main/app/scripts/install.sh | bash
# Optional: PORT=8085 (default: the port used last time, else the first free one from 8080), REEFAPI_KEY=...
set -euo pipefail
REPO="bennybanano/norwegian-deals"
SRC=/mnt/user/appdata/dealfinder-src
DATA=/mnt/user/appdata/dealfinder

echo "==> Downloading the latest code"
rm -rf "$SRC" && mkdir -p "$SRC" "$DATA"
curl -fsSL "https://github.com/$REPO/archive/refs/heads/main.tar.gz" | tar xz -C "$SRC" --strip-components=1

echo "==> Building the image (first time takes a few minutes)"
docker build -q -t dealfinder:latest "$SRC/app" >/dev/null

chown -R 99:100 "$DATA"
docker rm -f dealfinder >/dev/null 2>&1 || true
# Port: as asked, else the one used last time, else the first free one from 8080 up
if [ -n "${PORT:-}" ]; then CANDIDATES="$PORT"
elif [ -f "$DATA/.port" ]; then CANDIDATES="$(cat "$DATA/.port") $(seq 8080 8099)"
else CANDIDATES="$(seq 8080 8099)"; fi
PORT=""
for p in $CANDIDATES; do
  if docker run -d --name dealfinder --restart unless-stopped \
       -p "$p:8080" -v "$DATA:/data" -e TZ=Europe/Oslo \
       ${REEFAPI_KEY:+-e REEFAPI_KEY="$REEFAPI_KEY"} dealfinder:latest >/dev/null 2>&1; then PORT=$p; break; fi
  docker rm -f dealfinder >/dev/null 2>&1 || true
done
[ -n "$PORT" ] || { echo "Could not start: no free port among: $CANDIDATES"; exit 1; }
echo "$PORT" > "$DATA/.port"
echo "==> Started on port $PORT"

echo -n "==> Waiting for it to start"
for i in $(seq 1 30); do curl -fs "http://localhost:$PORT/healthz" >/dev/null 2>&1 && break; echo -n "."; sleep 2; done; echo
curl -fs "http://localhost:$PORT/healthz" >/dev/null || { echo "Did not start. Logs:"; docker logs --tail 30 dealfinder; exit 1; }

# Start a (free) data update so new features get their data straight away; it skips pages read recently
curl -fs -X POST "http://localhost:$PORT/settings/refresh" >/dev/null \
  && echo "==> Data update started in the background (first time 2-3 hours, later 10-20 minutes)."
IP=$(hostname -I 2>/dev/null | awk '{print $1}')
echo "==> Done. Open http://${IP:-<server-ip>}:$PORT"
