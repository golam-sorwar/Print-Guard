import time

from fastapi.testclient import TestClient

from printguard import audit


def test_admin_access(world):
    c = TestClient(world.app)
    for path in ("jobs", "jobs.csv", "system", "logins", "setup-file", "audit", "me", "jobs/1/documents"):
        assert c.get(f"/api/admin/{path}").status_code == 401
    assert c.post("/api/admin/login", json={"email": "mary@x.ie", "password": "p"}).status_code == 403
    assert c.get("/api/admin/jobs").status_code == 401
    assert c.post("/api/admin/login", json={"email": "Boss@x.ie", "password": "p"}).status_code == 200
    assert c.get("/api/admin/jobs").status_code == 200
    c.post("/api/admin/logout")
    assert c.get("/api/admin/jobs").status_code == 401


def test_history_search_and_export(world):
    c = TestClient(world.app)
    c.post("/api/admin/login", json={"email": "boss@x.ie", "password": "p"})
    world.job("10.0.0.1", name='=HYPERLINK("http://evil")')
    world.job("10.0.0.2", name="100% report", status="printed", total_pages=6)
    d = c.get("/api/admin/jobs", params={"q": "100%"}).json()
    assert (d["count"], d["printed"], d["pages"]) == (1, 1, 6)
    assert c.get("/api/admin/jobs", params={"q": "10.0.0.1"}).json()["count"] == 1
    today = time.strftime("%Y-%m-%d")
    assert c.get("/api/admin/jobs", params={"date_from": today, "date_to": today}).json()["count"] == 2
    assert c.get("/api/admin/jobs", params={"date_from": "x"}).status_code == 400
    assert "'=HYPERLINK" in c.get("/api/admin/jobs.csv").text


def test_totals_per_printer(world):
    c = TestClient(world.app)
    c.post("/api/admin/login", json={"email": "boss@x.ie", "password": "p"})
    for printer, group, pages, status in (("T1", "Teachers", 2, "printed"), ("T1", "Teachers", 3, "printed"),
                                          ("T1", "Teachers", 9, "denied"), ("A", "Academic staff", 4, "printed")):
        world.job("10.0.0.1", printer=printer, printer_group=group, total_pages=pages, status=status)
    d = c.get("/api/admin/jobs").json()
    assert [(p["printer"], p["documents"], p["pages"]) for p in d["by_printer"]] == [("T1", 2, 5), ("A", 1, 4)]
    assert c.get("/api/admin/jobs", params={"printer": "A"}).json()["count"] == 1
    assert c.get("/api/admin/jobs", params={"q": "teachers"}).json()["count"] == 3


def test_only_administrators_get_in(world):
    # clerk is listed as a document viewer but is not an administrator
    for email in ("clerk@x.ie", "mary@x.ie"):
        assert TestClient(world.app).post("/api/admin/login", json={"email": email, "password": "p"}).status_code == 403


def test_built_in_admin_works_without_the_erp(world):
    settings = world.app.state.ctx.settings
    c = TestClient(world.app)
    login = {"email": "admin", "password": "correct horse battery"}
    assert c.post("/api/admin/login", json=login).status_code == 401        # no password set: no way in
    settings.set_admin_password(login["password"])
    world.erp["code"] = 500
    assert c.post("/api/admin/login", json=login).status_code == 200
    assert c.get("/api/admin/me").json() == {"email": "admin", "admin": True, "viewer": True}
    assert login["password"] not in str(world.db.all("SELECT * FROM settings"))
    # it can't be used to print
    pc = world.pc("10.0.0.1", "PC")
    job = world.job("10.0.0.1")
    assert pc.post("/api/agent/approve", json={"job_ids": [job], **login}).status_code == 503
    new = "another long password"
    assert c.post("/api/admin/password", json={"current": "wrong", "new": new}).status_code == 401
    assert c.post("/api/admin/password", json={"current": login["password"], "new": new}).status_code == 200
    assert not settings.admin_password_ok(login["password"]) and settings.admin_password_ok(new)


def link(world, **kw):
    return {"url": world.erp["url"], "email_field": "email", "password_field": "password",
            "success_field": "success", "success_value": "true", "name_field": "user.name", **kw}


