"""API used by the desktop app."""
import hmac
import logging
import secrets
import time

import cups
from fastapi import APIRouter, Depends, Header, HTTPException, Request

from ..archive import ArchiveError
from ..context import sha
from ..db import now_iso
from ..spooler import clean_ip
from .models import Approval, Decision, Enroll, SessionApproval, SessionToken

log = logging.getLogger("printguard.agent")


def build(ctx):
    router = APIRouter(prefix="/api/agent")
    db, spooler, cfg = ctx.db, ctx.spooler, ctx.cfg

    def waiting_for(dev):
        """Jobs sent from this computer. The app can only ever see or decide these."""
        jobs = db.all("SELECT * FROM jobs WHERE status='pending' AND origin_ip=? ORDER BY id", dev["last_ip"])
        return [j for j in jobs if (spooler.device_for(j) or {}).get("id") == dev["id"]]

    def approve_one(job, dev, email, name, how):
        """Store a copy, record who approved, then release. True if released."""
        copies = ctx.archive.store(job)          # first, so nothing prints without a copy
        with db.connect() as c:
            took = c.execute(
                """UPDATE jobs SET status='approved', decided_at=?, erp_email=?, erp_name=?, verified_by=?,
                   computer=?, location=?, os=? WHERE id=? AND status='pending'""",
                (now_iso(), email, name, how, dev["hostname"], dev["location"], dev["os"], job["id"])).rowcount
            if took:
                for row in copies:
                    c.execute(f"INSERT INTO documents ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})",
                              tuple(row.values()))
        if not took:                              # expired or decided meanwhile
            ctx.archive.discard(copies)
            return False
        try:
            spooler.release(job)
            return True
        except (cups.IPPError, cups.HTTPError, RuntimeError):
            log.exception("could not release job %s", job["cups_id"])
            db.run("DELETE FROM documents WHERE job_id=?", job["id"])
            ctx.archive.discard(copies)
            db.run("UPDATE jobs SET status='pending' WHERE id=? AND status='approved'", job["id"])
            return False

    def approve_all(job_ids, dev, email, name, how):
        # Read the list now: a job may have expired while the ERP was answering.
        released = 0
        for job in [j for j in waiting_for(dev) if j["id"] in job_ids]:
            try:
                released += approve_one(job, dev, email, name, how)
            except ArchiveError as e:
                log.error("could not store a copy of job %s: %s", job["id"], e)
                raise HTTPException(507, "The server can't store the required copy, so printing is blocked. Tell IT.")
        if not released:
            raise HTTPException(409, "These documents are no longer waiting. Print them again.")
        return {"released": released, "name": name or email}

    @router.post("/enroll")
    def enroll(body: Enroll, request: Request):
        if not hmac.compare_digest(body.key.encode(), cfg.enroll_key.encode()):
            raise HTTPException(403, "The setup key is not correct.")
        token = secrets.token_urlsafe(32)
        db.run("""INSERT INTO devices (token_hash, hostname, os_user, os, location, version, last_ip, last_seen, created_at)
                  VALUES (?,?,?,?,?,?,?,?,?)
                  ON CONFLICT (hostname, os_user) DO UPDATE SET token_hash=excluded.token_hash, os=excluded.os,
                    location=CASE WHEN excluded.location='' THEN location ELSE excluded.location END,
                    version=excluded.version, last_ip=excluded.last_ip, last_seen=excluded.last_seen""",
               sha(token), body.hostname, body.os_user, body.os, body.location, body.version,
               clean_ip(request.client.host), time.time(), now_iso())
        return {"token": token}

    @router.get("/jobs")
    def jobs(dev=Depends(ctx.device), x_print_session: str = Header("")):
        deadline = cfg.approval_timeout_seconds
        return {"notice": cfg.archive.notice if cfg.archive.enabled else "",
                "stay_minutes": ctx.settings.stay_minutes,
                "signed_in": bool(ctx.print_session(x_print_session, dev)),
                "jobs": [{"id": j["id"], "document": j["document"], "printer": j["printer"],
                          "pages": j["pages"], "copies": j["copies"],
                          "seconds_left": max(0, int(j["submitted_ts"] + deadline - time.time()))}
                         for j in waiting_for(dev)]}

    @router.post("/approve")
    def approve(body: Approval, dev=Depends(ctx.device)):
        email, name = ctx.check_login(body, "print", dev["last_ip"], dev["hostname"])
        reply = approve_all(body.job_ids, dev, email, name, "password")
        if body.stay:
            reply["session"] = ctx.start_print_session(dev, email, name)
        return reply

    @router.post("/approve-again")
    def approve_again(body: SessionApproval, dev=Depends(ctx.device)):
        """Print without asking, for someone who chose to stay signed in on this computer."""
        session = ctx.print_session(body.session, dev, used=True)
        if not session:
            raise HTTPException(403, "Sign in again to print.")
        return approve_all(body.job_ids, dev, session["email"], session["name"], "session")

    @router.post("/sign-out")
    def sign_out(body: SessionToken, _=Depends(ctx.device)):
        ctx.end_print_session(body.session)
        return {}

    @router.post("/cancel")
    def cancel(body: Decision, dev=Depends(ctx.device)):
        for job in [j for j in waiting_for(dev) if j["id"] in body.job_ids]:
            spooler.close(job, "denied", "Chose not to print")
        return {}

    return router
