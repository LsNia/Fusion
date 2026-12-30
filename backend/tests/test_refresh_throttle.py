"""Anonymous refresh probes must not consume the shared peer's token-attempt budget."""

import httpx
import pytest
from app import security
from app.auth import REFRESH
from app.db import Base, get_db, make_engine
from app.main import app
from sqlalchemy.orm import sessionmaker

ORIGIN = "https://compendium.example"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_no_cookie_refresh_does_not_starve_valid_sessions(tmp_path, monkeypatch):
    engine = make_engine(f"sqlite:///{(tmp_path / 'refresh_throttle.db').as_posix()}")
    try:
        Base.metadata.create_all(engine)
        sessions = sessionmaker(bind=engine, expire_on_commit=False)

        def test_db():
            with sessions() as db:
                yield db

        now = [1234.0]
        monkeypatch.setitem(app.dependency_overrides, get_db, test_db)
        monkeypatch.setattr(security, "limiter", security.RateLimiter())
        monkeypatch.setattr(security, "monotonic", lambda: now[0])
        monkeypatch.setattr(security, "COOKIE_SECURE", True)
        monkeypatch.setattr(security, "ALLOWED_ORIGINS", {ORIGIN})

        def browser():
            # Two independent browsers reached through the same reverse proxy.
            return httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app, client=("127.0.0.1", 1234)),
                base_url=ORIGIN + "/api/",
                headers={"X-Velvet": "1", "Origin": ORIGIN},
            )

        async with browser() as guest, browser() as signed_in:
            registered = await signed_in.post("auth/register", json={
                "email": "alice@example.com",
                "password": "test-password-123",
                "display_name": "Alice",
            })
            assert registered.status_code == 201
            # The origin check still precedes refresh, including cookie-free requests.
            rejected = await guest.post("auth/refresh", headers={"Origin": "https://other.invalid"})
            assert rejected.status_code == 403
            for _ in range(65):
                result = await guest.post("auth/refresh")
                assert result.status_code == 401
                assert "set-cookie" not in result.headers

            result = await signed_in.post("auth/refresh")
            assert result.status_code == 200 and result.json() == registered.json()

            # Invalid values (including an explicitly empty cookie) still use the
            # original 60/minute quota; an absent cookie alone is exempt.
            for _ in range(58):
                result = await guest.post("auth/refresh", headers={"Cookie": f"{REFRESH}=not-issued"})
                assert result.status_code == 401
            blank = await guest.post("auth/refresh", headers={"Cookie": f"{REFRESH}="})
            assert blank.status_code == 401
            denied = await guest.post("auth/refresh", headers={"Cookie": f"{REFRESH}=not-issued"})
            assert denied.status_code == 429 and denied.headers["retry-after"] == "60"
            cookies = dict(signed_in.cookies)
            denied = await signed_in.post("auth/refresh")
            assert denied.status_code == 429 and denied.headers["retry-after"] == "60"
            assert dict(signed_in.cookies) == cookies
            assert (await guest.post("auth/refresh")).status_code == 401
            now[0] += 61
            assert (await signed_in.post("auth/refresh")).status_code == 200
    finally:
        engine.dispose()
