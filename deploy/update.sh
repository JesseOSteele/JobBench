#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Jobbench self-updater. Run by a systemd timer. Checks GitHub for a newer commit,
# installs it, and rolls back if the app doesn't come back up healthy.
set -euo pipefail
REPO="${JOBBENCH_REPO:-JesseOSteele/JobBench}"
BRANCH="${JOBBENCH_BRANCH:-main}"
API="${GITHUB_API:-https://api.github.com}"
CODELOAD="${GITHUB_CODELOAD:-https://codeload.github.com}"
APP="${JOBBENCH_APP:-$HOME/jobbench}"
STATE="${JOBBENCH_STATE:-$HOME/.local/share/jobbench-updater}"
RESTART="${JOBBENCH_RESTART:-sudo systemctl restart jobbench}"
HEALTH="${JOBBENCH_HEALTH:-http://127.0.0.1:8765/api/jobs}"
SELF="$(readlink -f "$0")"

mkdir -p "$STATE"
exec 9>"$STATE/lock"
flock -n 9 || exit 0

latest=$(curl -fsSL --max-time 20 -H 'Accept: application/vnd.github.sha' "$API/repos/$REPO/commits/$BRANCH")
[[ $latest =~ ^[0-9a-f]{40}$ ]] || { echo "Unexpected reply from GitHub"; exit 1; }
if [[ $latest == "$(cat "$STATE/current" 2>/dev/null || true)" || $latest == "$(cat "$STATE/failed" 2>/dev/null || true)" ]]; then
  exit 0
fi

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
fail() { echo "$latest" > "$STATE/failed"; echo "Update ${latest:0:7} skipped: $1"; exit 1; }

curl -fsSL --max-time 60 "$CODELOAD/$REPO/tar.gz/$latest" | tar -xz -C "$work" --strip-components=1
[[ -f $work/app/server.py ]] || fail "download has no app/server.py"
python3 -I -m py_compile "$work"/app/*.py || fail "Python files don't compile"
find "$work" -name __pycache__ -prune -exec rm -rf {} +

rm -rf "$APP.prev"
mv "$APP" "$APP.prev"
mkdir "$APP"
cp -r "$work/app/." "$APP/"

rollback() {
  rm -rf "$APP"
  mv "$APP.prev" "$APP"
  $RESTART 9>&- || true
  fail "app didn't start, rolled back"
}
$RESTART 9>&- || rollback
ok=0
for _ in 1 2 3 4 5 6 7 8 9 10; do
  sleep 1
  if curl -fsS --max-time 3 "$HEALTH" >/dev/null 2>&1; then ok=1; break; fi
done
[[ $ok == 1 ]] || rollback

echo "$latest" > "$STATE/current"
echo "Updated to ${latest:0:7}"
# Refresh this script too. A new file is moved into place so the running copy is untouched.
if [[ -f $work/deploy/update.sh ]]; then
  install -m 755 "$work/deploy/update.sh" "$SELF.new" && mv "$SELF.new" "$SELF" || true
fi
