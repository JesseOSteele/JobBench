#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""jobBench: a small job tracker. Standard library only, Python 3.8+."""
import base64, csv, datetime as dt, hashlib, html, io, json, os, re, sqlite3, tempfile, threading, time, urllib.parse, urllib.request, zipfile
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import icloud

ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "static"
DATA = Path(os.environ.get("JOBBENCH_DATA", str(Path.home() / ".local/share/jobbench")))
GUIDES = DATA / "guides"
FILES = DATA / "files"
VERSION = "1.0.1"
MAX_UPLOAD = 25_000_000
MAX_RESTORE = 300_000_000
RESTORE_LOCK = threading.Lock()
IFIXIT = os.environ.get("IFIXIT_API", "https://www.ifixit.com/api/2.0")
UA = "jobBench/1.0 (personal job tracker)"

TEXT = ["title", "kind", "client", "contact", "device", "ifixit_title", "status", "due", "notes", "address", "pay_mode"]
INTS = ["pay_pence", "parts_pence", "seconds", "paid", "rate_pence"]
PART_STATUSES = ["To buy", "Ordered", "Delivered"]
STATUSES = ["To do", "In progress", "Waiting for parts", "Done"]

def db():
    DATA.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(str(DATA / "jobs.db"), timeout=10)
    c.row_factory = sqlite3.Row
    return c

def init():
    with closing(db()) as c, c:
        c.execute("CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY AUTOINCREMENT,"
                  + ",".join("%s TEXT NOT NULL DEFAULT ''" % f for f in TEXT) + ","
                  + ",".join("%s INTEGER NOT NULL DEFAULT 0" % f for f in INTS)
                  + ",timer_start INTEGER, reminded INTEGER NOT NULL DEFAULT 0, updated INTEGER)")
        have = [r[1] for r in c.execute("PRAGMA table_info(jobs)")]
        for f in TEXT:
            if f not in have:
                c.execute("ALTER TABLE jobs ADD COLUMN %s TEXT NOT NULL DEFAULT '%s'" % (f, {"kind": "client", "status": "To do"}.get(f, "")))
        for f in INTS:
            if f not in have:
                c.execute("ALTER TABLE jobs ADD COLUMN %s INTEGER NOT NULL DEFAULT 0" % f)
        for f, ddl in (("timer_start", "INTEGER"), ("reminded", "INTEGER NOT NULL DEFAULT 0"), ("updated", "INTEGER")):
            if f not in have:
                c.execute("ALTER TABLE jobs ADD COLUMN %s %s" % (f, ddl))
        if "parts" not in have:
            c.execute("ALTER TABLE jobs ADD COLUMN parts TEXT NOT NULL DEFAULT '[]'")
        c.execute("CREATE TABLE IF NOT EXISTS devices(id INTEGER PRIMARY KEY AUTOINCREMENT,"
                  + ",".join("%s TEXT NOT NULL DEFAULT ''" % f for f in DEVICE_FIELDS) + ")")
        c.execute("CREATE TABLE IF NOT EXISTS files(id INTEGER PRIMARY KEY AUTOINCREMENT, owner TEXT NOT NULL, "
                  "owner_id INTEGER NOT NULL, name TEXT NOT NULL, size INTEGER NOT NULL, added INTEGER NOT NULL)")
        c.execute("CREATE TABLE IF NOT EXISTS synced(uid TEXT PRIMARY KEY, hash TEXT)")
        c.execute("CREATE TABLE IF NOT EXISTS clients(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, "
                  "contact TEXT NOT NULL DEFAULT '', address TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '', "
                  "created INTEGER NOT NULL DEFAULT 0)")
        if "client_id" not in have:
            c.execute("ALTER TABLE jobs ADD COLUMN client_id INTEGER NOT NULL DEFAULT 0")
        # Jobs saved before client records existed get linked to one, made from the name they already carry.
        for r in c.execute("SELECT id,client,contact,address FROM jobs WHERE client_id=0 AND client!='' ORDER BY id").fetchall():
            data = {"client": r["client"], "contact": r["contact"], "address": r["address"]}
            link_client(c, data)
            c.execute("UPDATE jobs SET client_id=? WHERE id=?", (data["client_id"], r["id"]))

