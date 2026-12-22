"""Identifies a spooled document and counts its pages before it is printed."""
import re
import struct

from . import raster


def kind(path):
    with open(path, "rb") as f:
        head = f.read(8)
    for magic, name in ((b"%PDF", "pdf"), (b"UNIRAST\0", "urf"), (b"RaS2", "pwg"), (b"%!", "ps")):
        if head.startswith(magic):
            return name
    return "other"


def count(path):
    """Pages in the document, or None if that can't be worked out."""
    try:
        what = kind(path)
        if what == "pdf":
            from pypdf import PdfReader
            return len(PdfReader(path).pages) or None
        if what in ("urf", "pwg"):
            with open(path, "rb") as f:
                head = f.read(460)
            stated = struct.unpack(">I", head[8:12] if what == "urf" else head[456:460])[0]
            # Many computers send pages as they are made and leave the total at zero.
            return stated or raster.count_pages(path)
        if what == "ps":
            with open(path, "rb") as f:
                found = re.findall(rb"^%%Pages:\s*(\d+)", f.read(), re.M)
            return int(found[-1]) or None if found else None
    except Exception:                                # damaged or encrypted file
        return None
    return None
