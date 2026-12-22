import os
import tomllib
from dataclasses import dataclass, field

_UNSET = object()


@dataclass
class ErpConfig:
    url: str
    format: str = "json"
    email_field: str = "email"
    password_field: str = "password"
    timeout_seconds: float = 8
    allow_http: bool = False
    success_field: str = ""
    success_value: object = _UNSET
    success_by_status_only: bool = False
    name_field: str = ""
    headers: dict = field(default_factory=dict)

    def __post_init__(self):
        if not self.url.startswith("https://") and not self.allow_http:
            raise ValueError("erp.url must use https:// (or set erp.allow_http = true)")
        if self.format not in ("json", "form"):
            raise ValueError('erp.format must be "json" or "form"')
        # Many systems answer a wrong password with "200 OK" and an error message, so
        # accepting any 200 has to be a deliberate choice.
        if not self.success_field and not self.success_by_status_only:
            raise ValueError("set erp.success_field, or erp.success_by_status_only = true")

    @property
    def has_success_value(self):
        return self.success_value is not _UNSET


@dataclass
class ArchiveConfig:
    enabled: bool = True
    path: str = "/var/lib/printguard/archive"
    key_file: str = "/etc/printguard/archive.key"
    keep_days: int = 90
    min_free_mb: int = 2048
    viewers: list = field(default_factory=list)
    notice: str = "A copy of this document is stored securely and may be reviewed by authorised staff."

    def __post_init__(self):
        self.viewers = [v.strip().lower() for v in self.viewers]


@dataclass
class Config:
    enroll_key: str
    erp: ErpConfig
    admins: list = field(default_factory=list)
    listen: str = "0.0.0.0"
    port: int = 8443
    public_url: str = ""
    tls_cert: str = ""
    tls_key: str = ""
    database: str = "/var/lib/printguard/printguard.db"
    approval_timeout_seconds: int = 300
    retention_days: int = 0
    apps_dir: str = "/opt/printguard/apps"
    archive: ArchiveConfig = field(default_factory=ArchiveConfig)

    def __post_init__(self):
        if len(self.enroll_key) < 16:
            raise ValueError("server.enroll_key must be a random value of 16+ characters")
        if 0 < self.retention_days < self.archive.keep_days or (self.retention_days and not self.archive.keep_days):
            raise ValueError("server.retention_days must be at least archive.keep_days")
        self.admins = [a.strip().lower() for a in self.admins]


def load(path=None):
    path = path or os.environ.get("PRINTGUARD_CONFIG", "/etc/printguard/config.toml")
    with open(path, "rb") as f:
        raw = tomllib.load(f)
    return Config(erp=ErpConfig(**raw["erp"]), archive=ArchiveConfig(**raw.get("archive", {})), **raw["server"])
