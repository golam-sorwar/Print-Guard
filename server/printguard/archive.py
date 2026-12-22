"""Encrypted copies of printed documents.

File format: 8 random bytes, then 1 MB pieces, each sealed with AES-256-GCM. The piece number
and an end marker are part of the seal, so a changed, reordered or shortened file is detected.
"""
import hashlib
import logging
import os
import secrets
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from . import pages, raster
from .db import now_iso

log = logging.getLogger("printguard.archive")
PIECE = 1 << 20
TAG = 16


class ArchiveError(Exception):
    pass


def _nonce(prefix, n):
    return prefix + n.to_bytes(4, "big")


def encrypt(key, src, dst):
    """Returns (sha256, size) of the original content."""
    box, prefix, digest, size, n = AESGCM(key), secrets.token_bytes(8), hashlib.sha256(), 0, 0
    dst.write(prefix)
    piece = src.read(PIECE)
    while True:
        following = src.read(PIECE)
        digest.update(piece)
        size += len(piece)
        dst.write(box.encrypt(_nonce(prefix, n), piece, b"last" if not following else b"more"))
        if not following:
            return digest.hexdigest(), size
        piece, n = following, n + 1


def decrypt(key, src, dst):
    box, prefix, digest, n = AESGCM(key), src.read(8), hashlib.sha256(), 0
    piece = src.read(PIECE + TAG)
    while True:
        following = src.read(PIECE + TAG)
        try:
            plain = box.decrypt(_nonce(prefix, n), piece, b"last" if not following else b"more")
        except (InvalidTag, ValueError):
            raise ArchiveError("The stored copy is damaged, was changed, or the key is wrong.")
        digest.update(plain)
        dst.write(plain)
        if not following:
            return digest.hexdigest()
        piece, n = following, n + 1


class Archive:
    def __init__(self, cfg, db, spool_dir="/var/spool/cups"):
        self.cfg, self.db, self.spool_dir = cfg, db, spool_dir
        self.root = Path(cfg.path)
        self.key = None
        if cfg.enabled:
            self.key = bytes.fromhex(Path(cfg.key_file).read_text().strip())
            if len(self.key) != 32:
                raise ValueError("archive key must be 64 hexadecimal characters")
            self.root.mkdir(parents=True, exist_ok=True, mode=0o700)

    # --- storing ---------------------------------------------------------------
    def free_mb(self):
        return shutil.disk_usage(self.root).free // (1 << 20)

    def low_space(self):
        return self.cfg.enabled and self.free_mb() < self.cfg.min_free_mb

    def store(self, job):
        """Copy a held job's documents. Returns rows for the documents table."""
        if not self.cfg.enabled:
            return []
        if self.low_space():
            raise ArchiveError("not enough disk space")
        folder = time.strftime("%Y/%m")
        (self.root / folder).mkdir(parents=True, exist_ok=True, mode=0o700)
        saved = []
        try:
            for n in range(1, job["docs_total"] + 1):
                source = f"{self.spool_dir}/d{job['cups_id']:05d}-{n:03d}"
                name = f"{folder}/{job['id']}-{n}-{secrets.token_hex(4)}.pga"
                row = {"job_id": job["id"], "part": n, "path": name, "kind": pages.kind(source), "stored_at": now_iso()}
                saved.append(row)
                with open(source, "rb") as src, open(self.root / name, "xb") as dst:
                    row["sha256"], row["size"] = encrypt(self.key, src, dst)
                    dst.flush()
                    os.fsync(dst.fileno())
        except OSError as e:
            self.discard(saved)
            raise ArchiveError(str(e))
        return saved

    def discard(self, rows):
        for row in rows:
            (self.root / row["path"]).unlink(missing_ok=True)

    # --- reading ---------------------------------------------------------------
    def extract(self, doc, dst_path):
        """Decrypt to a file and confirm it is exactly what was printed."""
        if not self.key:
            raise ArchiveError("The document archive is switched off.")
        try:
            with open(self.root / doc["path"], "rb") as src, open(dst_path, "wb") as dst:
                digest = decrypt(self.key, src, dst)
        except FileNotFoundError:
            raise ArchiveError("The stored copy is missing.")
        if digest != doc["sha256"]:
            raise ArchiveError("The stored copy does not match the record.")

    def readable(self, doc, folder):
        """Returns (path, extension): a PDF when possible, otherwise the original data."""
        original = Path(folder) / "original"
        self.extract(doc, original)
        if doc["kind"] == "pdf":
            return original, "pdf"
        pdf = Path(folder) / "copy.pdf"
        try:
            if doc["kind"] in ("pwg", "urf"):
                raster.to_pdf(original, pdf)
                return pdf, "pdf"
            if doc["kind"] == "ps":
                subprocess.run(["gs", "-q", "-dSAFER", "-dBATCH", "-dNOPAUSE", "-sDEVICE=pdfwrite",
                                f"-sOutputFile={pdf}", str(original)], check=True, timeout=60, capture_output=True)
                return pdf, "pdf"
        except (raster.RasterError, subprocess.SubprocessError, OSError) as e:
            log.warning("could not make a PDF of document %s: %s", doc["id"], type(e).__name__)
        return original, {"pwg": "pwg", "urf": "urf", "ps": "ps"}.get(doc["kind"], "bin")

    # --- housekeeping ------------------------------------------------------------
    def remove_expired(self):
        """Delete copies past their keep time, except jobs kept for an investigation."""
        if not self.cfg.keep_days:
            return 0
        limit = time.time() - self.cfg.keep_days * 86400
        old = self.db.all("""SELECT d.* FROM documents d JOIN jobs j ON j.id = d.job_id
                             WHERE j.submitted_ts < ? AND j.on_hold = 0 AND d.deleted_at = ''""", limit)
        for doc in old:
            (self.root / doc["path"]).unlink(missing_ok=True)
            self.db.run("UPDATE documents SET deleted_at=? WHERE id=?", now_iso(), doc["id"])
        return len(old)

    def check_all(self):
        """Yield (document id, problem or None) for every stored copy."""
        for doc in self.db.all("SELECT * FROM documents WHERE deleted_at = '' ORDER BY id"):
            with tempfile.TemporaryDirectory() as folder:
                try:
                    self.extract(doc, Path(folder) / "x")
                    yield doc["id"], None
                except ArchiveError as e:
                    yield doc["id"], str(e)
