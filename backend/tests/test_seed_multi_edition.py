"""Edition-specific seed transactions and exact adapter binding (disposable databases)."""

import json
from unittest.mock import Mock

import pytest
from app import auth, catalog, security
from app.catalog_models import Edition, Entity, LearnedSkill, Rules, Skill, Source, SpecialRecipe
from app.db import Base, get_db, make_engine
from app.models import Record, User
from app.seed import ROYAL, seed
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import event, select
from sqlalchemy.orm import Session, sessionmaker

CATALOG_MODELS = (Entity, Skill, LearnedSkill, SpecialRecipe, Source, Rules)


class FixtureAdapter:
    """Synthetic test-only adapter; never a published Persona 5 dataset."""

    def __init__(self, entities, skills, specials, rules):
        if rules != {"fixture_marker": True}:
            raise ValueError("Fixture adapter rejected rule table")
        self.by_name = {row["name"]: row for row in entities}
        self.allowed = {name: ["Fixture skill"] for name in self.by_name}
        self.recipes = {name: [] for name in self.by_name}


def fixture_snapshot():
    source_id = "fixture-only"
    return {
        "edition": "p5",
        "entities": [
            {
                "name": name, "arcana": "Fixture", "level": level,
                "stats": [1] * 5, "elems": ["-"] * 10, "skills": {"Fixture skill": 0},
                "inherits": "fixture", "trait": "", "area": "", "condition": "",
                "dlc": False, "special": name == "Fixture result", "treasure": False,
                "condition_source_ids": [source_id], "source_id": source_id,
            }
            for level, name in enumerate(("Fixture A", "Fixture B", "Fixture result"), start=1)
        ],
        "skills": [{
            "name": "Fixture skill", "element": "fixture", "effect": "", "cost": "",
            "source_id": source_id, "transferable": False, "unique": "",
        }],
        "sources": [{
            "id": source_id, "url": "https://example.invalid", "status": "Unverified",
            "imported": "2000-01-01", "notes": "Synthetic test data", "conflicts": "",
        }],
        "specials": [{
            "result": "Fixture result", "ingredients": ["Fixture A", "Fixture B"],
            "source_id": source_id,
        }],
        "rules": {"source_id": source_id, "fixture_marker": True},
    }


def write_snapshot(path, snapshot):
    path.write_text(json.dumps(snapshot, ensure_ascii=False), encoding="utf-8")
    return path


def rows(db, version):
    return {
        model.__tablename__: sorted(
            json.dumps(dict(row), ensure_ascii=False, sort_keys=True)
            for row in db.execute(
                select(model.__table__).where(model.version == version)
            ).mappings()
        )
        for model in CATALOG_MODELS
    }


@pytest.fixture
def database(tmp_path):
    engine = make_engine(f"sqlite:///{(tmp_path / 'multi_edition.db').as_posix()}")
    try:
        Base.metadata.create_all(engine)
        yield engine, sessionmaker(bind=engine, expire_on_commit=False)
    finally:
        catalog._published.cache_clear()
        engine.dispose()


@pytest.fixture
def fixture_path(tmp_path, monkeypatch):
    monkeypatch.setitem(catalog.ENGINES, "p5", FixtureAdapter)
    return write_snapshot(tmp_path / "p5-fixture.json", fixture_snapshot())


def test_edition_marker_and_adapter_rejected_before_sql(tmp_path, monkeypatch):
    path = tmp_path / "fixture.json"
    db = Mock(spec=Session)
    monkeypatch.delitem(catalog.ENGINES, "p5", raising=False)
    with pytest.raises(ValueError, match="No registered adapter for edition p5"):
        seed(db, write_snapshot(path, fixture_snapshot()), edition="p5")
    assert db.mock_calls == []

    monkeypatch.setitem(catalog.ENGINES, "p5", FixtureAdapter)
    for marker in ("p5r", None, "", "smt5"):
        snapshot = fixture_snapshot()
        snapshot["edition"] = marker
        with pytest.raises(ValueError, match="Expected p5 snapshot edition"):
            seed(db, write_snapshot(path, snapshot), edition="p5")
    snapshot = fixture_snapshot()
    del snapshot["edition"]
    with pytest.raises(ValueError, match="Expected p5 snapshot edition"):
        seed(db, write_snapshot(path, snapshot), edition="p5")

    snapshot = fixture_snapshot()
    snapshot["entities"][0]["condition_source_ids"] = ["foreign-source"]
    with pytest.raises(ValueError, match="Missing condition source reference"):
        seed(db, write_snapshot(path, snapshot), edition="p5")
    snapshot = fixture_snapshot()
    snapshot["entities"][0]["name_ja"] = "Fixture"
    with pytest.raises(ValueError, match="Missing Japanese name source reference"):
        seed(db, write_snapshot(path, snapshot), edition="p5")
    snapshot = fixture_snapshot()
    snapshot["rules"]["fixture_marker"] = False
    with pytest.raises(ValueError, match="Fixture adapter rejected rule table"):
        seed(db, write_snapshot(path, snapshot), edition="p5")
    assert db.mock_calls == []


