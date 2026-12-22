"""Keeps the print history in step with CUPS, and holds, releases and cancels jobs."""
import logging
import tempfile
import threading
import time
from datetime import datetime, timezone
from urllib.parse import urlsplit

import cups

from . import audit, pages
from .db import now_iso

log = logging.getLogger("printguard.spooler")

URI_PREFIX = "printguard:"
ATTRS = ["job-id", "job-name", "job-state", "job-printer-uri", "job-originating-host-name",
         "job-originating-user-name", "time-at-creation", "job-k-octets", "copies", "sides",
         "print-color-mode", "media", "number-of-documents", "job-state-reasons"]
CANCELED, ABORTED, COMPLETED = 7, 8, 9
ONLINE_SECONDS = 20


def clean_ip(ip):
    ip = (ip or "").strip("[]").split("%")[0]
    if ip in ("localhost", "::1"):
        return "127.0.0.1"
    return ip[7:] if ip.lower().startswith("::ffff:") else ip


def printer_ip(uri):
    try:
        return urlsplit(uri.removeprefix(URI_PREFIX)).hostname or ""
    except ValueError:
        return ""


def bare_user(name):
    """'OFFICE\\mary' and 'mary@OFFICE' are both 'mary'."""
    return (name or "").split("\\")[-1].split("@")[0].lower()


def first(value, default=""):
    if isinstance(value, (list, tuple)):
        value = value[0] if value else default
    return default if value is None else value


def connect():
    """A CUPS connection that has proven it runs as a print administrator.

    CUPS only reveals document names, users and addresses to authenticated administrators,
    but never asks for proof when listing jobs: it just leaves those details out. Reading
    this admin-only file makes the local login happen, and it lasts for the connection.
    """
    conn = cups.Connection()
    with tempfile.TemporaryFile() as f:
        conn.getFile("/admin/conf/cupsd.conf", fd=f.fileno())
    return conn