def jobs():
    now = int(time.time())
    with closing(db()) as c:
        rows = [dict(r, parts=json.loads(r["parts"])) for r in c.execute("SELECT * FROM jobs ORDER BY id DESC")]
        people = {r["id"]: r for r in c.execute("SELECT * FROM clients")}
    for j in rows:
        k = people.get(j["client_id"])
        if k:
            j["client"], j["contact"], j["address"] = k["name"], k["contact"], k["address"]
        # Hourly jobs: expected pay is rate x time logged so far, including a running timer.
        if j["kind"] == "client" and j["pay_mode"] == "hourly":
            worked = j["seconds"] + (now - j["timer_start"] if j["timer_start"] else 0)
            j["pay_pence"] = round(j["rate_pence"] * worked / 3600)
    return rows

DEVICE_FIELDS = ["name", "status", "ifixit_title", "workbench", "notes"]
DEVICE_STATUSES = ["Working on", "Just own"]

def my_devices():
    with closing(db()) as c:
        return [dict(r) for r in c.execute("SELECT * FROM devices ORDER BY status DESC, name COLLATE NOCASE")]

def clean_device(body):
    out = {f: str(body.get(f) or "").strip()[:5000] for f in DEVICE_FIELDS}
    if not out["name"]:
        raise ValueError("Give the device a name")
    if out["status"] not in DEVICE_STATUSES:
        raise ValueError("Unknown device status")
    if out["workbench"]:
        u = urllib.parse.urlparse(out["workbench"])
        if u.scheme != "https" or u.hostname not in ("ifixit.com", "www.ifixit.com"):
            raise ValueError("The Workbench link should start with https://www.ifixit.com/")
    return out

def list_files():
    with closing(db()) as c:
        return [dict(r) for r in c.execute("SELECT * FROM files ORDER BY added DESC")]

def remove_files(c, owner=None, oid=None, fid=None):
    if fid is not None:
        ids = [r[0] for r in c.execute("SELECT id FROM files WHERE id=?", (fid,))]
    else:
        ids = [r[0] for r in c.execute("SELECT id FROM files WHERE owner=? AND owner_id=?", (owner, oid))]
    for i in ids:
        c.execute("DELETE FROM files WHERE id=?", (i,))
        try:
            (FILES / ("%d.pdf" % i)).unlink()
        except FileNotFoundError:
            pass

def widget_summary():
    js = jobs()
    now = int(time.time())
    open_ = [j for j in js if j["status"] != "Done"]
    running = next((j for j in js if j["timer_start"]), None)
    nxt = sorted((j for j in open_ if j["due"]), key=lambda j: j["due"])[:7]
    return {"open": len(open_),
            "owed_pence": sum(j["pay_pence"] for j in js if j["kind"] == "client" and not j["paid"] and j["status"] == "Done"),
            "to_buy": sum(1 for j in open_ for p in j["parts"] if p["status"] == "To buy"),
            "ordered": sum(1 for j in open_ for p in j["parts"] if p["status"] == "Ordered"),
            "dues": [j["due"] for j in open_ if j["due"]],
            "running": {"title": running["title"], "since": now - running["seconds"] - (now - running["timer_start"])} if running else None,
            "next": [{k: j[k] for k in ("title", "due", "device", "client", "kind")} for j in nxt]}

def clean_parts(parts):
    if not isinstance(parts, list) or len(parts) > 100:
        raise ValueError("Too many parts")
    out = []
    for p in parts:
        text = {k: str(p.get(k) or "").strip()[:500] for k in ("name", "link", "courier", "tracking", "expected", "status")}
        if not text["name"]:
            raise ValueError("Give each part a name")
        if text["status"] not in PART_STATUSES:
            raise ValueError("Unknown part status")
        if text["link"] and not text["link"].lower().startswith(("https://", "http://")):
            raise ValueError("Part links must start with https://")
        if text["expected"]:
            dt.date.fromisoformat(text["expected"])
        out.append(dict(text, qty=max(1, min(int(p.get("qty") or 1), 999)),
                        cost_pence=max(0, min(int(p.get("cost_pence") or 0), 10**8))))
    return out

