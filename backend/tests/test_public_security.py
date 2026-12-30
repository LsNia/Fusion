"""Public-source release security tests; never require a real data or user DB."""
import asyncio
import logging
import os
import subprocess
import sys
from pathlib import Path

import pytest
from app import security
from app.db import get_db
from app.main import app
from app.request_security import BodyLimitMiddleware, MAX_REQUEST_BODY_BYTES, ProductionBoundaryMiddleware
from app.settings import DEFAULT_ORIGINS, load_settings
from fastapi.testclient import TestClient


PRODUCTION = {
    "APP_ENV": "production",
    "COOKIE_SECURE": "true",
    "ALLOWED_ORIGINS": "https://compendium.example",
    "DATABASE_URL": "postgresql+psycopg://fixture:synthetic-password@db.invalid/fixture",
}


def test_development_default_and_production_requirements():
    development = load_settings({})
    assert not development.production and not development.cookie_secure
    assert development.database_url == "sqlite:///./velvet.db"
    assert development.allowed_origins == frozenset(DEFAULT_ORIGINS.split(","))
    production = load_settings(PRODUCTION)
    assert production.production and production.cookie_secure
    assert production.allowed_authorities == {"compendium.example"}
    assert "synthetic-password" not in repr(production)
    multiple = load_settings({**PRODUCTION, "ALLOWED_ORIGINS": "https://one.example, https://two.example:8443,https://[::1]:8443"})
    assert multiple.allowed_authorities == {"one.example", "two.example:8443", "[::1]:8443"}


@pytest.mark.parametrize("changes", [
    {"APP_ENV": "prod"}, {"COOKIE_SECURE": "false"}, {"COOKIE_SECURE": "invalid"},
    {"ALLOWED_ORIGINS": ""}, {"ALLOWED_ORIGINS": "*"},
    {"ALLOWED_ORIGINS": "http://compendium.example"},
    {"ALLOWED_ORIGINS": "https://compendium.example/"},
    {"ALLOWED_ORIGINS": "https://compendium.example/path"},
    {"ALLOWED_ORIGINS": "https://compendium.example?query=1"},
    {"ALLOWED_ORIGINS": "https://compendium.example#fragment"},
    {"ALLOWED_ORIGINS": "https://*.example"},
    {"ALLOWED_ORIGINS": "https://user:sentinel-secret@compendium.example"},
    {"ALLOWED_ORIGINS": "https://COMPENDIUM.example"},
    {"ALLOWED_ORIGINS": "https://compendium.example:443"},
    {"ALLOWED_ORIGINS": "https://bad-.example"},
    {"ALLOWED_ORIGINS": "https://compendium.example:0"},
    {"DATABASE_URL": ""}, {"DATABASE_URL": "sqlite:///unsafe.db"},
    {"DATABASE_URL": "postgresql://fixture@db.invalid/fixture"},
    {"DATABASE_URL": "postgresql://fixture:synthetic-password@/fixture"},
    {"DATABASE_URL": "not-a-url-with-sentinel-secret"},
])
def test_bad_production_settings_fail_closed_without_values(changes):
    with pytest.raises(RuntimeError) as denied:
        load_settings({**PRODUCTION, **changes})
    assert "sentinel-secret" not in str(denied.value)
    assert "synthetic-password" not in str(denied.value)


@pytest.mark.parametrize("missing", ["COOKIE_SECURE", "ALLOWED_ORIGINS", "DATABASE_URL"])
def test_missing_production_configuration_rejected(missing):
    with pytest.raises(RuntimeError):
        load_settings({name: value for name, value in PRODUCTION.items() if name != missing})


def run_asgi(middleware_class, kwargs, *, chunks, headers=(), scheme="http"):
    calls, messages, reads = [], [], []
    incoming = iter(chunks)

    async def receive():
        reads.append(True)
        return next(incoming, {"type": "http.disconnect"})

    async def send(message):
        messages.append(message)

    async def endpoint(scope, recv, out):
        calls.append(True)
        message = await recv()
        calls.append(message.get("body", b""))
        assert not message.get("more_body", False)
        await out({"type": "http.response.start", "status": 200, "headers": []})
        await out({"type": "http.response.body", "body": b"ok"})

    scope = {"type": "http", "method": "POST", "scheme": scheme, "path": "/api/demo",
             "headers": list(headers)}
    asyncio.run(middleware_class(endpoint, **kwargs)(scope, receive, send))
    status = next((message["status"] for message in messages if message["type"] == "http.response.start"), None)
    return status, calls, reads


def chunk(body, more=False):
    return {"type": "http.request", "body": body, "more_body": more}


