"""A stale tab's expected identity may constrain, but never authenticate, a session."""

import asyncio
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from app import security
from app.auth import ACCESS, REFRESH
from app.db import Base, get_db, make_engine
from app.main import app
from app.models import LoginSession
from app.seed import seed
from sqlalchemy import update
from sqlalchemy.orm import sessionmaker

ORIGIN = "https://compendium.example"
OWNER = "X-Velvet-Expected-User"
MISMATCH = "The signed-in account has changed. Reload your session before continuing."
MARK = {"game": "p5r", "entity": "Alice", "kind": "owned"}
pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def database(tmp_path, monkeypatch):
    engine = make_engine(f"sqlite:///{(tmp_path / 'precondition.db').as_posix()}")
    try:
        Base.metadata.create_all(engine)
        sessions = sessionmaker(bind=engine, expire_on_commit=False)

        def test_db():
            with sessions() as db:
                yield db

        monkeypatch.setitem(app.dependency_overrides, get_db, test_db)
        monkeypatch.setattr(security, "limiter", security.RateLimiter())
        monkeypatch.setattr(security, "COOKIE_SECURE", True)
        monkeypatch.setattr(security, "ALLOWED_ORIGINS", {ORIGIN})
        yield sessions
    finally:
        engine.dispose()


@pytest.fixture
def catalog_data(database):
    with database.begin() as db:
        seed(db)


def browser():
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url=ORIGIN + "/api/",
        headers={"X-Velvet": "1", "Origin": ORIGIN},
    )


async def register(api, name):
    result = await api.post("auth/register", json={
        "email": f"{name}@example.com",
        "password": "test-password-123",
        "display_name": name,
    })
    assert result.status_code == 201
    return result.json()


def assert_mismatch(response):
    assert response.status_code == 412
    assert response.json() == {"detail": MISMATCH}
    assert "set-cookie" not in response.headers


async def test_stale_tab_cannot_access_or_mutate_other_account(catalog_data):
    # Both tabs use the same cookie jar, but the stale tab still displays Alice.
    async with browser() as api:
        alice = await register(api, "alice")
        old_cookies = httpx.Cookies(api.cookies)
        a_headers = {OWNER: alice["id"]}
        first = await api.post("records", json=MARK, headers=a_headers)
        assert first.status_code == 201

        bob = await register(api, "bob")
        b_headers = {OWNER: bob["id"]}
        second = await api.post("records", json=MARK, headers=b_headers)
        assert second.status_code == 201
        second_path = "records/" + second.json()["id"]
        cookies = dict(api.cookies)

        for method, path, body in (
            ("GET", "me", None),
            ("GET", "records", None),
            ("PATCH", "me", {"display_name": "Stale edit"}),
            ("POST", "records", {**MARK, "kind": "favorite"}),
            ("PATCH", second_path, {"pinned": True}),
            ("DELETE", second_path, None),
            ("POST", "auth/refresh", None),
            ("POST", "auth/logout", None),
        ):
            kwargs = {"json": body} if body is not None else {}
            assert_mismatch(await api.request(method, path, headers=a_headers, **kwargs))
            assert dict(api.cookies) == cookies

        assert (await api.get("me", headers=b_headers)).json() == bob
        assert (await api.get("records", headers=b_headers)).json() == [second.json()]
        # A matching assertion is not authorization for Alice's records.
        alice_path = "records/" + first.json()["id"]
        assert (await api.patch(alice_path, json={"pinned": True}, headers=b_headers)).status_code == 404
        assert (await api.delete(alice_path, headers=b_headers)).status_code == 404

        # A stale logout with mixed valid cookies cannot revoke either account.
        async with browser() as mixed:
            result = await mixed.post("auth/logout", headers={
                **a_headers,
                "Cookie": f"{ACCESS}={api.cookies[ACCESS]}; {REFRESH}={old_cookies[REFRESH]}",
            })
            assert_mismatch(result)

        # Matching and omitted headers both preserve the existing API behavior.
        assert (await api.get("me")).json() == bob
        result = await api.patch("me", json={"display_name": "Bob updated"}, headers=b_headers)
        assert result.status_code == 200 and result.json()["display_name"] == "Bob updated"
        result = await api.patch(second_path, json={"pinned": True}, headers=b_headers)
        assert result.status_code == 200 and result.json()["pinned"]
        assert (await api.post("auth/refresh", headers=b_headers)).status_code == 200
        assert dict(api.cookies) != cookies
        assert (await api.delete(second_path, headers=b_headers)).status_code == 204
        assert (await api.post("auth/logout", headers=b_headers)).status_code == 204
        assert not api.cookies

        async with browser() as alice_tab:
            alice_tab.cookies.update(old_cookies)
            assert (await alice_tab.get("me", headers=a_headers)).json() == alice
            assert (await alice_tab.get("records", headers=a_headers)).json() == [first.json()]


