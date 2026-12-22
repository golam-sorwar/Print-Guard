"""Record of what administrators and the system did. Entries can only be added.

Each entry includes a fingerprint of the one before, so removing or editing a past entry,
even directly in the database file, breaks the chain and `printguard verify-audit` reports it.
"""
import hashlib
import json

from .db import now_iso


def _digest(prev, entry):
    fields = [entry[k] for k in ("at", "actor", "ip", "action", "target", "detail")]
    return hashlib.sha256((prev + json.dumps(fields)).encode()).hexdigest()


def add(db, actor, action, target="", detail="", ip=""):
    entry = {"at": now_iso(), "actor": actor, "ip": ip, "action": action, "target": str(target), "detail": detail}
    with db.connect() as c:
        c.execute("BEGIN IMMEDIATE")
        last = c.execute("SELECT hash FROM audit ORDER BY id DESC LIMIT 1").fetchone()
        prev = last["hash"] if last else ""
        c.execute("INSERT INTO audit (at, actor, ip, action, target, detail, hash) VALUES (?,?,?,?,?,?,?)",
                  (*entry.values(), _digest(prev, entry)))


def first_problem(db):
    """Id of the first entry that does not fit the chain, or None if all is well."""
    prev = ""
    for row in db.all("SELECT * FROM audit ORDER BY id"):
        if _digest(prev, row) != row["hash"]:
            return row["id"]
        prev = row["hash"]
    return None