def link_client(c, data):
    """Points a job at its client record, creating the record from the name if it is new."""
    if "client" not in data:
        return
    name = data["client"]
    if not name:
        data["client_id"] = 0
        return
    contact, address = data.get("contact", ""), data.get("address", "")
    row = c.execute("SELECT * FROM clients WHERE lower(name)=lower(?)", (name,)).fetchone()
    if row:
        c.execute("UPDATE clients SET contact=?, address=? WHERE id=?",
                  (contact or row["contact"], address or row["address"], row["id"]))
        data["client_id"] = row["id"]
    else:
        data["client_id"] = c.execute("INSERT INTO clients(name,contact,address,created) VALUES(?,?,?,?)",
                                      (name, contact, address, int(time.time()))).lastrowid

def clients_list():
    js = jobs()
    with closing(db()) as c:
        rows = [dict(r) for r in c.execute("SELECT * FROM clients ORDER BY name COLLATE NOCASE")]
    for k in rows:
        mine = [j for j in js if j["client_id"] == k["id"]]
        k["jobs"] = len(mine)
        k["owed_pence"] = sum(j["pay_pence"] for j in mine if j["kind"] == "client" and not j["paid"] and j["status"] == "Done")
    return rows

def client_export(cid):
    with closing(db()) as c:
        k = c.execute("SELECT * FROM clients WHERE id=?", (cid,)).fetchone()
        if not k:
            return None
        names = [dict(r) for r in c.execute(
            "SELECT f.name,f.size FROM files f JOIN jobs j ON f.owner='job' AND f.owner_id=j.id WHERE j.client_id=?", (cid,))]
    return {"exported": dt.datetime.now().isoformat(timespec="seconds"), "client": dict(k),
            "jobs": [j for j in jobs() if j["client_id"] == cid], "attached_pdfs": names}

def erase_client(cid, mode):
    with closing(db()) as c, c:
        k = c.execute("SELECT * FROM clients WHERE id=?", (cid,)).fetchone()
        if not k:
            raise ValueError("Client not found")
        ids = [r[0] for r in c.execute("SELECT id FROM jobs WHERE client_id=?", (cid,))]
        if mode == "all":
            for i in ids:
                remove_files(c, "job", i)
                c.execute("DELETE FROM jobs WHERE id=?", (i,))
            c.execute("DELETE FROM clients WHERE id=?", (cid,))
        elif mode == "details":
            label = "Former client %d" % cid
            c.execute("UPDATE clients SET name=?, contact='', address='', notes='' WHERE id=?", (label, cid))
            c.execute("UPDATE jobs SET client=?, contact='', address='' WHERE client_id=?", (label, cid))
        else:
            raise ValueError("Unknown erase option")
    return len(ids)

def clean(body):
    out = {}
    for f in TEXT:
        if f in body:
            out[f] = str(body[f] or "").strip()[:5000]
    for f in INTS:
        if f in body:
            out[f] = max(0, min(int(body[f] or 0), 10**10))
    if "status" in out and out["status"] not in STATUSES:
        raise ValueError("Unknown status")
    if "pay_mode" in out and out["pay_mode"] not in ("", "fixed", "hourly"):
        raise ValueError("Unknown pay type")
    if "kind" in out and out["kind"] not in ("client", "favour", "personal"):
        raise ValueError("Unknown job type")
    if out.get("due"):
        dt.date.fromisoformat(out["due"])
    if "title" in out and not out["title"]:
        raise ValueError("Give the job a name")
    if "parts" in body:
        parts = clean_parts(body["parts"])
        out["parts"] = json.dumps(parts)
        if parts:
            out["parts_pence"] = sum(p["qty"] * p["cost_pence"] for p in parts)
    return out

# ---------- backup and restore ----------
BACKUP_NAME = re.compile(r"jobs\.db|files/\d+\.pdf|guides/\d+\.html")

def make_backup():
    """One zip with the database and every uploaded PDF and saved guide."""
    buf = io.BytesIO()
    with closing(db()) as src, zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        fd, tmp = tempfile.mkstemp(dir=str(DATA), suffix=".db")
        os.close(fd)
        try:
            with closing(sqlite3.connect(tmp)) as dst:
                src.backup(dst)
            z.write(tmp, "jobs.db")
        finally:
            os.unlink(tmp)
        for folder in (FILES, GUIDES):
            if folder.is_dir():
                for f in sorted(folder.iterdir()):
                    if f.is_file() and BACKUP_NAME.fullmatch(folder.name + "/" + f.name):
                        z.write(str(f), folder.name + "/" + f.name)
    return buf.getvalue()

