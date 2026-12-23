"""One-way sync of job and delivery dates into an iCloud calendar (CalDAV)."""
# SPDX-License-Identifier: GPL-3.0-or-later
import base64, json, os, urllib.error, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

CONFIG = Path(os.environ.get("JOBBENCH_ICLOUD_CONFIG", str(Path.home() / ".config/jobbench/icloud.json")))
BASE = os.environ.get("ICLOUD_API", "https://caldav.icloud.com/")
NS = {"d": "DAV:", "c": "urn:ietf:params:xml:ns:caldav"}

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a):
        return None

OPENER = urllib.request.build_opener(NoRedirect)

def allowed(url):
    u = urllib.parse.urlparse(url)
    test = "ICLOUD_API" in os.environ and url.startswith(BASE)
    return test or (u.scheme == "https" and (u.hostname or "").endswith(".icloud.com"))

def request(cfg, method, url, body=None, headers=None):
    """Follows redirects itself so the password is only ever sent to iCloud."""
    for _ in range(5):
        if not allowed(url):
            raise RuntimeError("Refusing to send the password to " + url)
        auth = base64.b64encode(("%s:%s" % (cfg["apple_id"], cfg["password"])).encode()).decode()
        req = urllib.request.Request(url, body.encode() if body else None,
                                     dict(headers or {}, Authorization="Basic " + auth), method=method)
        try:
            with OPENER.open(req, timeout=20) as r:
                return r.status, r.read(), url
        except urllib.error.HTTPError as e:
            if e.code in (301, 302, 307, 308):
                url = urllib.parse.urljoin(url, e.headers["Location"])
                continue
            return e.code, b"", url
    raise RuntimeError("Too many redirects from iCloud")

def propfind(cfg, url, prop, depth="0"):
    body = ('<d:propfind xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav"><d:prop>%s</d:prop></d:propfind>' % prop)
    code, data, final = request(cfg, "PROPFIND", url, body, {"Depth": depth, "Content-Type": "application/xml"})
    if code == 401:
        raise RuntimeError("iCloud rejected the email or app-specific password")
    if code != 207:
        raise RuntimeError("iCloud returned error %d" % code)
    return ET.fromstring(data), final

def find_calendar(cfg, name):
    root, url = propfind(cfg, BASE, "<d:current-user-principal/>")
    principal = urllib.parse.urljoin(url, root.findtext(".//d:current-user-principal/d:href", namespaces=NS))
    root, url = propfind(cfg, principal, "<c:calendar-home-set/>")
    home = urllib.parse.urljoin(url, root.findtext(".//c:calendar-home-set/d:href", namespaces=NS))
    root, url = propfind(cfg, home, "<d:displayname/><d:resourcetype/>", "1")
    names = []
    for r in root.findall("d:response", NS):
        if r.find(".//d:resourcetype/c:calendar", NS) is None:
            continue
        label = r.findtext(".//d:displayname", namespaces=NS) or ""
        names.append(label)
        if label.strip().lower() == name.lower():
            return urllib.parse.urljoin(url, r.findtext("d:href", namespaces=NS)).rstrip("/") + "/"
    raise RuntimeError("No calendar called %s. Found: %s" % (name, ", ".join(names) or "none"))

def config():
    try:
        return json.loads(CONFIG.read_text())
    except FileNotFoundError:
        return None

def put(cfg, uid, ics):
    code = request(cfg, "PUT", cfg["calendar"] + uid + ".ics", ics, {"Content-Type": "text/calendar; charset=utf-8"})[0]
    if code not in (200, 201, 204):
        raise RuntimeError("iCloud refused an event (error %d)" % code)

def delete(cfg, uid):
    code = request(cfg, "DELETE", cfg["calendar"] + uid + ".ics")[0]
    if code not in (200, 204, 404):
        raise RuntimeError("iCloud would not remove an event (error %d)" % code)
