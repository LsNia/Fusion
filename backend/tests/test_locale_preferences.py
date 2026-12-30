"""Locale is optional, strictly validated and stored with the current account."""

import pytest
from app import catalog, security
from app.db import Base, get_db, make_engine
from app.main import app
from app.models import User
from app.seed import seed
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

ORIGIN = "https://compendium.example"
OWNER = "X-Velvet-Expected-User"
PASSWORD = "test-password-123"


@pytest.fixture
def database(tmp_path, monkeypatch):
    engine = make_engine(f"sqlite:///{(tmp_path / 'locale.db').as_posix()}")
    try:
        Base.metadata.create_all(engine)
        sessions = sessionmaker(bind=engine, expire_on_commit=False)
        with sessions.begin() as db:
            seed(db)

        def test_db():
            with sessions() as db:
                yield db

        monkeypatch.setitem(app.dependency_overrides, get_db, test_db)
        monkeypatch.setattr(security, "limiter", security.RateLimiter())
        monkeypatch.setattr(security, "COOKIE_SECURE", True)
        monkeypatch.setattr(security, "ALLOWED_ORIGINS", {ORIGIN})
        yield sessions
    finally:
        catalog._published.cache_clear()
        engine.dispose()


def browser():
    return TestClient(app, base_url=ORIGIN, headers={"X-Velvet": "1", "Origin": ORIGIN})


def credentials(name):
    return {"email": f"{name}@example.com", "password": PASSWORD}


def register(client, name):
    result = client.post("/api/auth/register", json={**credentials(name), "display_name": name})
    assert result.status_code == 201
    return result.json()


def owner(profile):
    return {OWNER: profile["id"]}


def set_locale(client, profile, locale):
    result = client.patch("/api/me", headers=owner(profile), json={"preferences": {"locale": locale}})
    assert result.status_code == 200
    return result.json()


def test_locale_omitted_until_selected_and_persisted_across_sessions(database):
    with browser() as client:
        initial = register(client, "alice")
        assert "locale" not in initial["preferences"]
        assert initial["preferences"] == {
            "theme": "game", "sound": False, "volume": 0.5, "game": "p5r",
        }
        with database() as db:
            assert db.get(User, initial["id"]).preferences == {}

        # An older client can update the original settings without creating a locale.
        settings = {"theme": "velvet", "sound": True, "volume": 0.25, "game": "p5r"}
        changed = client.patch("/api/me", headers=owner(initial), json={"preferences": settings})
        assert changed.status_code == 200
        assert changed.json()["preferences"] == settings
        for locale in ("en", "ru", "ja", "ko"):
            current = set_locale(client, initial, locale)
            assert current["preferences"] == {**settings, "locale": locale}
            assert client.get("/api/me", headers=owner(initial)).json() == current

        # Omitted fields still merge, rather than resetting language or other settings.
        changed = client.patch("/api/me", headers=owner(initial), json={
            "display_name": "Alice updated",
            "preferences": {"volume": 0.75},
        })
        assert changed.status_code == 200
        final = changed.json()
        assert final["display_name"] == "Alice updated"
        assert final["preferences"] == {**settings, "volume": 0.75, "locale": "ko"}
        with database() as db:
            assert db.get(User, initial["id"]).preferences == final["preferences"]
        refresh = client.post("/api/auth/refresh", headers=owner(initial))
        assert refresh.status_code == 200 and refresh.json() == final
        assert client.post("/api/auth/logout", headers=owner(initial)).status_code == 204

    with browser() as another_device:
        logged_in = another_device.post("/api/auth/login", json=credentials("alice"))
        assert logged_in.status_code == 200 and logged_in.json() == final
        assert another_device.get("/api/me", headers=owner(initial)).json() == final


def test_invalid_locale_is_rejected_without_partial_profile_edits(database):
    with browser() as client:
        profile = register(client, "alice")
        initial = set_locale(client, profile, "ru")
        for invalid in ("fr", "RU", "ru-RU", "", None, True, 1, [], {}):
            rejected = client.patch("/api/me", headers=owner(profile), json={
                "display_name": "Must remain unchanged",
                "preferences": {"locale": invalid, "theme": "velvet"},
            })
            assert rejected.status_code == 422
            assert client.get("/api/me", headers=owner(profile)).json() == initial

        # A valid locale must not be persisted if another profile field is rejected.
        rejected = client.patch("/api/me", headers=owner(profile), json={
            "display_name": "Must remain unchanged",
            "preferences": {"locale": "ja", "game": "smt5"},
        })
        assert rejected.status_code == 422
        assert client.get("/api/me", headers=owner(profile)).json() == initial
        with database() as db:
            user = db.get(User, profile["id"])
            assert user.display_name == initial["display_name"]
            assert user.preferences == {"locale": "ru"}


def test_locale_writes_remain_bound_to_current_account(database):
    with browser() as shared_browser:
        alice = register(shared_browser, "alice")
        alice_changed = set_locale(shared_browser, alice, "ru")
        # A second tab changes the shared cookies to Bob while the first still displays Alice.
        bob = register(shared_browser, "bob")
        assert "locale" not in bob["preferences"]
        bob_changed = set_locale(shared_browser, bob, "ja")
        stale = shared_browser.patch("/api/me", headers=owner(alice), json={
            "preferences": {"locale": "ko"},
        })
        assert stale.status_code == 412 and "set-cookie" not in stale.headers
        assert shared_browser.get("/api/me", headers=owner(bob)).json() == bob_changed

    with browser() as alice_device:
        assert alice_device.patch("/api/me", headers=owner(alice), json={
            "preferences": {"locale": "en"},
        }).status_code == 401
        result = alice_device.post("/api/auth/login", json=credentials("alice"))
        assert result.status_code == 200 and result.json() == alice_changed
        assert alice_device.get("/api/me", headers=owner(alice)).json() == alice_changed

    with database() as db:
        assert db.get(User, alice["id"]).preferences == {"locale": "ru"}
        assert db.get(User, bob["id"]).preferences == {"locale": "ja"}