def restore_backup(data):
    """Replaces everything with the contents of a backup. Checks it all before touching anything."""
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise ValueError("That isn't a jobBench backup file")
    infos = [i for i in z.infolist() if not i.is_dir()]
    if not any(i.filename == "jobs.db" for i in infos):
        raise ValueError("That isn't a jobBench backup file")
    if any(not BACKUP_NAME.fullmatch(i.filename) for i in infos):
        raise ValueError("That backup contains files jobBench doesn't recognise")
    if sum(i.file_size for i in infos) > 2 * MAX_RESTORE:
        raise ValueError("That backup is too large")
    with RESTORE_LOCK:
        DATA.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=str(DATA), suffix=".db")
        os.close(fd)
        try:
            with open(tmp, "wb") as f:
                f.write(z.read("jobs.db"))
            try:
                with closing(sqlite3.connect(tmp)) as chk:
                    ok = chk.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
                    ok = ok and bool(chk.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='jobs'").fetchone())
            except sqlite3.DatabaseError:
                ok = False
            if not ok:
                raise ValueError("The database inside that backup is damaged")
            # Keep what you have now, in case this was the wrong backup.
            with closing(db()) as cur:
                synced = cur.execute("SELECT uid,hash FROM synced").fetchall() if cur.execute(
                    "SELECT 1 FROM sqlite_master WHERE name='synced'").fetchone() else []
                with closing(sqlite3.connect(str(DATA / "before-restore.db"))) as keep:
                    cur.backup(keep)
            with closing(sqlite3.connect(tmp)) as src, closing(db()) as live:
                src.backup(live)
            FILES.mkdir(parents=True, exist_ok=True)
            GUIDES.mkdir(parents=True, exist_ok=True)
            wanted = set()
            for i in infos:
                if i.filename == "jobs.db":
                    continue
                folder, name = i.filename.split("/")
                (FILES if folder == "files" else GUIDES).joinpath(name).write_bytes(z.read(i))
                wanted.add(i.filename)
            for folder in (FILES, GUIDES):
                for f in folder.iterdir():
                    if f.is_file() and (folder.name + "/" + f.name) not in wanted:
                        f.unlink()
        finally:
            os.unlink(tmp)
    init()
    with closing(db()) as c, c:
        # The calendar remembers what it has sent. Keeping that lets the next sync tidy up after the restore.
        c.execute("DELETE FROM synced")
        c.executemany("INSERT OR REPLACE INTO synced(uid,hash) VALUES(?,?)", [tuple(r) for r in synced])
    CHANGED.set()
    return {"jobs": len(jobs()), "files": len(list_files())}

# ---------- iFixit ----------
def fetch(url, limit=15_000_000):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=15) as r:
        return r.read(limit), r.headers.get_content_type()

def ifixit(path):
    return json.loads(fetch(IFIXIT + path)[0])

def quote(s):
    return urllib.parse.quote(s, safe="")

def search_devices(q):
    res = ifixit("/suggest/%s?doctypes=device" % quote(q)).get("results", [])
    return [r["title"] for r in res if r.get("title")]

def manuals(title):
    w = ifixit("/wikis/CATEGORY/%s" % quote(title.replace(" ", "_")))
    guides = [{"id": g["guideid"], "title": g.get("title") or g.get("subject") or "Guide",
               "difficulty": g.get("difficulty") or "", "url": g.get("url", ""),
               "saved": (GUIDES / ("%d.html" % g["guideid"])).exists()}
              for g in (w.get("guides") or []) if g.get("guideid")]
    absolute = lambda u: "https://www.ifixit.com" + u if u.startswith("/") else u
    docs = []
    for d in w.get("documents") or []:
        view = absolute(d.get("url") or d.get("download_url") or "")
        get = absolute(d.get("download_url") or view)
        if view.startswith("https://") and get.startswith("https://"):
            docs.append({"title": d.get("title") or d.get("filename") or "Document",
                         "url": view, "download": get, "pages": d.get("pages")})
    return {"device": title, "guides": guides, "documents": docs,
            "page": "https://www.ifixit.com/Device/" + quote(title.replace(" ", "_"))}

