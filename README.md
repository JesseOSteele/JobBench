<p align="center">
  <img src="assets/banner.png" alt="jobBench: track repair jobs, parts, time and pay" width="100%">
</p>

<p align="center">
  <a href="https://github.com/JesseOSteele/jobBench/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/JesseOSteele/jobBench?color=0a6cff&label=release"></a>
  <a href="https://github.com/JesseOSteele/jobBench/actions/workflows/ci.yml"><img alt="Tests" src="https://img.shields.io/github/actions/workflow/status/JesseOSteele/jobBench/ci.yml?branch=main&label=tests"></a>
  <a href="LICENSE"><img alt="Licence: GPL-3.0-or-later" src="https://img.shields.io/badge/licence-GPL--3.0--or--later-0a6cff"></a>
</p>

<p align="center">
  <a href="#features"><b>Features</b></a> &nbsp;·&nbsp;
  <a href="#download"><b>Download</b></a> &nbsp;·&nbsp;
  <a href="#server"><b>Self-hosting</b></a> &nbsp;·&nbsp;
  <a href="#privacy"><b>Privacy</b></a> &nbsp;·&nbsp;
  <a href="https://jesseosteele.github.io/openBench/"><b>openBench</b></a>
</p>

jobBench is a small, private job tracker for people who fix and make things. Keep your jobs, clients, devices, parts,
time and pay in one place, with iFixit repair manuals pulled in for whatever you're working on.
It is free software. Your data stays on your own computer or server, and nothing is sent to anyone.

<p align="center">
  <img src="docs/jobs.png" alt="The jobs dashboard" width="49%">
  <img src="docs/job.png" alt="Editing a job" width="49%">
</p>
<p align="center">
  <img src="docs/clients-dark.png" alt="Clients, in dark mode" width="49%">
  <img src="docs/phone-dark.png" alt="On a phone" width="23%">
  <img src="docs/phone-devices.png" alt="Devices on a phone" width="23%">
</p>

<a id="features"></a>

<h2><img src="assets/h-features.png" alt="Features" width="100%"></h2>

| | |
| --- | --- |
| **Jobs** | Paid client jobs, favours and personal projects, with deadlines, addresses, notes and status. |
| **Pay** | Fixed price or hourly rate. Hourly works out what you can expect from the time you've tracked. Fixed shows what it came to per hour. |
| **Time** | A Start button on every job. The dashboard shows what you're owed, expected profit and what's overdue. |
| **Parts** | Parts to buy and on the way, with price, shop links, courier tracking and expected delivery dates. |
| **Clients** | One record per client. Edit their details in one place, download everything held on them, or erase their personal details. |
| **Devices** | What you own or are working on, with a link to your iFixit Workbench page if you have one. |
| **Manuals** | Search iFixit for a device, then view or save its repair guides and manuals to read offline. |
| **Your own PDFs** | Attach quotes, invoices or manuals to any job or device. |
| **Apple Calendar** | Deadlines and parcel dates can go into an iCloud calendar (server version). |
| **iPhone** | Add it to your Home Screen, plus a widget through the free Scriptable app (server version). |
| **Backup and restore** | One file holds everything, and it moves between the desktop app and a server. |
| **Export** | Spreadsheet (CSV) and calendar (.ics) downloads. |

<a id="install"></a>

<a id="download"></a>

<h2><img src="assets/h-download.png" alt="Download" width="100%"></h2>

