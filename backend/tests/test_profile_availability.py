"""Profile preferences and the catalog must agree on edition availability."""

import httpx
import pytest
from app import security
from app.catalog_models import Edition, Rules, Source
from app.db import Base, get_db, make_engine
from app.main import app
from app.seed import seed
from sqlalchemy.orm import sessionmaker

ORIGIN = "https://compendium.example"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_profile_requires_supported_adapter_and_published_rules(tmp_path, monkeypatch):
    engine = make_engine(f"sqlite:///{(tmp_path / 'availability.db').as_posix()}")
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

        with sessions.begin() as db:
            seed(db)
            # Known adapter, but this edition has not published its rules.
            db.get(Edition, "p3").engine = "p5r"
            # Rules exist, but this identifier has no registered adapter.
            db.get(Edition, "p4").engine = "not-implemented"
            db.add(Source(
                version="p4", id="test", url="https://example.invalid",
                imported="test", status="Unverified", notes="", conflicts="",
            ))
            db.flush()
            db.add(Rules(version="p4", source_id="test", data={}))

        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url=ORIGIN + "/api/",
            headers={"X-Velvet": "1", "Origin": ORIGIN},
        ) as api:
            response = await api.post("auth/register", json={
                "email": "alice@example.com",
                "password": "test-password-123",
                "display_name": "Alice",
            })
            assert response.status_code == 201
            response = await api.patch("me", json={
                "display_name": "Baseline",
                "preferences": {"game": "p5r", "theme": "velvet"},
            })
            assert response.status_code == 200
            baseline = response.json()
            assert baseline["preferences"]["game"] == "p5r"
            assert baseline["preferences"]["theme"] == "velvet"

            response = await api.get("games")
            assert response.status_code == 200
            available = {edition["id"]: edition["available"] for edition in response.json()}
            assert available["p5r"]
            assert (await api.get("games/p5r/catalog")).status_code == 200
            for game in ("p3", "p4", "p4g", "unknown-edition"):
                assert not available.get(game, False)
                assert (await api.get(f"games/{game}/catalog")).status_code == 404
                denied = await api.patch("me", json={
                    "display_name": "Must remain unchanged",
                    "preferences": {"game": game, "theme": "game"},
                })
                assert denied.status_code == 422, (game, denied.text)
                assert denied.json() == {"detail": "Choose an available edition."}
                assert (await api.get("me")).json() == baseline
    finally:
        engine.dispose()