def data_uri(url):
    host = urllib.parse.urlparse(url).hostname or ""
    if not (host == "ifixit.com" or host.endswith(".ifixit.com")):
        return ""
    raw, mime = fetch(url)
    return "data:%s;base64,%s" % (mime, base64.b64encode(raw).decode())

def save_guide(gid):
    """Save one guide, photos included, as a single offline HTML file."""
    g = ifixit("/guides/%d" % gid)
    e = html.escape
    out = ["<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>",
           "<meta http-equiv=Content-Security-Policy content=\"default-src 'none'; img-src data:; style-src 'unsafe-inline'\">",
           "<title>%s</title>" % e(g.get("title", "Guide")),
           "<style>body{font:16px/1.5 system-ui;max-width:760px;margin:auto;padding:20px}img{max-width:100%;border-radius:8px;margin:4px 0}h2{margin-top:32px}</style>",
           "<h1>%s</h1>" % e(g.get("title", "Guide")), g.get("introduction_rendered") or ""]
    for label, key in (("Tools", "tools"), ("Parts", "parts")):
        names = [x.get("text", "") for x in g.get(key) or [] if isinstance(x, dict)]
        if names:
            out.append("<h3>%s</h3><ul>%s</ul>" % (label, "".join("<li>%s</li>" % e(n) for n in names)))
    for n, s in enumerate(g.get("steps") or [], 1):
        out.append("<h2>Step %d %s</h2>" % (n, e(s.get("title") or "")))
        media = s.get("media") or {}
        if media.get("type") == "image":
            for img in media.get("data") or []:
                url = img.get("medium") or img.get("standard") or img.get("large")
                if url:
                    try:
                        out.append("<img src='%s'>" % data_uri(url))
                    except Exception:
                        out.append("<p><em>Photo could not be saved.</em></p>")
        out.append("<ul>%s</ul>" % "".join("<li>%s</li>" % (l.get("text_rendered") or "") for l in s.get("lines") or []))
    src = e(g.get("url") or "https://www.ifixit.com", quote=True)
    out.append("<hr><p>From <a href='%s'>iFixit</a>, CC BY-NC-SA. For personal, non-commercial use.</p>" % src)
    GUIDES.mkdir(parents=True, exist_ok=True)
    (GUIDES / ("%d.html" % gid)).write_text("\n".join(out), encoding="utf-8")

# ---------- exports ----------
def ics_text(s):
    return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r", "").replace("\n", "\\n")

def fold(line):
    parts, cur = [], ""
    for ch in line:
        if len((cur + ch).encode()) > 73:
            parts.append(cur)
            cur = ""
        cur += ch
    return "\r\n ".join(parts + [cur])

def events():
    """uid -> event lines, for job deadlines and parts on the way."""
    found = {}
    def add(uid, date, summary, detail, place=""):
        day = dt.date.fromisoformat(date)
        found[uid] = ["BEGIN:VEVENT", "UID:" + uid,
                      "DTSTART;VALUE=DATE:" + day.strftime("%Y%m%d"),
                      "DTEND;VALUE=DATE:" + (day + dt.timedelta(days=1)).strftime("%Y%m%d"),
                      "SUMMARY:" + ics_text(summary), "DESCRIPTION:" + ics_text(detail)] + (["LOCATION:" + ics_text(place)] if place else []) + ["END:VEVENT"]
    for j in jobs():
        if j["status"] == "Done":
            continue
        if j["due"]:
            add("jobbench-%d" % j["id"], j["due"], "Job due: " + j["title"],
                " / ".join(x for x in (j["client"], j["device"], j["status"]) if x), j["address"])
        for p in j["parts"]:
            if p["expected"] and p["status"] != "Delivered":
                key = hashlib.sha1((p["name"] + p["tracking"] + p["expected"]).encode()).hexdigest()[:10]
                add("jobbench-%d-%s" % (j["id"], key), p["expected"], "Parcel due: " + p["name"],
                    " / ".join(x for x in (j["title"], p["courier"], p["tracking"]) if x))
    return found

def wrap(event_lines):
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//jobBench//EN"]
    for lines in event_lines:
        out += lines[:2] + ["DTSTAMP:" + stamp] + lines[2:]
    out.append("END:VCALENDAR")
    return "\r\n".join(fold(l) for l in out) + "\r\n"

def calendar():
    return wrap(events().values())

