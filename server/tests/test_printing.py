import threading
from pathlib import Path

from fastapi.testclient import TestClient

from printguard.spooler import bare_user, clean_ip


def sign(ids, email="mary@x.ie"):
    return {"job_ids": ids, "email": email, "password": "S3cret-pw"}


def ids(c):
    return [j["id"] for j in c.get("/api/agent/jobs").json()["jobs"]]


def test_name_and_ip_cleanup():
    assert bare_user("OFFICE\\Mary") == bare_user("mary") == "mary"
    assert clean_ip("::ffff:10.0.0.5") == clean_ip("10.0.0.5") == "10.0.0.5"


def test_only_the_sending_computer_sees_and_decides(world):
    a, b = world.pc("10.0.0.1", "PC-A"), world.pc("10.0.0.2", "PC-B")
    j = world.job("10.0.0.1")
    assert ids(a) == [j] and ids(b) == []
    assert b.post("/api/agent/approve", json=sign([j])).status_code == 409
    b.post("/api/agent/cancel", json={"job_ids": [j]})
    assert world.status(j) == "pending" and not world.sp.released
    assert a.post("/api/agent/approve", json=sign([j])).status_code == 200
    row = world.db.one("SELECT * FROM jobs WHERE id=?", j)
    assert (row["status"], row["erp_email"], row["erp_name"], row["computer"], row["location"]) == \
        ("approved", "mary@x.ie", "Mary", "PC-A", "Dublin")


def test_two_people_on_one_computer(world):
    a, b = world.pc("10.0.0.1", "PC", "mary"), world.pc("10.0.0.1", "PC", "john")
    j = world.job("10.0.0.1", "OFFICE\\John")
    assert ids(a) == [] and ids(b) == [j]
    unknown = world.job("10.0.0.1", "someone")
    assert unknown not in ids(a) + ids(b)


def test_wrong_password_and_erp_down_never_release(world):
    a = world.pc("10.0.0.1", "PC")
    j = world.job("10.0.0.1")
    world.erp["body"] = {"success": False}
    assert a.post("/api/agent/approve", json=sign([j])).status_code == 401
    world.erp["code"] = 500
    assert a.post("/api/agent/approve", json=sign([j])).status_code == 503
    assert world.status(j) == "pending" and not world.sp.released


def test_lockout_even_with_right_password(world):
    a = world.pc("10.0.0.1", "PC")
    j = world.job("10.0.0.1")
    world.erp["body"] = {"success": False}
    for _ in range(5):
        a.post("/api/agent/approve", json=sign([j]))
    world.erp["body"] = {"success": True}
    calls = world.erp["calls"]
    assert a.post("/api/agent/approve", json=sign([j])).status_code == 429
    assert world.erp["calls"] == calls


def test_expired_while_erp_was_answering(world):
    a = world.pc("10.0.0.1", "PC")
    j = world.job("10.0.0.1")
    world.erp["delay"] = 0.3
    threading.Timer(0.1, lambda: world.sp.close({"id": j}, "expired", "")).start()
    world.sp.cancel = lambda job: None
    assert a.post("/api/agent/approve", json=sign([j])).status_code == 409
    assert world.status(j) == "expired" and not world.sp.released


def test_password_is_not_stored(world):
    a = world.pc("10.0.0.1", "PC")
    a.post("/api/agent/approve", json=sign([world.job("10.0.0.1")]))
    assert b"S3cret-pw" in world.erp["got"]
    folder = Path(world.db.path).parent
    assert not any(b"S3cret-pw" in f.read_bytes() for f in folder.iterdir() if f.is_file())


def test_enroll_needs_key_and_api_needs_token(world):
    c = TestClient(world.app)
    assert c.post("/api/agent/enroll", json={"key": "no", "hostname": "x", "os_user": "x"}).status_code == 403
    assert c.get("/api/agent/jobs").status_code == 401


def stay(world, pc, ip="10.0.0.1"):
    r = pc.post("/api/agent/approve", json={**sign([world.job(ip)]), "stay": True})
    return r.json()["session"]


def again(pc, session, job):
    return pc.post("/api/agent/approve-again", json={"session": session, "job_ids": [job]}).status_code


def test_print_and_sign_out_gives_no_session(world):
    pc = world.pc("10.0.0.1", "PC")
    assert "session" not in pc.post("/api/agent/approve", json=sign([world.job("10.0.0.1")])).json()


def test_staying_signed_in(world):
    pc = world.pc("10.0.0.1", "PC")
    session, calls, job = stay(world, pc), world.erp["calls"], world.job("10.0.0.1")
    assert again(pc, session, job) == 200 and world.erp["calls"] == calls
    row = world.db.one("SELECT * FROM jobs WHERE id=?", job)
    assert (row["erp_email"], row["verified_by"]) == ("mary@x.ie", "session")
    assert world.db.one("SELECT * FROM documents WHERE job_id=?", job)
    pc.post("/api/agent/sign-out", json={"session": session})
    job = world.job("10.0.0.1")
    assert again(pc, session, job) == 403 and world.status(job) == "pending"


def test_session_only_works_on_its_own_computer(world):
    a, b = world.pc("10.0.0.1", "A"), world.pc("10.0.0.2", "B")
    session, job = stay(world, a), world.job("10.0.0.2")
    assert again(b, session, job) == 403 and world.status(job) == "pending"
    assert again(b, "made-up", job) == 403


def test_session_ends_when_idle_and_checking_does_not_extend_it(world):
    pc = world.pc("10.0.0.1", "PC")
    session = stay(world, pc)
    state = next(iter(world.app.state.ctx.print_sessions.values()))
    before = state["idle_until"]
    assert pc.get("/api/agent/jobs", headers={"X-Print-Session": session}).json()["signed_in"] is True
    assert state["idle_until"] == before
    state["idle_until"] = 0
    assert pc.get("/api/agent/jobs", headers={"X-Print-Session": session}).json()["signed_in"] is False
    assert again(pc, session, world.job("10.0.0.1")) == 403


def test_session_has_a_longest_life_and_can_be_switched_off(world):
    pc = world.pc("10.0.0.1", "PC")
    session = stay(world, pc)
    next(iter(world.app.state.ctx.print_sessions.values()))["ends"] = 0
    assert again(pc, session, world.job("10.0.0.1")) == 403
    world.app.state.ctx.settings.set("stay_minutes", 0)
    assert stay(world, pc) == ""
