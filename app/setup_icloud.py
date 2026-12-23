#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Run once on the server: python3 ~/jobbench/setup_icloud.py"""
import getpass, json, os
import icloud

print("First create a calendar called Jobs in the iCloud section of your Calendar app.")
print("Then make an app-specific password at account.apple.com > Sign-In and Security.\n")
cfg = {"apple_id": input("Apple Account email: ").strip(),
       "password": getpass.getpass("App-specific password (hidden): ").strip()}
try:
    cfg["calendar"] = icloud.find_calendar(cfg, "Jobs")
except Exception as ex:
    raise SystemExit("Not set up: %s" % ex)
icloud.CONFIG.parent.mkdir(parents=True, exist_ok=True)
with os.fdopen(os.open(str(icloud.CONFIG), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
    json.dump(cfg, f)
print("Connected. Your deadlines will appear in the Jobs calendar within 5 minutes.")
