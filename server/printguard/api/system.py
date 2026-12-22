"""Signing in, settings, computers, printers, storage and the audit log."""
import json
import time
from pathlib import Path

import cups
from fastapi import APIRouter, Depends, HTTPException, Request, Response

from .. import erp
from ..context import SESSION_SECONDS, sha
from ..settings import ERP_FIELDS, LOCAL_ADMIN
from ..spooler import ONLINE_SECONDS, clean_ip
from .models import Credentials, DeviceEdit, PasswordChange, SettingsEdit, VerifyLink, VerifyTest


def erp_values(form: VerifyLink):
    """Turn the form into ERP settings. true, false and numbers mean those, anything else is text."""
    values = {name: getattr(form, name) for name in ERP_FIELDS if name != "success_value"}
    if form.success_value:
        try:
            typed = json.loads(form.success_value)
        except ValueError:
            typed = form.success_value
        values["success_value"] = typed if isinstance(typed, (bool, int)) else form.success_value
    return values


def build(ctx):
    router = APIRouter(prefix="/api/admin")
    db, cfg = ctx.db, ctx.cfg

    @router.post("/login")
    def login(body: Credentials, request: Request, response: Response):
        ip = clean_ip(request.client.host)
        email, name = ctx.check_login(body, "admin", ip)
        roles = ctx.roles(email)
        if not roles["admin"]:
            raise HTTPException(403, "Your account is not allowed to see the print history.")
        response.set_cookie("pg_session", ctx.open_session(email, ip), max_age=SESSION_SECONDS, httponly=True,
                            samesite="strict", secure=request.url.scheme == "https")
        ctx.audit({"email": email, "ip": ip}, "signed in")
        return {"name": name or email, **roles}

    @router.post("/logout")
    def logout(request: Request, response: Response):
        ctx.sessions.pop(sha(request.cookies.get("pg_session", "")), None)
        response.delete_cookie("pg_session")
        return {}

    @router.get("/me")
    def me(who=Depends(ctx.signed_in)):
        return {k: who[k] for k in ("email", "admin", "viewer")}

    # --- settings --------------------------------------------------------------------
    @router.get("/settings")
    def settings(who=Depends(ctx.admin)):
        now = ctx.settings.erp()
        value = now.success_value if now.has_success_value else ""
        return {"verify": {**{n: getattr(now, n) for n in ERP_FIELDS},
                           "success_value": value if isinstance(value, str) else json.dumps(value)},
                "stay_minutes": ctx.settings.stay_minutes, "local_admin": who["email"] == LOCAL_ADMIN}

    def checked(form):
        if not form.url.startswith("https://") and not cfg.erp.allow_http:
            raise HTTPException(400, "The verify link must start with https://")
        if not form.success_field and not form.success_by_status_only:
            raise HTTPException(400, "Say which field shows a correct sign-in, or tick the status code box.")
        values = erp_values(form)
        return values, ctx.settings.erp(values)

    @router.post("/settings")
    def save_settings(body: SettingsEdit, who=Depends(ctx.admin)):
        values, new = checked(body.verify)
        # Staff passwords go to this address, so an unattended admin screen must not be enough.
        ctx.check_login(Credentials(email=who["email"], password=body.password), "admin", who["ip"])
        old, old_stay = ctx.settings.erp(), ctx.settings.stay_minutes
        ctx.settings.save_erp(values)
        ctx.settings.set("stay_minutes", body.stay_minutes)
        ctx.audit(who, "settings changed", "verify link", f"{old.url} to {new.url}" if old.url != new.url else "rules saved, same link")
        if old_stay != body.stay_minutes:
            ctx.audit(who, "settings changed", "stay signed in", f"{old_stay} to {body.stay_minutes} minutes")
        return {}

    @router.post("/settings/test")
    def test_verify(body: VerifyTest, who=Depends(ctx.admin)):
        """Try a link before saving it. Shows the shape of the reply with every value hidden."""
        _values, new = checked(body.verify)
        ctx.audit(who, "verify link tested", new.url, f"with {body.email}")
        try:
            resp = erp.send(new, body.email.strip(), body.password)
        except Exception as e:
            return {"result": erp.UNAVAILABLE, "status": None, "reply": f"No answer: {type(e).__name__}"}
        try:
            reply = json.dumps(erp.shape(resp.json()), indent=2)[:5000]
        except ValueError:
            reply = "The reply is not JSON."
        return {"result": erp.judge(new, resp).status, "status": resp.status_code, "reply": reply}

    @router.post("/password")
    def change_password(body: PasswordChange, who=Depends(ctx.admin)):
        if who["email"] != LOCAL_ADMIN:
            raise HTTPException(403, "Only the built-in admin has a password here. Yours is your ERP password.")
        ctx.check_login(Credentials(email=LOCAL_ADMIN, password=body.current), "admin", who["ip"])
        ctx.settings.set_admin_password(body.new)
        for key in [k for k, s in ctx.sessions.items() if s["email"] == LOCAL_ADMIN and s is not who]:
            ctx.sessions.pop(key, None)
        ctx.audit(who, "admin password changed")
        return {}

    # --- computers -------------------------------------------------------------------
    @router.get("/system")
    def system(_=Depends(ctx.admin)):
        computers = db.all("""SELECT id, hostname, os_user, os, location, last_ip, version, last_seen
                              FROM devices ORDER BY hostname, os_user""")
        for c in computers:
            c["online"] = c["last_seen"] > time.time() - ONLINE_SECONDS
        try:
            printers = list(ctx.spooler.printers().values())
        except (cups.IPPError, cups.HTTPError, RuntimeError):
            printers = []
        stored = db.one("SELECT count(*) documents, coalesce(sum(size), 0) bytes FROM documents WHERE deleted_at=''")
        return {"computers": computers, "printers": printers, "spooler_ok": ctx.spooler.healthy,
                "archive": {"enabled": cfg.archive.enabled, "keep_days": cfg.archive.keep_days,
                            "low_space": ctx.archive.low_space(), **stored,
                            "free_mb": ctx.archive.free_mb() if cfg.archive.enabled else None}}

    @router.patch("/computers/{device_id}")
    def edit_computer(device_id: int, body: DeviceEdit, who=Depends(ctx.admin)):
        dev = db.one("SELECT * FROM devices WHERE id=?", device_id)
        if dev:
            db.run("UPDATE devices SET location=? WHERE id=?", body.location.strip(), device_id)
            ctx.audit(who, "location changed", dev["hostname"], f"{dev['location'] or 'none'} to {body.location.strip() or 'none'}")
        return {}

    @router.delete("/computers/{device_id}")
    def remove_computer(device_id: int, who=Depends(ctx.admin)):
        dev = db.one("SELECT * FROM devices WHERE id=?", device_id)
        if dev:
            db.run("DELETE FROM devices WHERE id=?", device_id)
            ctx.audit(who, "computer removed", dev["hostname"], f"computer user {dev['os_user']}")
        return {}

    @router.get("/logins")
    def logins(_=Depends(ctx.admin)):
        return {"rows": db.all("SELECT * FROM logins WHERE result != 'ok' ORDER BY id DESC LIMIT 200")}

    @router.get("/audit")
    def audit_log(_=Depends(ctx.admin)):
        return {"rows": db.all("SELECT id, at, actor, ip, action, target, detail FROM audit ORDER BY id DESC LIMIT 500")}

    @router.get("/setup-file")
    def setup_file(who=Depends(ctx.admin)):
        ctx.audit(who, "setup file downloaded")
        ca = Path(cfg.tls_cert).read_text() if cfg.tls_cert else ""
        data = json.dumps({"server": cfg.public_url, "key": cfg.enroll_key, "ca": ca}, indent=2)
        return Response(data, media_type="application/json",
                        headers={"Content-Disposition": "attachment; filename=printguard-setup.json"})

    return router