# ---------- iCloud ----------
CHANGED = threading.Event()
SYNC = {"error": "", "last": 0}

def sync_once():
    cfg = icloud.config()
    if not cfg:
        return
    want = events()
    with closing(db()) as c:
        have = dict(c.execute("SELECT uid, hash FROM synced").fetchall())
    for uid, lines in want.items():
        digest = hashlib.sha1((cfg["calendar"] + "\n".join(lines)).encode()).hexdigest()
        if have.get(uid) != digest:
            icloud.put(cfg, uid, wrap([lines]))
            with closing(db()) as c, c:
                c.execute("INSERT OR REPLACE INTO synced VALUES(?,?)", (uid, digest))
    for uid in set(have) - set(want):
        icloud.delete(cfg, uid)
        with closing(db()) as c, c:
            c.execute("DELETE FROM synced WHERE uid=?", (uid,))
    SYNC.update(error="", last=int(time.time()))

def sync_loop():
    while True:
        CHANGED.clear()
        try:
            sync_once()
        except Exception as ex:
            SYNC["error"] = str(ex)
        CHANGED.wait(int(os.environ.get("JOBBENCH_SYNC_SECONDS", "300")))

def csv_export():
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Job", "Type", "Client", "Contact", "Device", "Status", "Due", "Expected GBP",
                "Parts GBP", "Paid", "Hours", "Notes", "Address", "Pay type", "Rate GBP per hour"])
    safe = lambda s: "'" + s if s[:1] in "=+-@" else s
    for j in jobs():
        w.writerow([safe(j["title"]), j["kind"], safe(j["client"]), safe(j["contact"]), safe(j["device"]),
                    j["status"], j["due"], "%.2f" % (j["pay_pence"] / 100), "%.2f" % (j["parts_pence"] / 100),
                    "yes" if j["paid"] else "no", "%.2f" % (j["seconds"] / 3600), safe(j["notes"]), safe(j["address"]), j["pay_mode"] or "fixed", "%.2f" % (j["rate_pence"] / 100)])
    return buf.getvalue()

# ---------- web ----------
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png",
         ".webmanifest": "application/manifest+json"}

