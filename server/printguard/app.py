"""Builds the Print Guard web service from its parts."""
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI

from .api import agent, history, public, system
from .context import Context


def create_app(cfg, spooler=None, start_spooler=True):
    ctx = Context(cfg, spooler)

    @asynccontextmanager
    async def lifespan(_):
        if start_spooler:
            threading.Thread(target=ctx.spooler.run, daemon=True).start()
        yield
        ctx.spooler.stop.set()

    app = FastAPI(title="Print Guard", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.ctx = ctx

    @app.middleware("http")
    async def headers(request, call_next):
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "no-store"
        return response

    for part in (agent, history, system, public):      # public last: it matches any single name
        app.include_router(part.build(ctx))
    return app