There are two ways to use jobBench: the desktop app below, or [on your own server](#server).

Download the latest version from the [Releases page](https://github.com/JesseOSteele/jobBench/releases/latest).

| You have | Download |
| --- | --- |
| Windows 10 or 11 | `jobBench-…-Windows.zip`, unzip it and run `jobBench.exe` |
| Intel Mac | `jobBench-…-macOS-Intel.zip`, unzip it and drag `jobBench` to Applications |
| Mac with an M1 chip or newer | The same Intel download. It runs through Rosetta, which macOS offers to install the first time. A native version isn't available yet. |

Everything runs inside the app and your data stays on that computer. You don't need a server or an account.

**Opening the app the first time.** The apps aren't signed (that costs money every year), so Windows and macOS are cautious about them. You only need to do this once.

- **Windows:** if you see "Windows protected your PC", click **More info**, then **Run anyway**.
  jobBench shows its window using Microsoft Edge WebView2, which is already part of Windows 11 and most Windows 10 machines.
- **Mac:** right-click (or Control-click) the app, choose **Open**, then **Open** again. If macOS still refuses, open **System Settings → Privacy & Security**, scroll down and click **Open Anyway**.
  Or run this in Terminal once: `xattr -dr com.apple.quarantine /Applications/jobBench.app`

Each download has a checksum in `SHA256SUMS.txt` if you want to check it arrived intact.

Your data is kept here:

| | Folder |
| --- | --- |
| Windows | `%APPDATA%\JobBench` |
| Mac | `~/Library/Application Support/JobBench` |
| Linux | `~/.local/share/jobbench` |

### Moving between the two

Use **Back up everything** at the bottom of the jobs page to download one file with all your jobs, clients, devices, PDFs and saved guides.
**Restore backup** on another installation puts it all back. The desktop app and the server use the same format, so you can start on one and move to the other.
Restoring replaces what is there, and keeps a copy of the old data called `before-restore.db` in your data folder.

<a id="server"></a>

<h2><img src="assets/h-server.png" alt="Self-hosting" width="100%"></h2>

Run jobBench on a server or a spare Linux machine and open it from your computer, Mac and iPhone.
A free-tier cloud VM or a Raspberry Pi is plenty. You need Python 3.8 or newer and systemd.
[Tailscale](https://tailscale.com) is recommended so it stays private.

> jobBench has no login of its own. **Anyone who can reach it can read and change your data.**
> Keep it on a private network such as Tailscale and don't put it on the open internet.

On the server:

```bash
git clone https://github.com/JesseOSteele/JobBench.git
bash JobBench/install-server.sh
sudo tailscale serve --bg 8765
```

`tailscale serve` prints your private HTTPS address. Open it on any device on your tailnet.

- **Linux desktop app:** `bash JobBench/client/install-desktop.sh https://YOUR-ADDRESS`
- **iPhone or Mac:** open the address in Safari and use Add to Home Screen (iPhone) or Add to Dock (Mac).
- **iPhone widget:** open `/widget` on your address and follow the page.

You can also run the standalone app on Linux with `python3 desktop/jobbench_desktop.py`. It opens in your browser unless
[pywebview](https://pywebview.flowrl.com) is installed, in which case it gets its own window.

<details>
<summary><b>Apple Calendar sync (optional)</b></summary>

Create an iCloud calendar called **Jobs**, make an app-specific password at account.apple.com, then on the server run

```bash
python3 ~/jobbench/setup_icloud.py
```

Sync is one way, from jobBench to Calendar. The password is stored in `~/.config/jobbench/icloud.json`, readable only by you.
Delete that file to disconnect. Job addresses are included in calendar events, so they are stored in your iCloud calendar too.

</details>

<details>
<summary><b>Automatic updates</b></summary>

On a server, `install-server.sh` also sets up a timer that checks this repository every five minutes. If there's a newer
commit it downloads it, checks it compiles, installs it, and rolls back automatically if the app doesn't start.
Your data is never touched. Things to know:

- The server runs whatever is on the `main` branch of the repository it follows. If you fork jobBench, install with
  `JOBBENCH_REPO=you/jobbench bash install-server.sh`, and use two-factor authentication on your GitHub account.
- To turn automatic updates off, install with `JOBBENCH_AUTOUPDATE=no`, or run `sudo systemctl disable --now jobbench-update.timer`.
- Check on it with `systemctl status jobbench-update.timer` and `journalctl -u jobbench-update`.

The desktop apps don't update themselves. Download the new version from the Releases page and run it. Your data is kept.

</details>

<a id="privacy"></a>

<h2><img src="assets/h-privacy.png" alt="Privacy" width="100%"></h2>

jobBench stores names, contact details and addresses, which is personal data. It stays on your own computer or server and never goes to GitHub.
If you keep other people's details for paid work, UK GDPR applies to you. This is not legal advice, but in short:
keep only what you need, delete it when you no longer need it (HMRC expects business records for at least five years),
keep the device private and its disk encrypted, and be able to give someone their data or delete it on request.
The Clients tab has buttons for both. The ICO has a short online check for whether you need to register.

### About iFixit

Manuals and guides come from iFixit's public API and are licensed for non-commercial use. Personal projects are fine.
For paid client work, check with iFixit (api@ifixit.com) before relying on it. jobBench isn't affiliated with iFixit.

## Contributing

Issues and pull requests are welcome. Please keep the app free of dependencies and the front end free of a build step.

```bash
python3 app/server.py                      # run it from source on http://127.0.0.1:8765
python3 tests/test_clients.py              # tests, no extra packages needed
python3 tests/test_backup.py
python3 desktop/jobbench_desktop.py --selftest result.txt
```

To make a release, change `VERSION` in `app/server.py`, then push a tag that matches it, for example `git tag v1.1.0 && git push origin v1.1.0`.
GitHub builds the Windows and Mac apps, checks that each one starts and saves a job, and publishes them.

## Licence

Copyright (C) 2026 Jesse Steele. jobBench is free software: you can redistribute it and/or modify it under the terms of the
GNU General Public License as published by the Free Software Foundation, either version 3 of the License, or
(at your option) any later version. See [LICENSE](LICENSE).

<p align="center">
  <a href="https://jesseosteele.github.io/openBench/"><img src="assets/openbench.png" alt="jobBench is part of openBench. See all the apps." width="100%"></a>
  <a href="https://github.com/JesseOSteele/discPrint"><img src="assets/also-discprint.png" alt="Also in openBench: discPrint, CD labels and case inserts" width="100%"></a>
  <a href="https://github.com/JesseOSteele/wayPrint"><img src="assets/also-wayprint.png" alt="Also in openBench: wayPrint, wayfinding signs and labels" width="100%"></a>
</p>