class Spooler:
    def __init__(self, db, cfg, archive, spool_dir="/var/spool/cups"):
        self.db, self.cfg, self.archive, self.spool_dir = db, cfg, archive, spool_dir
        self.stop = threading.Event()
        self.healthy = False
        self._last_cleanup = 0

    # --- which computer does a job belong to ---------------------------------
    def device_for(self, job, online_only=True):
        """The one app that should show this job, or None if that is not certain."""
        since = time.time() - ONLINE_SECONDS if online_only else 0
        found = self.db.all(
            "SELECT * FROM devices WHERE last_ip = ? AND last_seen >= ? ORDER BY last_seen DESC",
            job["origin_ip"], since) if job["origin_ip"] else []
        if len(found) > 1:       # several people signed in to the same computer
            found = [d for d in found if bare_user(d["os_user"]) == bare_user(job["os_user"])]
        return found[0] if len(found) == 1 else None

    # --- actions -------------------------------------------------------------
    def release(self, job):
        connect().setJobHoldUntil(job["cups_id"], "no-hold")

    def cancel(self, job):
        try:
            connect().cancelJob(job["cups_id"])
        except (cups.IPPError, cups.HTTPError, RuntimeError) as e:
            log.warning("could not cancel job %s: %s", job["cups_id"], e)

    def close(self, job, status, reason):
        """End a waiting job without printing. False if it was already decided."""
        changed = self.db.run(
            "UPDATE jobs SET status=?, reason=?, decided_at=?, finished_at=? "
            "WHERE id=? AND status='pending'",
            status, reason, now_iso(), now_iso(), job["id"])
        if changed:
            self.cancel(job)
        return bool(changed)

    # --- background loop -----------------------------------------------------
    def printers(self):
        return {name: {"name": name, "group": p.get("printer-location", ""),
                       "ip": printer_ip(p.get("device-uri", "")),
                       "protected": p.get("device-uri", "").startswith(URI_PREFIX)}
                for name, p in cups.Connection().getPrinters().items()}

    def tick(self):
        conn = connect()
        protected = {n: p for n, p in conn.getPrinters().items()
                     if p.get("device-uri", "").startswith(URI_PREFIX)}
        active = conn.getJobs(which_jobs="not-completed", requested_attributes=ATTRS)
        for cups_id, a in active.items():
            printer = a.get("job-printer-uri", "").rsplit("/", 1)[-1]
            if printer in protected and int(first(a.get("number-of-documents"), 0)) > 0 \
                    and "job-incoming" not in str(a.get("job-state-reasons")):
                self._record(cups_id, printer, protected[printer], a)
        self._reconcile(conn, active)
        self._expire()
        self._cleanup()

    def _record(self, cups_id, printer, info, a):
        if "job-originating-user-name" not in a:
            raise RuntimeError("CUPS is hiding job details; is this user in the lpadmin group?")
        created = int(a["time-at-creation"])
        if self.db.one("SELECT id FROM jobs WHERE cups_id=? AND cups_created=?", cups_id, created):
            return
        # PDF copies/sides normally arrive as separate attributes, not in the file.
        docs = int(first(a.get("number-of-documents"), 1))
        # The spool folder lets us open files by name but not list them.
        counts = [pages.count(f"{self.spool_dir}/d{cups_id:05d}-{i:03d}") for i in range(1, docs + 1)]
        n = sum(counts) if None not in counts else None
        copies = int(first(a.get("copies"), 1))
        job = {
            "cups_id": cups_id, "cups_created": created,
            "document": str(a.get("job-name") or "Untitled")[:500], "printer": printer,
            "printer_group": info.get("printer-location", ""), "printer_ip": printer_ip(info["device-uri"]),
            "pages": n, "copies": copies, "total_pages": n * copies if n else None,
            "sides": str(first(a.get("sides"))), "color": str(first(a.get("print-color-mode"))),
            "paper": str(first(a.get("media"))), "size_kb": a.get("job-k-octets"),
            "docs_total": docs,
            "origin_ip": clean_ip(a.get("job-originating-host-name")),
            "os_user": str(a.get("job-originating-user-name") or ""),
            "submitted_at": datetime.fromtimestamp(created, timezone.utc).isoformat(),
            # Waiting time counts from when we saw it, so a server restart does not expire jobs.
            "submitted_ts": time.time(),
        }
        device = self.device_for(job, online_only=False)
        if device:
            job.update(computer=device["hostname"], location=device["location"], os=device["os"])
        cols = ", ".join(job)
        self.db.run(f"INSERT OR IGNORE INTO jobs ({cols}) VALUES ({', '.join('?' * len(job))})",
                    *job.values())

    def _reconcile(self, conn, active):
        """Pick up jobs that ended without passing through us or the gate."""
        for job in self.db.all("SELECT * FROM jobs WHERE status IN ('pending','approved','printing')"):
            a = active.get(job["cups_id"])
            if a and int(a["time-at-creation"]) == job["cups_created"]:
                continue
            try:
                state = conn.getJobAttributes(job["cups_id"]).get("job-state")
            except cups.IPPError:
                state = None
            status, reason = {
                CANCELED: ("cancelled", "Cancelled from the print queue"),
                ABORTED: ("failed", "The print system could not process the document"),
            }.get(state, ("failed", "The job disappeared from the print queue"))
            # The gate may have just recorded 'printed'; never overwrite a finished row.
            self.db.run("UPDATE jobs SET status=?, reason=?, finished_at=? WHERE id=? AND status=?",
                        status, reason, now_iso(), job["id"], job["status"])

    def _expire(self):
        limit = time.time() - self.cfg.approval_timeout_seconds
        for job in self.db.all("SELECT * FROM jobs WHERE status='pending' AND submitted_ts < ?", limit):
            reason = "Nobody signed in within the time limit"
            if not self.device_for(job):
                reason = f"The Print Guard app was not running on {job['origin_ip'] or 'that computer'}"
            self.close(job, "expired", reason)

    def _cleanup(self):
        if time.time() - self._last_cleanup < 3600:
            return
        self._last_cleanup = time.time()
        copies = self.archive.remove_expired()
        if copies:
            audit.add(self.db, "system", "documents deleted", detail=f"{copies} past {self.cfg.archive.keep_days} days")
        if not self.cfg.retention_days:
            return
        limit = time.time() - self.cfg.retention_days * 86400
        gone = "SELECT id FROM jobs WHERE submitted_ts < ? AND finished_at != '' AND on_hold = 0"
        self.db.run(f"DELETE FROM documents WHERE deleted_at != '' AND job_id IN ({gone})", limit)
        # A job whose copy still exists stays until the copy itself has been deleted.
        rows = self.db.run(f"DELETE FROM jobs WHERE id IN ({gone}) AND id NOT IN (SELECT job_id FROM documents)", limit)
        if rows:
            audit.add(self.db, "system", "history deleted", detail=f"{rows} past {self.cfg.retention_days} days")
        self.db.run("DELETE FROM logins WHERE ts < ?", limit)

    def run(self):
        while not self.stop.is_set():
            try:
                self.tick()
                self.healthy = True
            except Exception as e:
                if self.healthy:
                    log.exception("print system problem")
                else:
                    log.error("print system problem: %s", e)
                self.healthy = False
            self.stop.wait(1)
