"""Commands for running and checking the server. On the server: sudo printguard COMMAND"""
import argparse
import getpass
import json
import logging
import secrets

from . import audit, erp
from .config import load


def serve(cfg):
    import uvicorn

    from .app import create_app
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    uvicorn.run(create_app(cfg), host=cfg.listen, port=cfg.port, access_log=False, proxy_headers=False,
                ssl_certfile=cfg.tls_cert or None, ssl_keyfile=cfg.tls_key or None)


def settings_for(cfg):
    from .db import Database
    from .settings import Settings
    return Settings(Database(cfg.database), cfg)


def check_erp(cfg):
    link = settings_for(cfg).erp()
    print(f"Testing {link.url}\nRun this twice: once with a correct password, once with a wrong one.")
    email, password = input("ERP email: ").strip(), getpass.getpass("ERP password (not shown): ")
    try:
        resp = erp.send(link, email, password)
    except Exception as e:
        raise SystemExit(f"Could not reach the ERP: {e}")
    print(f"\nHTTP status: {resp.status_code}")
    try:
        print("Reply (values hidden):", json.dumps(erp.shape(resp.json()), indent=2))
    except ValueError:
        print("Reply is not JSON:", resp.headers.get("content-type", "unknown type"))
    print("Print Guard would treat this as:", erp.judge(link, resp).status)


def reset_admin_password(cfg):
    settings, password = settings_for(cfg), secrets.token_urlsafe(12)
    settings.set_admin_password(password)
    audit.add(settings.db, "server", "admin password reset", detail="from the server's command line")
    print(f"Web page sign-in:  user name admin   password {password}\nChange it under Settings after signing in.")


def verify_audit(cfg):
    from .db import Database
    bad = audit.first_problem(Database(cfg.database))
    if bad:
        raise SystemExit(f"PROBLEM: the audit log was changed at or before entry {bad}.")
    print("The audit log is complete and unchanged.")


def verify_documents(cfg):
    from .archive import Archive
    from .db import Database
    checked = problems = 0
    for doc_id, problem in Archive(cfg.archive, Database(cfg.database)).check_all():
        checked += 1
        if problem:
            problems += 1
            print(f"PROBLEM: document {doc_id}: {problem}")
    print(f"{checked} stored documents checked, {problems} with problems.")
    raise SystemExit(1 if problems else 0)


COMMANDS = {"serve": serve, "check-erp": check_erp, "reset-admin-password": reset_admin_password,
            "verify-audit": verify_audit, "verify-documents": verify_documents}

if __name__ == "__main__":
    parser = argparse.ArgumentParser(prog="printguard", description=__doc__)
    parser.add_argument("command", choices=COMMANDS)
    COMMANDS[parser.parse_args().command](load())