async def test_expired_access_does_not_authorize_wrong_refresh_or_logout(database):
    async with browser() as api:
        alice = await register(api, "alice")
        bob = await register(api, "bob")
        a_headers = {OWNER: alice["id"]}
        b_headers = {OWNER: bob["id"]}
        cookies = dict(api.cookies)
        past = datetime.now(UTC) - timedelta(minutes=1)
        with database.begin() as db:
            db.execute(update(LoginSession).where(LoginSession.user_id == bob["id"])
                       .values(access_expires=past))

        # Expired access alone supplies no identity. A valid refresh belongs to Bob.
        assert (await api.get("me", headers=a_headers)).status_code == 401
        assert (await api.get("me", headers=b_headers)).status_code == 401
        assert_mismatch(await api.post("auth/refresh", headers=a_headers))
        assert_mismatch(await api.post("auth/logout", headers=a_headers))
        assert dict(api.cookies) == cookies

        # Bob can still rotate the intact refresh exactly once.
        async with browser() as replay:
            replay.cookies.update(api.cookies)
            result = await api.post("auth/refresh", headers=b_headers)
            assert result.status_code == 200 and result.json()["id"] == bob["id"]
            assert (await replay.post("auth/refresh", headers=b_headers)).status_code == 401
        # A matching logout must work even when only the refresh is usable.
        with database.begin() as db:
            db.execute(update(LoginSession).where(LoginSession.user_id == bob["id"])
                       .values(access_expires=past))
        assert (await api.post("auth/logout", headers=b_headers)).status_code == 204
        assert not api.cookies


async def test_unusable_session_does_not_authenticate_by_header(database):
    async with browser() as api:
        alice = await register(api, "alice")
        headers = {OWNER: alice["id"]}
        past = datetime.now(UTC) - timedelta(minutes=1)
        with database.begin() as db:
            db.execute(update(LoginSession).values(access_expires=past, refresh_expires=past))

        async def assert_unauthenticated(client):
            for method, path in (
                ("GET", "me"), ("GET", "records"), ("POST", "auth/refresh"),
                ("POST", "auth/logout"),
            ):
                response = await client.request(method, path, headers=headers)
                assert response.status_code == 401
                assert "set-cookie" not in response.headers
            assert (await client.post("records", json=MARK, headers=headers)).status_code == 401

        await assert_unauthenticated(api)
        async with browser() as anonymous:
            await assert_unauthenticated(anonymous)
            # Original unguarded logout remains idempotent.
            assert (await anonymous.post("auth/logout")).status_code == 204


async def test_guarded_refresh_is_single_use_under_concurrency(database):
    async with browser() as api:
        alice = await register(api, "alice")
        headers = {OWNER: alice["id"]}
        async with browser() as other_tab:
            other_tab.cookies.update(api.cookies)
            results = await asyncio.gather(
                api.post("auth/refresh", headers=headers),
                other_tab.post("auth/refresh", headers=headers),
            )
            assert sorted(result.status_code for result in results) == [200, 401]
