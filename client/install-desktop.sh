#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Run on your Linux PC: bash client/install-desktop.sh https://your-server.your-tailnet.ts.net
set -euo pipefail
url="${1:?Give your Jobbench address, e.g. https://server.tailnet.ts.net}"
here="$(cd "$(dirname "$0")/.." && pwd)"
icons="$HOME/.local/share/icons/hicolor/scalable/apps"
apps="$HOME/.local/share/applications"
mkdir -p "$icons" "$apps"
cp "$here/app/static/icon.svg" "$icons/jobbench.svg"
exec_line="xdg-open $url"
for b in chromium brave google-chrome-stable vivaldi-stable microsoft-edge-stable; do
  if command -v "$b" >/dev/null; then exec_line="$b --app=$url"; break; fi
done
cat > "$apps/jobbench.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=Jobbench
Comment=Job tracker
Exec=$exec_line
Icon=jobbench
Categories=Office;
DESK
echo "Installed. Search for Jobbench in your app launcher."
[[ $exec_line == xdg-open* ]] && echo "Tip: install chromium and re-run this to get its own window."
true
