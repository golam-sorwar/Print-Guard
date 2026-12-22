"""Settings an administrator can change on the web page, and the built-in admin account.

Stored in the database and used in place of the matching values in config.toml.
"""
import dataclasses
import hashlib
import hmac
import json
import secrets
from urllib.parse import urlsplit

LOCAL_ADMIN = "admin"
ERP_FIELDS = ("url", "email_field", "password_field", "success_field", "success_value",
              "success_by_status_only", "name_field")
STAY_MINUTES = 15
_SCRYPT = {"n": 2 ** 15, "r": 8, "p": 1, "maxmem": 1 << 26}


class Settings:
    def __init__(self, db, cfg):
        self.db, self.cfg = db, cfg

    def get(self, name, default=None):
        row = self.db.one("SELECT value FROM settings WHERE name=?", name)
        return json.loads(row["value"]) if row else default

    def set(self, name, value):
        self.db.run("INSERT INTO settings (name, value) VALUES (?,?) ON CONFLICT (name) DO UPDATE SET value=excluded.value",
                    name, json.dumps(value))

    # --- verify link ---------------------------------------------------------------
    def erp(self, changes=None):
        """The ERP settings in force, or what they would be with `changes`. ValueError if unsafe."""
        values = {**(self.get("erp") or {}), **(changes or {})}
        base = self.cfg.erp
        if values.get("url") and urlsplit(values["url"]).hostname != urlsplit(base.url).hostname:
            # Fixed headers in config.toml may hold an API key: never send it to another server.
            values["headers"] = {}
        if "success_value" not in values and "success_field" in values:
            base = dataclasses.replace(base, success_value=type(base).__dataclass_fields__["success_value"].default)
        return dataclasses.replace(base, **values)

    def save_erp(self, changes):
        self.erp(changes)                      # refuse unsafe values before saving
        self.set("erp", changes)

    @property
    def stay_minutes(self):
        return self.get("stay_minutes", STAY_MINUTES)

    # --- built-in admin --------------------------------------------------------------
    def set_admin_password(self, password):
        salt = secrets.token_bytes(16)
        self.set("admin_password", [salt.hex(), hashlib.scrypt(password.encode(), salt=salt, **_SCRYPT).hex()])

    def admin_password_ok(self, password):
        stored = self.get("admin_password")
        if not stored:
            return False
        salt, want = stored
        got = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), **_SCRYPT).hex()
        return hmac.compare_digest(got, want)