def test_changing_the_verify_link(world):
    c = world.web("boss@x.ie")
    body = {"verify": link(world, email_field="user", success_field="status", success_value="ok"), "stay_minutes": 5}
    world.erp["body"] = {"success": False}
    assert c.post("/api/admin/settings", json={**body, "password": "bad"}).status_code == 401
    assert c.get("/api/admin/settings").json()["verify"]["email_field"] == "email"
    world.erp["body"] = {"success": True}
    assert c.post("/api/admin/settings", json={**body, "password": "p"}).status_code == 200
    got = c.get("/api/admin/settings").json()
    assert (got["verify"]["email_field"], got["verify"]["success_value"], got["stay_minutes"]) == ("user", "ok", 5)
    assert "settings changed" in [r["action"] for r in c.get("/api/admin/audit").json()["rows"]]
    pc = world.pc("10.0.0.1", "PC")
    job = world.job("10.0.0.1")
    approve = {"job_ids": [job], "email": "mary@x.ie", "password": "p"}
    assert pc.post("/api/agent/approve", json=approve).status_code == 401
    world.erp["body"] = {"status": "ok"}
    assert pc.post("/api/agent/approve", json=approve).status_code == 200
    assert b'"user"' in world.erp["got"]


def test_unsafe_links_are_refused_and_api_keys_stay_home(world):
    c = world.web("boss@x.ie")
    world.cfg.erp.headers = {"X-Api-Key": "secret"}
    settings = world.app.state.ctx.settings
    assert settings.erp({"url": world.erp["url"] + "/v2"}).headers == {"X-Api-Key": "secret"}
    assert settings.erp({"url": "https://other.example/login"}).headers == {}
    bad = link(world, success_field="")
    assert c.post("/api/admin/settings", json={"verify": bad, "stay_minutes": 5, "password": "p"}).status_code == 400
    world.cfg.erp.allow_http = False
    assert c.post("/api/admin/settings", json={"verify": link(world), "stay_minutes": 5, "password": "p"}).status_code == 400


def test_link_test_hides_values(world):
    world.erp["body"] = {"success": True, "token": "abc123"}
    d = world.web("boss@x.ie").post("/api/admin/settings/test",
                                    json={"verify": link(world), "email": "mary@x.ie", "password": "p"}).json()
    assert d["result"] == "ok" and "token" in d["reply"] and "abc123" not in d["reply"]


def test_admin_actions_are_logged_and_tampering_shows(world):
    c = world.web("boss@x.ie")
    c.get("/api/admin/jobs.csv", params={"q": "invoice"})
    c.get("/api/admin/setup-file")
    assert [(r["actor"], r["action"]) for r in c.get("/api/admin/audit").json()["rows"]] == \
        [("boss@x.ie", "setup file downloaded"), ("boss@x.ie", "history exported"), ("boss@x.ie", "signed in")]
    assert audit.first_problem(world.db) is None
    for sql in ("UPDATE audit SET actor='x'", "DELETE FROM audit"):
        try:
            world.db.run(sql)
            raise AssertionError("audit entry was changed")
        except Exception as e:
            assert "cannot be" in str(e)
    world.db.run("DROP TRIGGER audit_no_update")          # someone with full access to the file
    world.db.run("UPDATE audit SET actor='someone else' WHERE id=2")
    assert audit.first_problem(world.db) == 2


def test_downloads_only_offer_installers(world):
    apps = world.root / "apps"
    c = TestClient(world.app)
    assert c.get("/api/downloads").json() == {"files": []}
    apps.mkdir()
    (apps / "PrintGuard-1.exe").write_bytes(b"app")
    (apps / "notes.txt").write_text("private")
    assert [f["system"] for f in c.get("/api/downloads").json()["files"]] == ["windows"]
    assert c.get("/downloads/PrintGuard-1.exe").content == b"app"
    for bad in ("notes.txt", "..%2ft.db", "..%2farchive.key"):
        assert c.get(f"/downloads/{bad}").status_code == 404
    assert c.get("/install").status_code == 200
