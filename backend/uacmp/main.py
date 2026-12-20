from __future__ import annotations
import logging, uuid
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from . import __version__
from .config import settings
from .db import Base, engine, session_scope
from .deps import ApiError
from .routers import alerts, auth, dashboard, gateway as gw_router, plans, providers, reports, users
from .services import scheduler
from .services.gateway import GatewayError

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("uacmp")

AUDIT_TRIGGER = """
CREATE OR REPLACE FUNCTION uacmp_audit_immutable() RETURNS trigger AS $$
BEGIN RAISE EXCEPTION 'audit_log is append-only'; END; $$ LANGUAGE plpgsql;
DROP TRIGGER IF EXISTS audit_no_change ON audit_log;
CREATE TRIGGER audit_no_change BEFORE UPDATE OR DELETE ON audit_log FOR EACH ROW EXECUTE FUNCTION uacmp_audit_immutable();
"""


def init_db() -> None:
    Base.metadata.create_all(engine)
    if engine.dialect.name == "postgresql":
        with engine.begin() as c: c.execute(text(AUDIT_TRIGGER))   # the database itself refuses edits (FR-AUD-02)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    if settings.dev_master_key: log.warning("UACMP_MASTER_KEY is not set: using a development key. Set it before storing real provider keys.")
    sch = scheduler.start()
    yield
    if sch: sch.shutdown(wait=False)


app = FastAPI(title="Unified AI API Cost Management Platform", version=__version__, lifespan=lifespan,
              docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)
app.add_middleware(CORSMiddleware, allow_origins=settings.allowed_origins,
                   allow_methods=["*"], allow_headers=["*"], expose_headers=["Retry-After"])
for r in (auth.router, users.router, providers.router, plans.router, gw_router.router, dashboard.router, reports.router, alerts.router):
    app.include_router(r)


def _err(status: int, code: str, message: str, rid: str | None = None, headers: dict | None = None):
    return JSONResponse({"error": {"code": code, "message": message, "request_id": rid or str(uuid.uuid4())}}, status_code=status, headers=headers)


@app.exception_handler(ApiError)
async def _api(_: Request, e: ApiError): return _err(e.status, e.code, e.message)


@app.exception_handler(GatewayError)
async def _gw(_: Request, e: GatewayError): return _err(e.status, e.code, e.message, e.request_id, e.headers)


@app.exception_handler(RequestValidationError)
async def _val(_: Request, e: RequestValidationError):
    first = e.errors()[0]; loc = ".".join(str(x) for x in first["loc"] if x not in ("body", "query"))
    msg = f"{loc}: {first['msg']}" if loc else first["msg"]
    return _err(400 if "/v1/gateway" in str(_.url) else 422, "invalid_request" if "/v1/gateway" in str(_.url) else "validation_error", msg)


@app.exception_handler(Exception)
async def _any(_: Request, e: Exception):
    log.exception("unhandled error"); return _err(500, "internal_error", "Something went wrong on our side. Try again.")


@app.get("/api/v1/health", tags=["Health"])
def health():
    try:
        with session_scope() as db: db.execute(text("SELECT 1"))
        return {"status": "ok", "database": "up", "version": __version__}
    except Exception:
        return JSONResponse({"status": "degraded", "database": "down"}, status_code=503)
