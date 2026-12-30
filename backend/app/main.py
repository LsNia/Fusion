"""Run from backend with python -m uvicorn app.main:app."""

import logging
from typing import Annotated

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from . import auth, build_routes, catalog, demo, records, strikers_routes, smt3_routes, smt4_routes, smt4a_routes, smt5_routes, smt5v_routes
from .request_security import BodyLimitMiddleware, ProductionBoundaryMiddleware
from .settings import settings
from .db import get_db

_logger = logging.getLogger(__name__)
app = FastAPI(
    title="Velvet Compendium", version="1.0",
    docs_url=None if settings.production else "/docs",
    redoc_url=None if settings.production else "/redoc",
    openapi_url=None if settings.production else "/openapi.json",
)
app.add_middleware(BodyLimitMiddleware)
if settings.production:
    app.add_middleware(ProductionBoundaryMiddleware, authorities=settings.allowed_authorities)
app.include_router(catalog.router, prefix="/api")
app.include_router(build_routes.router, prefix="/api")
app.include_router(strikers_routes.router, prefix="/api")
app.include_router(smt3_routes.router, prefix="/api")
app.include_router(smt4_routes.router, prefix="/api")
app.include_router(smt4a_routes.router, prefix="/api")
app.include_router(smt5_routes.router, prefix="/api")
app.include_router(smt5v_routes.router, prefix="/api")
app.include_router(demo.router, prefix="/api")
app.include_router(auth.router, prefix="/api")
app.include_router(records.router, prefix="/api")


@app.get("/api/health")
def health(db: Annotated[Session, Depends(get_db)]):
    db.execute(text("SELECT 1"))
    return {"status": "ok"}


@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, exc: RequestValidationError):
    # FastAPI's default representation includes the original input, even for secrets.
    hints = {
        "email": "Enter a valid email address.",
        "password": "Use a password with 10 to 128 characters.",
        "display_name": "Use a display name with 1 to 50 characters.",
        "preferences": "Check the profile settings.",
        "payload": "Check the saved record data.",
        "title": "Use a title of up to 100 characters.",
    }
    location = exc.errors()[0].get("loc", ())
    field = location[1] if len(location) > 1 else None
    return JSONResponse(
        status_code=422, content={"detail": hints.get(field, "Invalid request data.")}
    )


@app.middleware("http")
async def privacy_headers(request: Request, call_next):
    try:
        response = await call_next(request)
    except Exception as error:
        # Unexpected exceptions can contain SQL driver details or request
        # data. Do not log the exception string, traceback, URL or body.
        _logger.error("An API request failed unexpectedly (%s).", type(error).__name__)
        response = JSONResponse({"detail": "An unexpected error occurred."}, status_code=500,
                                headers={"Cache-Control": "no-store"})
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    if settings.production:
        response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if request.scope.get("scheme") == "https":
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
    if (request.url.path.startswith(("/api/auth", "/api/me", "/api/records"))
            or request.url.path.startswith(("/api/games/smt3/advanced/", "/api/games/smt4/advanced/", "/api/games/smt4a/advanced/","/api/games/smt5/advanced/","/api/games/smt5v/advanced/"))
            or request.url.path.startswith("/api/games/") and request.url.path.endswith(("/optimize-build", "/summoning-plan", "/spell-fuse", "/strikers-fuse", "/strikers-plan"))):
        response.headers["Cache-Control"] = "no-store"
    return response
