"""A complete Print Guard service with a stand-in ERP and print system."""
import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parents[1]))
from printguard.app import create_app                                  # noqa: E402
from printguard.archive import Archive                                 # noqa: E402
from printguard.config import ArchiveConfig, Config, ErpConfig         # noqa: E402
from printguard.db import Database                                     # noqa: E402
from printguard.spooler import Spooler                                 # noqa: E402

KEY = "k" * 32


@pytest.fixture
def fake_erp():
    state = {"code": 200, "body": {"success": True, "user": {"name": "Mary"}}, "delay": 0, "calls": 0}

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            state["calls"] += 1
            state["got"] = self.rfile.read(int(self.headers["Content-Length"]))
            time.sleep(state["delay"])
            self.send_response(state["code"])
            self.send_header("Location", "/ok")
            self.end_headers()
            body = state["body"]
            self.wfile.write(body.encode() if isinstance(body, str) else json.dumps(body).encode())

        def log_message(self, *a):
            pass
    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, args=(0.02,), daemon=True).start()
    state["url"] = f"http://127.0.0.1:{srv.server_port}/login"
    yield state
    srv.shutdown()


def erp_cfg(state, **kw):
    return ErpConfig(**{"url": state["url"], "allow_http": True, "success_field": "success",
                        "success_value": True, "name_field": "user.name", "timeout_seconds": 0.4, **kw})


class FakeSpooler(Spooler):
    def __init__(self, *a):
        super().__init__(*a)
        self.released, self.cancelled = [], []

    def release(self, job): self.released.append(job["id"])
    def cancel(self, job): self.cancelled.append(job["id"])


@pytest.fixture
def world(tmp_path, fake_erp):
    key = tmp_path / "archive.key"
    key.write_text("ab" * 32)
    spool = tmp_path / "spool"
    spool.mkdir()
    cfg = Config(enroll_key=KEY, admins=["boss@x.ie", "auditor@x.ie"], erp=erp_cfg(fake_erp), database=str(tmp_path / "t.db"),
                 apps_dir=str(tmp_path / "apps"),
                 archive=ArchiveConfig(path=str(tmp_path / "archive"), key_file=str(key), viewers=["auditor@x.ie", "clerk@x.ie"], min_free_mb=1))
    db = Database(cfg.database)
    archive = Archive(cfg.archive, db, spool_dir=str(spool))
    sp = FakeSpooler(db, cfg, archive)
    app = create_app(cfg, sp, start_spooler=False)
    app.state.ctx.archive = archive

    class W:
        pass
    w = W()
    w.db, w.sp, w.erp, w.app, w.n = db, sp, fake_erp, app, 0
    w.cfg, w.archive, w.root = cfg, archive, tmp_path

    def pc(ip, host, user="staff"):
        async def from_ip(scope, receive, send):
            await app({**scope, "client": (ip, 5000)}, receive, send)
        c = TestClient(from_ip)
        r = c.post("/api/agent/enroll", json={"key": KEY, "hostname": host, "os_user": user, "location": "Dublin"})
        c.headers["Authorization"] = "Bearer " + r.json()["token"]
        return c

    def job(ip, user="staff", name="doc", content=b"%PDF-1.4 SECRET-CONTENT", **kw):
        w.n += 1
        row = {"cups_id": w.n, "cups_created": 1, "document": name, "printer": "Office", "origin_ip": ip,
               "os_user": user, "submitted_at": "2026-01-01T10:00:00+00:00", "submitted_ts": time.time(), **kw}
        (spool / f"d{w.n:05d}-001").write_bytes(content)
        db.run(f"INSERT INTO jobs ({','.join(row)}) VALUES ({','.join('?' * len(row))})", *row.values())
        return w.n
    def web(email):
        c = TestClient(app)
        assert c.post("/api/admin/login", json={"email": email, "password": "p"}).status_code == 200
        return c
    w.pc, w.job, w.web = pc, job, web
    w.status = lambda i: db.one("SELECT status FROM jobs WHERE id=?", i)["status"]
    return w
