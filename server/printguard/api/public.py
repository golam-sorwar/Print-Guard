"""Pages that need no sign-in: the web page files, app downloads and the health check."""
from pathlib import Path

from fastapi import APIRouter, HTTPException, Response
from fastapi.responses import FileResponse

WEB = Path(__file__).parent.parent / "web"
PAGES = {"": "index.html", "install": "install.html"}
ASSETS = {"app.js", "install.js", "style.css"}
SYSTEMS = {".exe": "windows", ".pkg": "mac"}


def build(ctx):
    router = APIRouter()

    def apps():
        folder = Path(ctx.cfg.apps_dir)
        return {f.name: f for f in sorted(folder.iterdir()) if f.suffix in SYSTEMS} if folder.is_dir() else {}

    @router.get("/healthz")
    def health(response: Response):
        """For monitoring tools: 200 when printing works, 503 when it needs attention."""
        state = {"print_system": ctx.spooler.healthy, "storage": not ctx.archive.low_space()}
        response.status_code = 200 if all(state.values()) else 503
        return state

    @router.get("/api/downloads")
    def downloads():
        return {"files": [{"name": n, "system": SYSTEMS[f.suffix], "mb": round(f.stat().st_size / 1e6)}
                          for n, f in apps().items()]}

    @router.get("/downloads/{name}")
    def download(name: str):
        file = apps().get(name)
        if not file:
            raise HTTPException(404, "This file is not available.")
        return FileResponse(file, media_type="application/octet-stream", filename=name)

    @router.get("/{name}")
    def page(name: str = ""):
        if name in PAGES:
            return FileResponse(WEB / PAGES[name])
        if name in ASSETS:
            return FileResponse(WEB / name)
        raise HTTPException(404)

    router.add_api_route("/", page, methods=["GET"])
    return router
