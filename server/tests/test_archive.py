import io
import struct
import time

import pytest
from conftest import KEY
from test_printing import sign

from printguard import pages, raster
from printguard.archive import PIECE, ArchiveError, decrypt, encrypt
from printguard.config import ArchiveConfig, Config
from printguard.db import Database

REASON = {"reason": "Incident 42"}


def printed(world, **kw):
    pc = world.pc("10.0.0.1", "PC")
    job = world.job("10.0.0.1", **kw)
    assert pc.post("/api/agent/approve", json=sign([job])).status_code == 200
    world.db.run("UPDATE jobs SET status='printed', finished_at='x' WHERE id=?", job)
    return job, world.db.one("SELECT * FROM documents WHERE job_id=?", job)


def files(world):
    return [f for f in world.archive.root.rglob("*") if f.is_file()]


@pytest.mark.parametrize("size", [0, 1, PIECE - 1, PIECE, PIECE + 1, PIECE * 2 + 5])
def test_encryption_round_trip_and_tampering(size):
    key, plain, sealed, out = b"k" * 32, b"x" * size, io.BytesIO(), io.BytesIO()
    digest, n = encrypt(key, io.BytesIO(plain), sealed)
    assert n == size
    assert decrypt(key, io.BytesIO(sealed.getvalue()), out) == digest and out.getvalue() == plain
    good = sealed.getvalue()
    for bad in (good[:-1], good[:8] + bytes([good[8] ^ 1]) + good[9:], good[:8 + PIECE + 16] if size > PIECE else good[:8]):
        with pytest.raises(ArchiveError):
            decrypt(key, io.BytesIO(bad), io.BytesIO())
    with pytest.raises(ArchiveError):
        decrypt(b"z" * 32, io.BytesIO(good), io.BytesIO())


def test_stored_encrypted_and_opened_only_by_viewers_with_a_reason(world):
    _, doc = printed(world, name="Exam results.pdf")
    assert len(files(world)) == 1 and b"SECRET" not in files(world)[0].read_bytes()
    url = f"/api/admin/documents/{doc['id']}/open"
    assert world.web("boss@x.ie").post(url, json=REASON).status_code == 403
    viewer = world.web("auditor@x.ie")
    assert viewer.post(url, json={"reason": ""}).status_code == 422
    r = viewer.post(url, json=REASON)
    assert r.content == b"%PDF-1.4 SECRET-CONTENT" and "Exam-results-pdf.pdf" in r.headers["content-disposition"]
    entry = world.db.one("SELECT * FROM audit ORDER BY id DESC LIMIT 1")
    assert (entry["actor"], entry["action"]) == ("auditor@x.ie", "document opened") and "Incident 42" in entry["detail"]


def test_documents_not_printed_are_not_stored(world):
    pc = world.pc("10.0.0.1", "PC")
    pc.post("/api/agent/cancel", json={"job_ids": [world.job("10.0.0.1")]})
    world.erp["body"] = {"success": False}
    pc.post("/api/agent/approve", json=sign([world.job("10.0.0.1")]))
    assert files(world) == []


def test_no_copy_means_no_print(world):
    pc = world.pc("10.0.0.1", "PC")
    job = world.job("10.0.0.1")
    world.cfg.archive.min_free_mb = 1 << 40
    assert pc.post("/api/agent/approve", json=sign([job])).status_code == 507
    assert world.status(job) == "pending" and not world.sp.released


def test_failed_release_leaves_no_copy(world):
    pc = world.pc("10.0.0.1", "PC")
    job = world.job("10.0.0.1")

    def broken(_):
        raise RuntimeError
    world.sp.release = broken
    assert pc.post("/api/agent/approve", json=sign([job])).status_code == 409
    assert files(world) == [] and world.status(job) == "pending"
    assert world.db.all("SELECT * FROM documents") == []


def test_changed_file_is_refused(world):
    _, doc = printed(world)
    f = files(world)[0]
    f.write_bytes(f.read_bytes()[:-1] + b"!")
    assert world.web("auditor@x.ie").post(f"/api/admin/documents/{doc['id']}/open", json=REASON).status_code == 500
    assert [bool(problem) for _, problem in world.archive.check_all()] == [True]


def test_keep_time_and_investigation_hold(world):
    old, _ = printed(world, submitted_ts=time.time())
    held, _ = printed(world)
    recent, _ = printed(world)
    viewer = world.web("auditor@x.ie")
    assert viewer.post(f"/api/admin/jobs/{held}/hold", json={**REASON, "on_hold": True}).status_code == 200
    world.db.run("UPDATE jobs SET submitted_ts=? WHERE id IN (?,?)", time.time() - 91 * 86400, old, held)
    world.sp._cleanup()
    left = {d["job_id"] for d in world.db.all("SELECT * FROM documents WHERE deleted_at=''")}
    assert left == {held, recent} and len(files(world)) == 2
    assert world.db.one("SELECT sha256 FROM documents WHERE job_id=?", old)["sha256"]
    world.cfg.retention_days, world.sp._last_cleanup = 90, 0
    world.sp._cleanup()
    assert {j["id"] for j in world.db.all("SELECT id FROM jobs")} == {held, recent}


def test_history_can_not_be_shorter_than_copies(world):
    with pytest.raises(ValueError):
        Config(enroll_key=KEY, admins=[], erp=world.cfg.erp, retention_days=30, archive=ArchiveConfig(keep_days=90))


def test_old_database_is_upgraded(tmp_path):
    path = str(tmp_path / "old.db")
    db = Database(path)
    for col in ("printer_group", "printer_ip", "verified_by", "on_hold"):
        db.run(f"ALTER TABLE jobs DROP COLUMN {col}")
    assert Database(path).all("SELECT printer_group, printer_ip, on_hold FROM jobs") == []


# --- page images ------------------------------------------------------------------
def urf(*rows, pages=1, stated=0):
    """Pages 4 pixels wide, 2 lines high, in 8-bit grey."""
    head = bytes([8, 0, 1, 4]) + b"\0" * 8 + struct.pack(">3I", 4, 2, 100) + b"\0" * 8
    return b"UNIRAST\0" + struct.pack(">I", stated) + (head + b"".join(rows)) * pages


def test_raster_unpacking(tmp_path):
    # line 1: two of 0x10, then 0x20 0x30.  line 2: one 0x40, rest blank (white).
    data = urf(b"\0" + b"\x01\x10" + b"\xff\x20\x30", b"\0" + b"\0\x40" + b"\x80", pages=3)
    got = list(raster.read_pages(io.BytesIO(data)))
    assert len(got) == 3 and got[0][:3] == ("L", 4, 2) and got[0][4] == b"\x10\x10\x20\x30\x40\xff\xff\xff"
    f = tmp_path / "d"
    f.write_bytes(data)
    assert pages.count(f) == 3
    raster.to_pdf(f, tmp_path / "o.pdf")
    assert pages.count(tmp_path / "o.pdf") == 3
    f.write_bytes(data[:-1])
    assert pages.count(f) is None


def test_page_counts(tmp_path):
    f = tmp_path / "d"
    f.write_bytes(b"UNIRAST\0" + struct.pack(">I", 7) + b"\0" * 40)
    assert pages.count(f) == 7
    f.write_bytes(b"RaS2" + b"\0" * 452 + struct.pack(">I", 3) + b"\0" * 1400)
    assert pages.count(f) == 3
    f.write_bytes(b"%!PS-Adobe-3.0\n%%Pages: (atend)\n%%Trailer\n%%Pages: 4\n")
    assert pages.count(f) == 4
    f.write_bytes(b"%PDF-1.4 broken")
    assert pages.count(f) is None
