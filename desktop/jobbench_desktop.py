#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""jobBench desktop app. Runs the server inside the app and shows it in its own window.

Everything stays on this computer. Data lives in:
  Windows  %APPDATA%\\JobBench
  macOS    ~/Library/Application Support/JobBench
  Linux    ~/.local/share/jobbench   (the same place the server version uses)
"""
import os, sys, threading, time, urllib.request, webbrowser
from http.server import ThreadingHTTPServer
from pathlib import Path


def quiet_streams():
    """A Windows app without a console has no stdout or stderr, and printing to them would crash."""
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w"))


def data_dir():
    if os.environ.get("JOBBENCH_DATA"):
        return Path(os.environ["JOBBENCH_DATA"])
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / "JobBench"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "JobBench"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "jobbench"


def start_server():
    os.environ["JOBBENCH_DATA"] = str(data_dir())
    if not getattr(sys, "frozen", False):
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
    import server  # noqa: E402  (must come after the data folder is set)
    server.init()
    threading.Thread(target=server.sync_loop, daemon=True).start()
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, "http://127.0.0.1:%d" % httpd.server_address[1], server.VERSION


def get(url):
    with urllib.request.urlopen(url, timeout=10) as r:
        return r.status, r.read()


def selftest(report):
    """Starts the server, makes a job, reads it back. Used by the build to prove the packaged app works."""
    import json, tempfile
    os.environ["JOBBENCH_DATA"] = tempfile.mkdtemp(prefix="jobbench-selftest-")
    problems = []
    try:
        httpd, base, version = start_server()
        for path, kind in (("/", b"jobBench"), ("/icon-512.png", b"\x89PNG"), ("/manifest.webmanifest", b"jobBench"),
                           ("/api/version", version.encode()), ("/api/jobs", b"[]")):
            status, body = get(base + path)
            if status != 200 or kind not in body:
                problems.append("%s returned %s" % (path, status))
        req = urllib.request.Request(base + "/api/jobs", json.dumps({"title": "Selftest", "client": "Test Client"}).encode(),
                                     {"X-Jobbench": "1"})
        urllib.request.urlopen(req, timeout=10).read()
        jobs = json.loads(get(base + "/api/jobs")[1])
        if [j["client"] for j in jobs] != ["Test Client"]:
            problems.append("job was not saved")
        status, zipped = get(base + "/api/backup")
        if status != 200 or not zipped.startswith(b"PK"):
            problems.append("backup failed")
        httpd.shutdown()
    except Exception as ex:  # report, don't crash silently
        problems.append("%s: %s" % (type(ex).__name__, ex))
    text = "FAIL " + "; ".join(problems) if problems else "OK"
    if report:
        Path(report).write_text(text)
    print(text)
    return 0 if not problems else 1


def main():
    quiet_streams()
    if "--selftest" in sys.argv:
        i = sys.argv.index("--selftest")
        sys.exit(selftest(sys.argv[i + 1] if len(sys.argv) > i + 1 else None))
    httpd, url, version = start_server()
    try:
        import webview
    except Exception:
        webview = None
    if webview is None:
        print("jobBench %s is running at %s (Ctrl+C to quit)" % (version, url))
        webbrowser.open(url)
        try:
            while True:
                time.sleep(3600)
        except KeyboardInterrupt:
            return

    class Api:
        def open_external(self, link):
            if str(link).startswith(("http://", "https://")):
                webbrowser.open(link)

    try:
        webview.settings["ALLOW_DOWNLOADS"] = True
    except Exception:
        pass
    webview.create_window("jobBench", url, width=1180, height=820, min_size=(420, 600), js_api=Api())
    webview.start()
    httpd.shutdown()


if __name__ == "__main__":
    main()
