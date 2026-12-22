"""Reads page images sent by driverless printing (PWG raster and Apple raster / URF).

Used to count pages and to make a readable PDF of an archived document.
The input comes from staff computers, so every size is checked before it is used.
"""
import struct
import time

MAX_SIDE = 30000
VIEW_DPI = 150


class RasterError(ValueError):
    pass


def _exact(f, n):
    data = f.read(n)
    if len(data) != n:
        raise RasterError("file ends early")
    return data


def _unpack(f, height, line_bytes, pixel_bytes, blank, keep):
    """Undo the line-repeat and run-length packing. Returns the page bytes if keep."""
    out, done = [], 0
    while done < height:
        repeat = _exact(f, 1)[0] + 1
        parts, have = [], 0
        while have < line_bytes:
            code = _exact(f, 1)[0]
            if code == 128:                                  # rest of the line is blank
                part = blank * (line_bytes - have)
            elif code < 128:
                part = _exact(f, pixel_bytes) * (code + 1)
            else:
                part = _exact(f, pixel_bytes * (257 - code))
            have += len(part)
            if keep:
                parts.append(part)
        if have != line_bytes:
            raise RasterError("damaged line")
        repeat = min(repeat, height - done)
        done += repeat
        if keep:
            out.append(b"".join(parts) * repeat)
    return b"".join(out)


def read_pages(f, keep=True):
    """Yield (mode, width, height, dpi, bytes) per page; mode is a Pillow image mode."""
    magic = _exact(f, 4)
    if magic == b"RaS2":
        while header := f.read(1796):
            if len(header) != 1796:
                raise RasterError("file ends early")
            dpi = struct.unpack_from(">I", header, 276)[0]
            width, height = struct.unpack_from(">2I", header, 372)
            bits, line_bytes, _order, space = struct.unpack_from(">4I", header, 388)
            mode = {(1, 3): "1", (8, 3): "K", (8, 0): "L", (8, 18): "L", (24, 1): "RGB", (24, 19): "RGB",
                    (24, 20): "RGB", (32, 6): "CMYK"}.get((bits, space))
            yield _page(f, mode, width, height, dpi, bits, line_bytes, keep)
    elif magic == b"UNIR" and _exact(f, 4) == b"AST\0":
        _exact(f, 4)
        while header := f.read(32):
            if len(header) != 32:
                raise RasterError("file ends early")
            bits, space = header[0], header[1]
            width, height, dpi = struct.unpack_from(">3I", header, 12)
            mode = {(8, 0): "L", (8, 4): "L", (24, 1): "RGB", (24, 3): "RGB", (32, 6): "CMYK"}.get((bits, space))
            yield _page(f, mode, width, height, dpi, bits, (width * bits + 7) // 8, keep)
    else:
        raise RasterError("not a raster file")


def _page(f, mode, width, height, dpi, bits, line_bytes, keep):
    if not (0 < width <= MAX_SIDE and 0 < height <= MAX_SIDE and 0 < line_bytes <= MAX_SIDE * 8 and 0 < bits <= 64):
        raise RasterError("impossible page size")
    if keep and (mode is None or line_bytes != (width * bits + 7) // 8):
        raise RasterError("unsupported colour format")
    data = _unpack(f, height, line_bytes, max(1, bits // 8),
                   b"\0" if mode in ("K", "1", "CMYK") else b"\xff", keep)
    return mode, width, height, dpi or 300, data


def count_pages(path, seconds=5):
    """Number of pages, or None if the file is damaged or too slow to read through."""
    limit, n = time.monotonic() + seconds, 0
    with open(path, "rb") as f:
        for _ in read_pages(f, keep=False):
            n += 1
            if time.monotonic() > limit:
                return None
    return n or None


def to_pdf(src, dst):
    """Write a PDF copy at screen resolution."""
    from PIL import Image, ImageOps
    images = []
    with open(src, "rb") as f:
        for mode, width, height, dpi, data in read_pages(f):
            img = Image.frombytes("L" if mode == "K" else mode, (width, height), data)
            if mode in ("K", "1"):                            # 1 means ink, so flip it
                img = ImageOps.invert(img.convert("L"))
            img = img.convert("L" if img.mode == "L" else "RGB")
            if dpi > VIEW_DPI:
                scale = VIEW_DPI / dpi
                img = img.resize((max(1, round(width * scale)), max(1, round(height * scale))))
            images.append(img)
    if not images:
        raise RasterError("no pages")
    images[0].save(dst, "PDF", resolution=min(dpi, VIEW_DPI), save_all=True, append_images=images[1:])
