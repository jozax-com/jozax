#!/usr/bin/env python3
"""Jozax lead capture service.

Receives "contact me" requests from the jozax.com form, appends each one to a
CSV file, and (if configured) emails a notification through the Resend API.

Standard library only. Runs behind nginx on 127.0.0.1, which proxies
POST /api/lead to it.

Environment:
  LEADS_PORT        port to listen on (default 8787)
  LEADS_FILE        CSV path (default $STATE_DIRECTORY/leads.csv or ./leads.csv)
  RESEND_API_KEY    optional; when set, an email is sent for every lead
  NOTIFY_TO         notification recipient (default hi@jozax.com)
  NOTIFY_FROM       sender (default "Jozax website <leads@send.jozax.com>")
"""

import csv
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("LEADS_PORT", "8787"))
STATE_DIR = os.environ.get("STATE_DIRECTORY", ".")
LEADS_FILE = os.environ.get("LEADS_FILE", os.path.join(STATE_DIR, "leads.csv"))
RESEND_API_KEY = os.environ.get("RESEND_API_KEY", "").strip()
NOTIFY_TO = os.environ.get("NOTIFY_TO", "hi@jozax.com")
NOTIFY_FROM = os.environ.get("NOTIFY_FROM", "Jozax website <leads@send.jozax.com>")

EMAIL_RE = re.compile(r"^[^@\s<>\"']{1,64}@[^@\s<>\"']{1,255}\.[A-Za-z]{2,}$")
MAX_BODY = 4096
RATE_LIMIT = 5          # submissions
RATE_WINDOW = 3600      # per hour, per IP

_lock = threading.Lock()
_hits: dict[str, list[float]] = {}


def rate_limited(ip: str) -> bool:
    now = time.time()
    with _lock:
        recent = [t for t in _hits.get(ip, []) if now - t < RATE_WINDOW]
        limited = len(recent) >= RATE_LIMIT
        if not limited:
            recent.append(now)
        _hits[ip] = recent
        return limited


def clean(value, limit):
    # Strip control characters and leading formula characters (CSV injection).
    text = re.sub(r"[\x00-\x1f\x7f]", " ", str(value or "")).strip()[:limit]
    return ("'" + text) if text[:1] in ("=", "+", "-", "@") else text


def save(row):
    new = not os.path.exists(LEADS_FILE)
    with _lock, open(LEADS_FILE, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["received_utc", "email", "charity", "ip", "user_agent"])
        w.writerow(row)


def notify(email, charity):
    if not RESEND_API_KEY:
        return
    subject = f"New lead: {charity or email}"
    text = (
        f"Someone asked to be contacted on jozax.com.\n\n"
        f"Email:   {email}\nCharity: {charity or '(not given)'}\n\n"
        f"Reply to this message to answer them directly."
    )
    payload = json.dumps({
        "from": NOTIFY_FROM, "to": [NOTIFY_TO], "reply_to": email,
        "subject": subject, "text": text,
    }).encode()
    req = urllib.request.Request(
        "https://api.resend.com/emails", data=payload, method="POST",
        headers={"Authorization": f"Bearer {RESEND_API_KEY}",
                 "Content-Type": "application/json",
                 "User-Agent": "jozax-leads/1.0"},
    )
    try:
        urllib.request.urlopen(req, timeout=10).read()
    except urllib.error.URLError as e:  # lead is already saved; just log
        print(f"notify failed: {e}", flush=True)


class Handler(BaseHTTPRequestHandler):
    server_version = "jozax-leads"

    def log_message(self, fmt, *args):  # keep logs free of personal data
        pass

    def _reply(self, status, body, wants_json):
        if wants_json:
            data = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        else:  # plain HTML form post (JavaScript disabled)
            self.send_response(303)
            self.send_header("Location", "/#thanks" if status == 200 else "/#contact")
            self.end_headers()

    def do_POST(self):
        if self.path != "/api/lead":
            return self._reply(404, {"error": "Not found"}, True)
        ctype = self.headers.get("Content-Type", "")
        wants_json = "application/json" in ctype
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > MAX_BODY:
            return self._reply(400, {"error": "Invalid request."}, wants_json)
        raw = self.rfile.read(length).decode("utf-8", "replace")
        try:
            data = json.loads(raw) if wants_json else {
                k: v[0] for k, v in urllib.parse.parse_qs(raw).items()}
        except ValueError:
            return self._reply(400, {"error": "Invalid request."}, wants_json)

        if data.get("website"):  # honeypot filled in: silently accept bots
            return self._reply(200, {"ok": True}, wants_json)

        ip = self.headers.get("X-Real-IP") or self.client_address[0]
        if rate_limited(ip):
            return self._reply(429, {"error": "Too many requests. Please try again later."}, wants_json)

        email = clean(data.get("email"), 254).lower()
        if not EMAIL_RE.match(email):
            return self._reply(400, {"error": "Please enter a valid email address."}, wants_json)
        charity = clean(data.get("charity"), 200)

        save([datetime.now(timezone.utc).isoformat(timespec="seconds"), email,
              charity, ip, clean(self.headers.get("User-Agent"), 200)])
        threading.Thread(target=notify, args=(email, charity), daemon=True).start()
        return self._reply(200, {"ok": True}, wants_json)


if __name__ == "__main__":
    print(f"jozax-leads listening on 127.0.0.1:{PORT}, saving to {LEADS_FILE}, "
          f"email alerts {'on' if RESEND_API_KEY else 'off'}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