def test_reseed_keeps_other_published_edition_and_private_records(database, fixture_path):
    _, sessions = database
    with sessions.begin() as db:
        seed(db)
        seed(db, fixture_path, edition="p5")
        db.get(Edition, "p5").title = "Independent fixture title"
        db.add(User(id="seed-user", email="seed@example.invalid", password_hash="fixture",
                    display_name="Seed User"))
        db.flush()
        db.add_all([
            Record(id="royal-record", user_id="seed-user", game="p5r", kind="owned", entity="Alice"),
            Record(id="fixture-record", user_id="seed-user", game="p5", kind="owned", entity="Fixture A"),
        ])
        before = {version: rows(db, version) for version in ("p5r", "p5")}

    with sessions.begin() as db:
        seed(db)
        seed(db)
        assert db.get(Edition, "p5").engine == "p5"
        assert db.get(Edition, "p5").title == "Independent fixture title"
        assert rows(db, "p5") == before["p5"]
        assert rows(db, "p5r") == before["p5r"]

    with sessions.begin() as db:
        seed(db, fixture_path, edition="p5")
        seed(db, fixture_path, edition="p5")
        assert db.get(Edition, "p5r").engine == "p5r"
        assert rows(db, "p5") == before["p5"]
        assert rows(db, "p5r") == before["p5r"]
        assert db.get(User, "seed-user").display_name == "Seed User"
        assert db.get(Record, "royal-record").game == "p5r"
        assert db.get(Record, "fixture-record").game == "p5"
        # This verifies that the two adapters receive distinct datasets.
        snapshot = catalog.read_snapshot(db, "p5")
        assert set(snapshot.fusion.by_name) == {"Fixture A", "Fixture B", "Fixture result"}
        assert snapshot.public["sources"][0]["id"] == "fixture-only"
        assert db.get(Edition, "p5").engine == "p5"
        assert isinstance(catalog.read_snapshot(db, "p5r").fusion, catalog.ENGINES["p5r"])


def test_failed_reseed_rolls_back_both_editions(database, fixture_path):
    engine, sessions = database
    with sessions.begin() as db:
        seed(db)
        seed(db, fixture_path, edition="p5")
        before = {version: rows(db, version) for version in ("p5r", "p5")}

    def reject_insert(_conn, _cursor, statement, _params, _context, _executemany):
        if statement.lstrip().upper().startswith("INSERT INTO SOURCES"):
            raise RuntimeError("Simulated failure after deleting old snapshot")

    event.listen(engine, "before_cursor_execute", reject_insert)
    try:
        with pytest.raises(RuntimeError, match="Simulated failure"):
            with sessions.begin() as db:
                seed(db, ROYAL)
    finally:
        event.remove(engine, "before_cursor_execute", reject_insert)

    with sessions.begin() as db:
        assert {version: rows(db, version) for version in ("p5r", "p5")} == before
        assert db.get(Edition, "p5").engine == "p5"
        assert db.get(Edition, "p5r").engine == "p5r"


def test_api_and_profile_reject_cross_edition_engine_pointer(database, fixture_path, monkeypatch):
    _, sessions = database
    with sessions.begin() as db:
        seed(db)
        seed(db, fixture_path, edition="p5")
        db.get(Edition, "p5").engine = "p5r"

    def test_db():
        with sessions() as db:
            yield db

    app = FastAPI()
    app.include_router(catalog.router, prefix="/api")
    app.include_router(auth.router, prefix="/api")
    app.dependency_overrides[get_db] = test_db
    monkeypatch.setattr(security, "limiter", security.RateLimiter())
    with TestClient(app, base_url="https://compendium.example",
                    headers={"X-Velvet": "1"}) as client:
        response = client.get("/api/games")
        available = {edition["id"]: edition["available"] for edition in response.json()}
        assert available["p5r"] is True
        assert available["p5"] is False
        assert client.get("/api/games/p5/catalog").status_code == 404
        assert client.get("/api/games/p5r/catalog").status_code == 200
        registered = client.post("/api/auth/register", json={
            "email": "alice@example.com", "password": "test-password-123", "display_name": "Alice",
        })
        assert registered.status_code == 201
        rejected = client.patch("/api/me", json={"preferences": {"game": "p5"}})
        assert rejected.status_code == 422
        accepted = client.patch("/api/me", json={"preferences": {"game": "p5r"}})
        assert accepted.status_code == 200
    with sessions.begin() as db:
        with pytest.raises(HTTPException) as error:
            catalog.read_snapshot(db, "p5")
        assert error.value.status_code == 404
