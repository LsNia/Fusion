"""Exercise the ASGI app with separate browser cookie jars and a disposable database."""

import asyncio
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from app import security
from app.auth import ACCESS, REFRESH
from app.db import Base, get_db, make_engine
from app.main import app
from app.models import LoginSession, Record, User
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import sessionmaker

pytestmark = pytest.mark.anyio
ORIGIN = "https://compendium.example"
AUTH = {"email": "Alice@example.com", "password": "test-password-123"}
REGISTER = {**AUTH, "display_name": "Alice"}
MARK = {"game": "p5r", "entity": "Alice", "kind": "owned"}


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def database(tmp_path, monkeypatch):
    engine = make_engine(f"sqlite:///{(tmp_path / 'accounts.db').as_posix()}")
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
    engine.dispose()


@pytest.fixture
def catalog_data(database):
    from app.seed import seed

    with database() as db:
        seed(db)
        db.commit()


def browser():
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url=ORIGIN + "/api/",
        headers={"X-Velvet": "1", "Origin": ORIGIN},
    )


@pytest.fixture
async def client(database):
    async with browser() as api:
        yield api


async def register(client):
    response = await client.post("auth/register", json=REGISTER)
    assert response.status_code == 201, response.text
    return response


async def test_profile_hashes_and_session_privacy(client, database, caplog):
    assert (await client.get("health")).json() == {"status": "ok"}
    assert (await client.get("me")).status_code == 401
    result = await register(client)
    profile = result.json()
    assert set(profile) == {"id", "email", "display_name", "preferences"}
    assert profile["email"] == AUTH["email"].lower()
    assert result.headers["cache-control"] == "no-store"
    cookies = result.headers.get_list("set-cookie")
    assert len(cookies) == 2
    for cookie in cookies:
        assert all(flag in cookie for flag in ("Secure", "HttpOnly", "SameSite=strict"))
    assert any("Path=/api/auth" in cookie for cookie in cookies)
    access = client.cookies[ACCESS]
    refresh = client.cookies[REFRESH]
    with database() as db:
        user, session = db.scalar(select(User)), db.scalar(select(LoginSession))
        assert user.password_hash.startswith("$argon2id$")
        assert session.access_hash == security.digest(access)
        assert session.refresh_hash == security.digest(refresh)
    for secret in (AUTH["password"], access, refresh):
        assert secret not in result.text and secret not in caplog.text
    assert (await client.get("me")).json() == profile
    duplicate = await client.post("auth/register", json={**REGISTER, "email": profile["email"]})
    assert duplicate.status_code == 409
    wrong = await client.post("auth/login", json={**AUTH, "password": "wrong-value"})
    missing = await client.post("auth/login", json={**AUTH, "email": "unknown@example.com"})
    assert wrong.status_code == missing.status_code == 401
    assert wrong.json() == missing.json()


async def test_csrf_validation_and_safe_errors(client):
    for headers in (
        {"Origin": "https://other.example"},
        {"Origin": "null"},
        {"X-Velvet": ""},
        {"Sec-Fetch-Site": "cross-site"},
    ):
        result = await client.post("auth/register", headers=headers, json=REGISTER)
        assert result.status_code == 403
    invalid = await client.post("auth/register", json={**REGISTER, "password": "short123"})
    assert invalid.status_code == 422 and "short123" not in invalid.text
    malformed = await client.post(
        "auth/register",
        content='{"password":"secret-in-malformed-json"',
        headers={"Content-Type": "application/json"},
    )
    assert malformed.status_code == 422 and "secret-in-malformed-json" not in malformed.text
    for changes in (
        {"email": "bad"},
        {"display_name": "   "},
        {"password": "x" * 129},
        {"id": "bad"},
    ):
        response = await client.post("auth/register", json={**REGISTER, **changes})
        assert response.status_code == 422
        assert AUTH["password"] not in response.text
    await register(client)
    for patch in (
        {"preferences": {"volume": 2}},
        {"display_name": None},
        {"email": "x@example.com"},
        {},
    ):
        assert (await client.patch("me", json=patch)).status_code == 422
    assert (await client.post("auth/logout", headers={"X-Velvet": ""})).status_code == 403
    assert (await client.get("me")).status_code == 200


async def test_expiry_rotation_replay_and_logout(client, database):
    await register(client)
    original = httpx.Cookies(client.cookies)
    past = datetime.now(UTC) - timedelta(minutes=1)
    with database.begin() as db:
        db.execute(update(LoginSession).values(access_expires=past))
    assert (await client.get("me")).status_code == 401
    assert (await client.post("auth/refresh")).status_code == 200
    assert (await client.get("me")).status_code == 200
    assert all(original[key] != client.cookies[key] for key in (ACCESS, REFRESH))
    async with browser() as replay:
        replay.cookies.update(original)
        assert (await replay.get("me")).status_code == 401
        assert (await replay.post("auth/refresh")).status_code == 401
        replay.cookies.update(client.cookies)
        logout = await client.post("auth/logout")
        assert logout.status_code == 204 and not client.cookies
        assert (await replay.get("me")).status_code == 401
        assert (await replay.post("auth/refresh")).status_code == 401
    assert (await client.post("auth/login", json=AUTH)).status_code == 200
    with database.begin() as db:
        db.execute(update(LoginSession).values(refresh_expires=past))
    assert (await client.post("auth/refresh")).status_code == 401
    assert (await client.get("me")).status_code == 401


