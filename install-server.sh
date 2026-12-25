#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Installs jobBench as a systemd service, plus a timer that updates it from GitHub.
# Safe to re-run. Set JOBBENCH_AUTOUPDATE=no to skip the updater,
# or JOBBENCH_REPO=you/jobbench to follow your own fork.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
user="$(id -un)"
repo="${JOBBENCH_REPO:-JesseOSteele/JobBench}"
mkdir -p "$HOME/.local/share/jobbench"
rm -rf "$HOME/jobbench"
mkdir -p "$HOME/jobbench"
cp -r "$here/app/." "$HOME/jobbench/"

sudo tee /etc/systemd/system/jobbench.service >/dev/null <<UNIT
[Unit]
Description=jobBench job tracker
After=network.target

[Service]
User=$user
ExecStart=$(command -v python3) $HOME/jobbench/server.py
Restart=on-failure
Environment=JOBBENCH_DATA=$HOME/.local/share/jobbench

[Install]
WantedBy=multi-user.target
UNIT

if [[ ${JOBBENCH_AUTOUPDATE:-yes} == yes && -f $here/deploy/update.sh ]]; then
  install -m 755 "$here/deploy/update.sh" "$HOME/jobbench-update.sh"
  sudo tee /etc/systemd/system/jobbench-update.service >/dev/null <<UNIT
[Unit]
Description=jobBench self-update
After=network-online.target

[Service]
Type=oneshot
User=$user
Environment=JOBBENCH_REPO=$repo
ExecStart=$HOME/jobbench-update.sh
UNIT
  sudo tee /etc/systemd/system/jobbench-update.timer >/dev/null <<UNIT
[Unit]
Description=Check GitHub for jobBench updates

[Timer]
OnBootSec=2min
OnUnitActiveSec=5min
RandomizedDelaySec=30

[Install]
WantedBy=timers.target
UNIT
  # Lets the updater restart jobBench, and nothing else, without a password.
  echo "$user ALL=(root) NOPASSWD: $(command -v systemctl) restart jobbench" | sudo tee /etc/sudoers.d/jobbench >/dev/null
  sudo chmod 440 /etc/sudoers.d/jobbench
  sudo visudo -cf /etc/sudoers.d/jobbench >/dev/null
fi

sudo systemctl daemon-reload
sudo systemctl enable jobbench
sudo systemctl restart jobbench
if [[ ${JOBBENCH_AUTOUPDATE:-yes} == yes && -f $here/deploy/update.sh ]]; then
  sudo systemctl enable --now jobbench-update.timer
fi
sleep 1
systemctl is-active jobbench
echo "jobBench is running. Next: sudo tailscale serve --bg 8765"