class Handler(BaseHTTPRequestHandler):
    def send(self, code, body, ctype="application/json", extra=None):
        if not isinstance(body, bytes):
            body = (body if isinstance(body, str) else json.dumps(body)).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = dict(urllib.parse.parse_qsl(u.query))
        p = u.path
        try:
            if p == "/api/jobs":
                return self.send(200, jobs())
            if p == "/api/widget":
                return self.send(200, widget_summary())
            if p == "/api/mydevices":
                return self.send(200, my_devices())
            if p == "/api/version":
                return self.send(200, {"version": VERSION})
            if p == "/api/backup":
                return self.send(200, make_backup(), "application/zip",
                                 {"Content-Disposition": "attachment; filename=jobbench-backup-%s.zip" % dt.date.today().isoformat()})
            if p == "/api/clients":
                return self.send(200, clients_list())
            m = re.fullmatch(r"/api/clients/(\d+)/export", p)
            if m:
                data = client_export(int(m[1]))
                if data is None:
                    return self.send(404, {"error": "Client not found"})
                return self.send(200, json.dumps(data, indent=2), "application/json",
                                 {"Content-Disposition": "attachment; filename=client-%s.json" % m[1]})
            if p == "/api/calendar":
                return self.send(200, dict(SYNC, configured=icloud.CONFIG.exists()))
            if p == "/api/devices":
                return self.send(200, search_devices(q["q"]))
            if p == "/api/manuals":
                return self.send(200, manuals(q["device"]))
            if p == "/calendar.ics":
                return self.send(200, calendar(), "text/calendar; charset=utf-8")
            if p == "/export.csv":
                return self.send(200, "\ufeff" + csv_export(), "text/csv; charset=utf-8",
                                 {"Content-Disposition": "attachment; filename=jobs.csv"})
            if p == "/api/files":
                return self.send(200, list_files())
            m = re.fullmatch(r"/files/(\d+)", p)
            if m:
                with closing(db()) as c:
                    row = c.execute("SELECT name FROM files WHERE id=?", (int(m[1]),)).fetchone()
                path = FILES / ("%d.pdf" % int(m[1]))
                if row and path.exists():
                    how = "attachment" if "download" in q else "inline"
                    return self.send(200, path.read_bytes(), "application/pdf",
                                     {"Content-Disposition": "%s; filename*=UTF-8''%s" % (how, urllib.parse.quote(row["name"]))})
                return self.send(404, {"error": "Not found"})
            m = re.fullmatch(r"/guides/(\d+)\.html", p)
            if m and (GUIDES / (m[1] + ".html")).exists():
                extra = {"Content-Security-Policy": "default-src 'none'; img-src data:; style-src 'unsafe-inline'; sandbox allow-popups"}
                if "download" in q:
                    extra["Content-Disposition"] = "attachment; filename=ifixit-guide-%s.html" % m[1]
                page = (GUIDES / (m[1] + ".html")).read_bytes()
                if "download" not in q:
                    page = page.replace(b"<h1>", "<p><a href='/'>\u2190 Back to jobBench</a></p><h1>".encode(), 1)
                return self.send(200, page, TYPES[".html"], extra)
            name = {"/": "index.html", "/widget": "widget.html"}.get(p, p.lstrip("/"))
            f = STATIC / name
            if "/" not in name and f.is_file():
                return self.send(200, f.read_bytes(), TYPES.get(f.suffix, "application/octet-stream"))
            self.send(404, {"error": "Not found"})
        except Exception as ex:
            self.send(502 if p.startswith("/api/") else 500, {"error": str(ex)})

    def upload(self, u, n):
        q = dict(urllib.parse.parse_qsl(u.query))
        owner, oid = q.get("owner"), int(q.get("id", "0"))
        if owner not in ("job", "device") or not 0 < n <= MAX_UPLOAD:
            raise ValueError("Choose a PDF under 25 MB")
        data = self.rfile.read(n)
        if not data.startswith(b"%PDF-"):
            raise ValueError("That doesn't look like a PDF")
        name = os.path.basename(q.get("name") or "document.pdf").strip()[:150] or "document.pdf"
        if not name.lower().endswith(".pdf"):
            name += ".pdf"
        with closing(db()) as c, c:
            if not c.execute("SELECT 1 FROM %s WHERE id=?" % ("jobs" if owner == "job" else "devices"), (oid,)).fetchone():
                raise ValueError("Save it first, then add files")
            cur = c.execute("INSERT INTO files(owner,owner_id,name,size,added) VALUES(?,?,?,?,?)",
                            (owner, oid, name, len(data), int(time.time())))
        FILES.mkdir(parents=True, exist_ok=True)
        (FILES / ("%d.pdf" % cur.lastrowid)).write_bytes(data)
        return self.send(201, {"id": cur.lastrowid})

    def do_POST(self):
        # The custom header stops other websites from posting to this app.
        if self.headers.get("X-Jobbench") != "1":
            return self.send(403, {"error": "Forbidden"})
        try:
            n = int(self.headers.get("Content-Length") or 0)
            u = urllib.parse.urlparse(self.path)
            if u.path == "/api/files":
                return self.upload(u, n)
            if u.path == "/api/restore":
                if not 0 < n <= MAX_RESTORE:
                    raise ValueError("Choose a jobBench backup under 300 MB")
                return self.send(200, restore_backup(self.rfile.read(n)))
            if n > 100_000:
                raise ValueError("Too large")
            body = json.loads(self.rfile.read(n) or b"{}")
            p = u.path
            if p == "/api/jobs":
                data = clean(dict({"title": "", "kind": "client", "status": "To do"}, **body))
                data["updated"] = int(time.time())
                with closing(db()) as c, c:
                    link_client(c, data)
                    cur = c.execute("INSERT INTO jobs(%s) VALUES(%s)" % (",".join(data), ",".join("?" * len(data))),
                                    list(data.values()))
                CHANGED.set()
                return self.send(201, {"id": cur.lastrowid})
            d = re.fullmatch(r"/api/mydevices(?:/(\d+)(/delete)?)?", p)
            if d:
                with closing(db()) as c, c:
                    if d[2]:
                        remove_files(c, "device", int(d[1]))
                        c.execute("DELETE FROM devices WHERE id=?", (int(d[1]),))
                    elif d[1]:
                        data = clean_device(body)
                        c.execute("UPDATE devices SET %s WHERE id=?" % ",".join(k + "=?" for k in data),
                                  list(data.values()) + [int(d[1])])
                    else:
                        data = clean_device(body)
                        c.execute("INSERT INTO devices(%s) VALUES(%s)" % (",".join(data), ",".join("?" * len(data))),
                                  list(data.values()))
                return self.send(200, {"ok": True})
            k = re.fullmatch(r"/api/clients/(\d+)(/erase)?", p)
            if k:
                cid = int(k[1])
                if k[2]:
                    n = erase_client(cid, body.get("mode"))
                else:
                    name = str(body.get("name") or "").strip()[:200]
                    if not name:
                        raise ValueError("Give the client a name")
                    with closing(db()) as c, c:
                        if c.execute("SELECT 1 FROM clients WHERE lower(name)=lower(?) AND id!=?", (name, cid)).fetchone():
                            raise ValueError("You already have a client with that name")
                        if not c.execute("SELECT 1 FROM clients WHERE id=?", (cid,)).fetchone():
                            raise ValueError("Client not found")
                        c.execute("UPDATE clients SET name=?, contact=?, address=?, notes=? WHERE id=?",
                                  (name, str(body.get("contact") or "").strip()[:5000], str(body.get("address") or "").strip()[:5000],
                                   str(body.get("notes") or "").strip()[:5000], cid))
                        c.execute("UPDATE jobs SET client=?, contact=?, address=? WHERE client_id=?",
                                  (name, str(body.get("contact") or "").strip()[:5000], str(body.get("address") or "").strip()[:5000], cid))
                    n = 0
                CHANGED.set()
                return self.send(200, {"ok": True, "jobs": n})
            f = re.fullmatch(r"/api/files/(\d+)/delete", p)
            if f:
                with closing(db()) as c, c:
                    remove_files(c, fid=int(f[1]))
                return self.send(200, {"ok": True})
            if p == "/api/reminders":
                # Each job is handed out once, so the Shortcut never makes duplicates.
                with closing(db()) as c, c:
                    rows = c.execute("SELECT id,title,due FROM jobs WHERE reminded=0 AND due!='' AND status!='Done'").fetchall()
                    c.executemany("UPDATE jobs SET reminded=1 WHERE id=?", [(r["id"],) for r in rows])
                return self.send(200, {"jobs": [{"title": "Job: " + r["title"], "due": r["due"] + " 09:00"} for r in rows]})
            m = re.fullmatch(r"/api/guides/(\d+)", p)
            if m:
                save_guide(int(m[1]))
                return self.send(200, {"ok": True})
            m = re.fullmatch(r"/api/jobs/(\d+)(/timer|/delete)?", p)
            if not m:
                return self.send(404, {"error": "Not found"})
            jid = int(m[1])
            with closing(db()) as c, c:
                row = c.execute("SELECT * FROM jobs WHERE id=?", (jid,)).fetchone()
                if not row:
                    return self.send(404, {"error": "Job not found"})
                if m[2] == "/delete":
                    remove_files(c, "job", jid)
                    c.execute("DELETE FROM jobs WHERE id=?", (jid,))
                    c.commit()
                    CHANGED.set()
                    return self.send(200, {"ok": True})
                now = int(time.time())
                if m[2] == "/timer":
                    if row["timer_start"]:
                        data = {"seconds": row["seconds"] + now - row["timer_start"], "timer_start": None}
                    else:
                        data = {"timer_start": now}
                else:
                    data = clean(body)
                    if "due" in data and data["due"] != row["due"]:
                        data["reminded"] = 0
                    link_client(c, data)
                data["updated"] = now
                c.execute("UPDATE jobs SET %s WHERE id=?" % ",".join(k + "=?" for k in data),
                          list(data.values()) + [jid])
            CHANGED.set()
            self.send(200, {"ok": True})
        except (ValueError, TypeError) as ex:
            self.send(400, {"error": str(ex)})
        except Exception as ex:
            self.send(502, {"error": str(ex)})

if __name__ == "__main__":
    init()
    threading.Thread(target=sync_loop, daemon=True).start()
    host, port = os.environ.get("JOBBENCH_HOST", "127.0.0.1"), int(os.environ.get("JOBBENCH_PORT", "8765"))
    print("jobBench on http://%s:%d" % (host, port), flush=True)
    ThreadingHTTPServer((host, port), Handler).serve_forever()
