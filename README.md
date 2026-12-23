# Jobbench

A small, self-hosted job tracker for people who fix and make things. Track jobs, clients, devices,
parts, time and pay, with iFixit manuals and guides pulled in automatically. Free software under the GPL-3.0.

![licence](https://img.shields.io/badge/licence-GPL--3.0--or--later-blue)

## What it does
- **Jobs:** client jobs, favours and personal projects, with deadlines, addresses, notes and status.
- **Pay:** fixed price or hourly rate. Hourly shows what to expect from your tracked time; fixed shows what it worked out per hour.
- **Time:** a start/stop timer on every job. Dashboard shows money owed, expected profit and overdue jobs.
- **Parts:** parts to buy and on the way, with cost, shop links, courier tracking links and expected delivery dates.
- **Clients:** one record per client, filled in as you add jobs. Edit their details in one place, download everything held on them, or erase their personal details or the client and all their jobs.
- **Devices:** the things you own or are working on, with an optional link to your iFixit Workbench page.
- **Manuals:** search iFixit for a device, then view or save its repair guides and manuals for offline use.
- **Your own PDFs:** attach quotes, invoices or manuals to any job or device.
- **Apple Calendar:** deadlines and parcel dates are pushed to an iCloud calendar (optional).
- **iPhone:** installs as a home screen app, plus a widget through the free Scriptable app.
- **Export:** spreadsheet (CSV) and calendar (.ics) downloads.

It is a single Python file using only the standard library, with a SQLite database and a plain HTML front end. No build step.

## Requirements
- A Linux server with Python 3.8+ and systemd (a free-tier cloud VM or a Raspberry Pi is plenty).
- [Tailscale](https://tailscale.com) is recommended so it stays private. Jobbench has no login of its own:
  **anyone who can reach it can read and change your data.** Don't expose it to the open internet.

## Install
On the server:

    git clone https://github.com/JesseOSteele/JobBench.git
    bash JobBench/install-server.sh
    sudo tailscale serve --bg 8765

`tailscale serve` prints your private HTTPS address. Open it on any device on your tailnet.

- **Desktop app (Linux):** `bash JobBench/client/install-desktop.sh https://YOUR-ADDRESS`
- **iPhone / Mac:** open the address in Safari and use Add to Home Screen (iPhone) or Add to Dock (Mac).
- **iPhone widget:** open `/widget` on your address and follow the page.

## Apple Calendar (optional)
Create an iCloud calendar called **Jobs**, make an app-specific password at account.apple.com, then on the server run

    python3 ~/jobbench/setup_icloud.py

Sync is one way, from Jobbench to Calendar. The password is stored in `~/.config/jobbench/icloud.json`
(readable only by you). Delete that file to disconnect.

## Updates
`install-server.sh` also sets up a timer that checks this repository every five minutes. If there is a newer
commit it downloads it, checks it compiles, installs it, and rolls back automatically if the app doesn't start.
Your data is never touched. Things to know:
- The server will run whatever is on the `main` branch of the repository it follows. If you fork Jobbench,
  install with `JOBBENCH_REPO=you/jobbench bash install-server.sh`, and use two-factor authentication on your GitHub account.
- To turn automatic updates off, install with `JOBBENCH_AUTOUPDATE=no`, or run `sudo systemctl disable --now jobbench-update.timer`.
- Check on it with `systemctl status jobbench-update.timer` and `journalctl -u jobbench-update`.

## Your data
Everything is in `~/.local/share/jobbench` on the server: the database, saved guides and uploaded PDFs.
Back it up by copying that folder.

## Client data and privacy
Jobbench stores names, contact details and addresses, which is personal data. It stays on your own server and never goes to GitHub.
If you keep other people's details for paid work, UK GDPR applies to you. This is not legal advice, but in short:
keep only what you need, delete it when you no longer need it (HMRC expects business records for at least five years), keep the server
private and its disk encrypted, and be able to give someone their data or delete it on request. The Clients tab has buttons for both.
The ICO has a short online check for whether you need to register. If you use the Apple Calendar sync, job addresses are also stored in your iCloud calendar.

## About iFixit
Manuals and guides come from iFixit's public API and are licensed for non-commercial use. Personal projects are fine.
For paid client work, check with iFixit (api@ifixit.com) before relying on it. Jobbench isn't affiliated with iFixit.

## Contributing
Issues and pull requests are welcome. Keep the app dependency-free and the front end build-free.

## Licence
Copyright (C) 2026 Jesse Steele. Jobbench is free software: you can redistribute it and/or modify it under the terms of the
GNU General Public License as published by the Free Software Foundation, either version 3 of the License, or
(at your option) any later version. See [LICENSE](LICENSE).