def test_body_limit_counts_actual_stream_chunks_before_route():
    status, calls, reads = run_asgi(BodyLimitMiddleware, {"maximum": 8},
                                    chunks=[chunk(b"1234", True), chunk(b"5678")])
    assert status == 200 and calls == [True, b"12345678"] and len(reads) == 2
    status, calls, reads = run_asgi(BodyLimitMiddleware, {"maximum": 8},
                                    chunks=[chunk(b"1234", True), chunk(b"56789")])
    assert status == 413 and not calls and len(reads) == 2
    status, calls, reads = run_asgi(BodyLimitMiddleware, {"maximum": 8},
                                    chunks=[chunk(b"")], headers=[(b"content-length", b"100")])
    assert status == 413 and not calls and not reads
    for headers in ([ (b"content-length", b"1"), (b"content-length", b"2") ],
                    [ (b"content-length", b"not-a-number") ],
                    [ (b"content-length", b"2") ]):
        status, calls, _ = run_asgi(BodyLimitMiddleware, {"maximum": 8},
                                    chunks=[chunk(b"1")], headers=headers)
        assert status == 400 and not calls


def test_production_boundary_does_not_trust_raw_forwarded_headers():
    authorities = frozenset({"compendium.example"})
    status, calls, _ = run_asgi(ProductionBoundaryMiddleware, {"authorities": authorities},
                                chunks=[chunk(b"")], headers=[(b"host", b"compendium.example"),
                                                               (b"x-forwarded-proto", b"https")])
    assert status == 400 and not calls
    for headers in ([(b"host", b"other.example")],
                    [(b"host", b"compendium.example"), (b"host", b"other.example")]):
        status, calls, _ = run_asgi(ProductionBoundaryMiddleware, {"authorities": authorities},
                                    chunks=[chunk(b"")], headers=headers, scheme="https")
        assert status == 400 and not calls
    status, calls, _ = run_asgi(ProductionBoundaryMiddleware, {"authorities": authorities},
                                chunks=[chunk(b"")], headers=[(b"host", b"compendium.example")],
                                scheme="https")
    assert status == 200 and calls


def test_actual_api_rejects_oversized_body_before_db(monkeypatch):
    accessed = []
    def unexpected_db():
        accessed.append(True)
        raise AssertionError("Oversized body reached a database dependency.")
    monkeypatch.setitem(app.dependency_overrides, get_db, unexpected_db)
    with TestClient(app) as client:
        response = client.post("/api/auth/register", content=b"a" * (MAX_REQUEST_BODY_BYTES + 1),
                               headers={"X-Velvet": "1", "Content-Type": "application/json"})
    assert response.status_code == 413 and response.json() == {"detail": "Request body is too large."}
    assert response.headers["Cache-Control"] == "no-store" and not accessed
    assert response.headers["X-Content-Type-Options"] == "nosniff"


def test_unexpected_error_does_not_echo_or_log_driver_details(monkeypatch, caplog):
    def failed_db():
        raise RuntimeError("sentinel-private-database-value")
    monkeypatch.setitem(app.dependency_overrides, get_db, failed_db)
    with caplog.at_level(logging.ERROR), TestClient(app) as client:
        response = client.get("/api/health")
    assert response.status_code == 500 and response.json() == {"detail": "An unexpected error occurred."}
    assert response.headers["Cache-Control"] == "no-store"
    assert "sentinel-private-database-value" not in caplog.text
    assert "RuntimeError" in caplog.text


def test_password_verification_damaged_hash_fails_closed():
    correct = security.hash_password("synthetic-test-password")
    assert security.verify_password(correct, "synthetic-test-password")
    assert not security.verify_password(correct, "incorrect-test-password")
    assert not security.verify_password(None, "synthetic-test-password")
    assert not security.verify_password("not-a-valid-argon2-hash", "synthetic-test-password")


def test_actual_production_startup_headers_and_disabled_docs():
    # Explicit fixture URL creates no connection; /api/demo and missing
    # paths are database-independent. Disable all local dotenv loading.
    env = {**os.environ, **PRODUCTION, "PYTHON_DOTENV_DISABLED": "1", "PYTHONDONTWRITEBYTECODE": "1"}
    code = """
from datetime import timedelta
from fastapi import Response
from fastapi.testclient import TestClient
from app.main import app
from app import auth
with TestClient(app, base_url="https://compendium.example") as client:
    for path in ("/docs","/redoc","/openapi.json"):
        assert client.get(path).status_code == 404
    demo = client.get("/api/demo")
    assert demo.status_code == 200 and demo.json()["synthetic"] is True
    assert demo.headers["Strict-Transport-Security"] == "max-age=31536000"
    assert demo.headers["X-Frame-Options"] == "DENY"
    assert demo.headers["Referrer-Policy"] == "no-referrer"
    assert "default-src 'none'" in demo.headers["Content-Security-Policy"]
    assert client.get("/api/demo", headers={"Host":"wrong.example"}).status_code == 400
with TestClient(app, base_url="http://compendium.example") as client:
    assert client.get("/api/demo", headers={"X-Forwarded-Proto":"https"}).status_code == 400
response = Response()
auth.set_tokens(response, "synthetic-access", "synthetic-refresh", timedelta(days=1))
cookies = response.headers.getlist("set-cookie")
assert len(cookies) == 2 and all("Secure" in cookie and "HttpOnly" in cookie and "SameSite=strict" in cookie for cookie in cookies)
"""
    result = subprocess.run([sys.executable, "-B", "-c", code], cwd=Path(__file__).resolve().parents[1],
                            env=env, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, "Production fixture smoke failed."
