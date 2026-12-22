"""What every part of the web service shares, and the two ways of proving who you are."""
import hashlib
import secrets
import time

from fastapi import HTTPException, Request

from . import audit, erp
from .archive import Archive
from .db import Database, now_iso
from .settings import LOCAL_ADMIN, Settings
from .spooler import Spooler, clean_ip

SESSION_SECONDS = 8 * 3600
MAX_STAY_SECONDS = 8 * 3600        # a print session ends after this even if used all the time
FAIL_WINDOW = 600
MAX_FAILS_EMAIL, MAX_FAILS_IP = 5, 20

MESSAGES = {
    erp.INVALID: "Email or password is not correct.",
    erp.UNAVAILABLE: "The ERP system can't be reached, so printing is blocked. Try again shortly or tell IT.",
    "blocked": "Too many wrong attempts. Wait 10 minutes and try again.",
}


def sha(token):
    return hashlib.sha256(token.encode()).hexdigest()


class Context:
    def __init__(self, cfg, spooler=None):
        self.cfg = cfg
        self.db = Database(cfg.database)
        self.archive = Archive(cfg.archive, self.db)
        self.spooler = spooler or Spooler(self.db, cfg, self.archive)
        self.settings = Settings(self.db, cfg)
        self.sessions = {}
        self.print_sessions = {}

    def audit(self, session, action, target="", detail=""):
        audit.add(self.db, session["email"], action, target, detail, session["ip"])

    def check_login(self, creds, source, ip, computer=""):
        """Returns (email, name), or raises with a message that is safe to show."""
        email, since = creds.email.strip().lower(), time.time() - FAIL_WINDOW
        local = source == "admin" and email == LOCAL_ADMIN

        def fails(where, *args):
            return self.db.one(f"SELECT count(*) n FROM logins WHERE {where} AND ts>? AND result='invalid'",
                               *args, since)["n"]
        # The built-in admin is counted per address, so nobody can lock it out from elsewhere.
        by_name = fails("email=? AND ip=?", email, ip) if local else fails("email=?", email)
        if by_name >= MAX_FAILS_EMAIL or fails("ip=?", ip) >= MAX_FAILS_IP:
            result = erp.Result("blocked")
        elif local:
            ok = self.settings.admin_password_ok(creds.password)
            result = erp.Result(erp.OK if ok else erp.INVALID, "Administrator")
        else:
            result = erp.verify(self.settings.erp(), email, creds.password)
        self.db.run("INSERT INTO logins (ts, at, email, result, source, computer, ip) VALUES (?,?,?,?,?,?,?)",
                    time.time(), now_iso(), email, result.status, source, computer, ip)
        if result.status != erp.OK:
            code = {erp.INVALID: 401, erp.UNAVAILABLE: 503, "blocked": 429}[result.status]
            raise HTTPException(code, MESSAGES[result.status])
        return email, result.name

    # --- web sessions ------------------------------------------------------------
    def roles(self, email):
        """Only administrators get in. Opening stored documents needs `viewers` as well."""
        admin = email == LOCAL_ADMIN or email in self.cfg.admins
        return {"admin": admin, "viewer": admin and (email == LOCAL_ADMIN or email in self.cfg.archive.viewers)}

    def open_session(self, email, ip):
        for key in [k for k, s in self.sessions.items() if s["until"] < time.time()]:
            self.sessions.pop(key, None)
        token = secrets.token_urlsafe(32)
        self.sessions[sha(token)] = {"email": email, "ip": ip, "until": time.time() + SESSION_SECONDS, **self.roles(email)}
        return token

    # --- staying signed in to print ------------------------------------------------
    def start_print_session(self, dev, email, name):
        """Lets this computer print as this person without asking again, for a short time."""
        minutes, now = self.settings.stay_minutes, time.time()
        if not minutes:
            return ""
        self.print_sessions = {k: s for k, s in self.print_sessions.items()
                               if s["idle_until"] > now and s["device"] != dev["id"]}
        token = secrets.token_urlsafe(32)
        self.print_sessions[sha(token)] = {"device": dev["id"], "email": email, "name": name,
                                           "idle_until": now + minutes * 60, "ends": now + MAX_STAY_SECONDS}
        return token

    def print_session(self, token, dev, used=False):
        session, now = self.print_sessions.get(sha(token or "")), time.time()
        if not session or session["device"] != dev["id"] or now > min(session["idle_until"], session["ends"]):
            return None
        if used:
            session["idle_until"] = now + self.settings.stay_minutes * 60
        return session

    def end_print_session(self, token):
        self.print_sessions.pop(sha(token or ""), None)

    # The next four are used as FastAPI dependencies.
    def signed_in(self, request: Request):
        session = self.sessions.get(sha(request.cookies.get("pg_session", "")))
        if not session or session["until"] < time.time():
            raise HTTPException(401, "Sign in first.")
        return session

    def admin(self, request: Request):
        session = self.signed_in(request)
        if not session["admin"]:
            raise HTTPException(403, "Only administrators can do this.")
        return session

    def viewer(self, request: Request):
        session = self.signed_in(request)
        if not session["viewer"]:
            raise HTTPException(403, "You are not allowed to open stored documents.")
        return session

    def device(self, request: Request):
        """The computer calling, from its token. Also notes that it is running, and its IP."""
        token = request.headers.get("authorization", "").removeprefix("Bearer ")
        found = self.db.one("SELECT * FROM devices WHERE token_hash=?", sha(token)) if token else None
        if not found:
            raise HTTPException(401, "This computer is not connected to Print Guard.")
        found["last_ip"], found["last_seen"] = clean_ip(request.client.host), time.time()
        self.db.run("UPDATE devices SET last_ip=?, last_seen=? WHERE id=?",
                    found["last_ip"], found["last_seen"], found["id"])
        return found
