"""Print history, export and stored documents. For administrators only."""
import csv
import io
import re
import tempfile
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import StreamingResponse

from ..archive import ArchiveError
from .models import Hold, Reason

PAGE_SIZE = 50
SEARCHED = ("document", "erp_email", "erp_name", "computer", "location", "origin_ip", "printer",
            "printer_group", "printer_ip", "os_user")
EXPORTED = ["id", "submitted_at", "status", "reason", "erp_email", "erp_name", "document", "pages", "copies",
            "total_pages", "sides", "color", "paper", "size_kb", "printer", "printer_group", "printer_ip",
            "computer", "location", "origin_ip", "os", "os_user", "verified_by", "decided_at", "finished_at", "on_hold"]


def job_filter(q="", status="", printer="", date_from="", date_to="", on_hold: bool = False):
    where, args = ["1=1"], []
    if q:
        where.append("(" + " OR ".join(f"{c} LIKE ? ESCAPE '\\'" for c in SEARCHED) + ")")
        safe = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        args += [f"%{safe}%"] * len(SEARCHED)
    for column, value in (("status", status), ("printer", printer)):
        if value:
            where.append(f"{column} = ?")
            args.append(value)
    if on_hold:
        where.append("on_hold = 1")
    try:      # dates are calendar days in the server's time zone
        if date_from:
            where.append("submitted_ts >= ?")
            args.append(datetime.strptime(date_from, "%Y-%m-%d").timestamp())
        if date_to:
            where.append("submitted_ts < ?")
            args.append(datetime.strptime(date_to + " 23:59:59", "%Y-%m-%d %H:%M:%S").timestamp() + 1)
    except ValueError:
        raise HTTPException(400, "Dates must look like 2026-01-31.")
    used = {"search": q, "status": status, "printer": printer, "from": date_from, "to": date_to}
    return " AND ".join(where), args, ", ".join(f"{k}: {v}" for k, v in used.items() if v)


def csv_cell(value):
    # Document names come from anyone: stop Excel running them as formulas.
    value = "" if value is None else str(value)
    return "'" + value if value[:1] in ("=", "+", "-", "@", "\t", "\r") else value


def build(ctx):
    router = APIRouter(prefix="/api/admin")
    db = ctx.db

    @router.get("/jobs")
    def jobs(page: int = 1, f=Depends(job_filter), _=Depends(ctx.admin)):
        where, args, _used = f
        totals = db.one(f"""SELECT count(*) count,
            coalesce(sum(CASE WHEN status='printed' THEN 1 END), 0) printed,
            coalesce(sum(CASE WHEN status='printed' THEN total_pages END), 0) pages,
            coalesce(sum(status IN ('denied','expired')), 0) blocked FROM jobs WHERE {where}""", *args)
        rows = db.all(f"""SELECT *, (SELECT count(*) FROM documents d WHERE d.job_id = jobs.id AND deleted_at = '') stored
                          FROM jobs WHERE {where} ORDER BY id DESC LIMIT ? OFFSET ?""",
                      *args, PAGE_SIZE, (max(page, 1) - 1) * PAGE_SIZE)
        by_printer = db.all(f"""SELECT printer, max(printer_group) printer_group, max(printer_ip) printer_ip,
            count(*) documents, coalesce(sum(total_pages), 0) pages, count(DISTINCT erp_email) people
            FROM jobs WHERE {where} AND status='printed' GROUP BY printer ORDER BY pages DESC, printer""", *args)
        names = [r["printer"] for r in db.all("SELECT DISTINCT printer FROM jobs ORDER BY printer")]
        return {"rows": rows, "page_size": PAGE_SIZE, "by_printer": by_printer, "printer_names": names, **totals}

    @router.get("/jobs.csv")
    def export(f=Depends(job_filter), who=Depends(ctx.admin)):
        where, args, used = f
        ctx.audit(who, "history exported", detail=used or "everything")

        def cell(row, column):
            value = row[column]
            if column.endswith("_at") and value:
                value = datetime.fromisoformat(value).astimezone().strftime("%Y-%m-%d %H:%M:%S")
            return csv_cell(value)

        def stream():
            buf = io.StringIO()
            writer = csv.writer(buf)
            writer.writerow(EXPORTED)
            with db.connect() as c:
                for row in c.execute(f"SELECT * FROM jobs WHERE {where} ORDER BY id DESC", args):
                    writer.writerow([cell(row, x) for x in EXPORTED])
                    if buf.tell() > 65536:
                        yield buf.getvalue()
                        buf.seek(0)
                        buf.truncate()
            yield buf.getvalue()
        return StreamingResponse(stream(), media_type="text/csv; charset=utf-8",
                                 headers={"Content-Disposition": "attachment; filename=print-history.csv"})

    def job_or_404(job_id):
        job = db.one("SELECT * FROM jobs WHERE id=?", job_id)
        if not job:
            raise HTTPException(404, "This print record no longer exists.")
        return job

    @router.get("/jobs/{job_id}/documents")
    def documents(job_id: int, _=Depends(ctx.viewer)):
        job_or_404(job_id)
        return {"documents": db.all("SELECT id, part, kind, size, sha256, deleted_at FROM documents WHERE job_id=? ORDER BY part", job_id)}

    @router.post("/documents/{doc_id}/open")
    def open_document(doc_id: int, body: Reason, original: bool = False, who=Depends(ctx.viewer)):
        doc = db.one("SELECT * FROM documents WHERE id=? AND deleted_at=''", doc_id)
        if not doc:
            raise HTTPException(404, "The stored copy has been deleted.")
        job = job_or_404(doc["job_id"])
        # Logged before the content leaves the server, so there is no unlogged way to read it.
        ctx.audit(who, "document opened", f"record {job['id']}", f"{job['document']}. Reason: {body.reason}")
        with tempfile.TemporaryDirectory() as folder:
            try:
                if original:
                    path, ext = Path(folder) / "original", doc["kind"]
                    ctx.archive.extract(doc, path)
                else:
                    path, ext = ctx.archive.readable(doc, folder)
            except ArchiveError as e:
                raise HTTPException(500, str(e))
            content = path.read_bytes()
        name = re.sub(r"[^A-Za-z0-9]+", "-", job["document"]).strip("-")[:60] or "document"
        return Response(content, media_type="application/octet-stream", headers={
            "Content-Disposition": f'attachment; filename="{job["id"]}-{doc["part"]}-{name}.{ext}"'})

    @router.post("/jobs/{job_id}/hold")
    def hold(job_id: int, body: Hold, who=Depends(ctx.viewer)):
        job = job_or_404(job_id)
        db.run("UPDATE jobs SET on_hold=? WHERE id=?", int(body.on_hold), job_id)
        ctx.audit(who, "kept for investigation" if body.on_hold else "investigation hold removed",
                  f"record {job_id}", f"{job['document']}. Reason: {body.reason}")
        return {}

    return router