async def test_concurrent_refresh_can_only_succeed_once(client):
    await register(client)
    async with browser() as other_tab:
        other_tab.cookies.update(client.cookies)
        results = await asyncio.gather(client.post("auth/refresh"), other_tab.post("auth/refresh"))
        assert sorted(r.status_code for r in results) == [200, 401]
        access = [(await api.get("me")).status_code for api in (client, other_tab)]
        assert sorted(access) == [200, 401]


async def test_rate_limit(client, monkeypatch):
    now = [1234.0]
    monkeypatch.setattr(security, "monotonic", lambda: now[0])
    for _ in range(8):
        assert (await client.post("auth/login", json=AUTH)).status_code == 401
    denied = await client.post("auth/login", json={**AUTH, "email": "alice@example.com"})
    assert denied.status_code == 429 and denied.headers["retry-after"] == "60"
    now[0] += 61
    assert (await client.post("auth/login", json=AUTH)).status_code == 401
    for _ in range(10):
        assert (await client.post("auth/register", json={})).status_code == 422
    assert (await client.post("auth/register", json={})).status_code == 429


async def test_account_boundaries_and_new_device(client, database, catalog_data):
    await register(client)
    settings = {"preferences": {"theme": "velvet", "game": "p5r"}}
    assert (await client.patch("me", json=settings)).status_code == 200
    assert (await client.patch("me", json={"preferences": {"game": "unknown"}})).status_code == 422
    await client.patch("me", json={"display_name": "A", "preferences": {"volume": 0.25}})
    owned = await client.post("records", json=MARK)
    assert owned.status_code == 201, owned.text
    path = "records/" + owned.json()["id"]
    assert (await client.post("records", json={**MARK, "title": "duplicate"})).status_code == 409
    async with browser() as second:
        assert (await second.get("records")).status_code == 401
        assert (await second.post("records", json=MARK)).status_code == 401
        assert (
            await second.post("auth/register", json={**REGISTER, "email": "b@example.com"})
        ).status_code == 201
        assert (await second.get("records")).json() == []
        assert (await second.patch(path, json={"pinned": True})).status_code == 404
        assert (await second.delete(path)).status_code == 404
        assert (await second.post("records", json=MARK)).status_code == 201
        assert (await second.post("auth/logout")).status_code == 204
        login = await second.post("auth/login", json=AUTH)
        profile = login.json()
        assert profile["display_name"] == "A" and profile["preferences"]["theme"] == "velvet"
        assert profile["preferences"]["volume"] == 0.25
        assert (await second.get("records")).json() == [owned.json()]
        assert (await second.patch(path, json={"pinned": True})).json()["pinned"]
        assert (await second.post("auth/logout")).status_code == 204
    assert (await client.get("records")).json()[0]["pinned"] is True
    assert (await client.delete(path)).status_code == 204
    assert (await client.delete(path)).status_code == 404
    with database.begin() as db:
        assert db.scalar(select(func.count()).select_from(Record)) == 1
        db.execute(delete(User))
        assert db.scalar(select(Record)) is None and db.scalar(select(LoginSession)) is None


async def test_record_validation_and_named_builds(client, catalog_data):
    await register(client)
    for changes in (
        {"user_id": "forged"},
        {"kind": "invalid"},
        {"game": "smt5"},
        {"entity": "Unknown"},
        {"payload": {"owned": []}},
        {"kind": "plan"},
        {"kind": "build", "payload": {"skills": ["unknown"]}},
        {"kind": "build", "payload": {"skills": [str(i) for i in range(9)]}},
        {"kind": "plan", "payload": {"owned": ["no such persona"]}},
        {"kind": "plan", "payload": {"owned": ["Alice", "Alice"]}},
    ):
        assert (await client.post("records", json={**MARK, **changes})).status_code == 422
    for kind in ("pin", "favorite", "goal"):
        assert (await client.post("records", json={**MARK, "kind": kind})).status_code == 201
    plan = {**MARK, "kind": "plan", "payload": {"owned": ["Arsène"]}}
    assert (await client.post("records", json=plan)).status_code == 201
    allowed = (await client.get("games/p5r/allowed-skills", params={"target": "Alice"})).json()
    build = {**MARK, "kind": "build", "title": "A", "payload": {"skills": [allowed[0]]}}
    first = await client.post("records", json=build)
    assert first.status_code == 201, first.text
    assert (await client.post("records", json={**build, "title": "B"})).status_code == 201
    path = "records/" + first.json()["id"]
    assert (await client.patch(path, json={"title": "B"})).status_code == 409
    for bad in ({"payload": {"skills": [allowed[0]] * 2}}, {"kind": "pin"}, {"user_id": "forged"}):
        assert (await client.patch(path, json=bad)).status_code == 422
    result = await client.patch(path, json={"pinned": True})
    assert result.json() == {**first.json(), "pinned": True}
