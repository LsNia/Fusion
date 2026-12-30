"""Exact Reload edition metadata, test-only adapter and disposable migrated databases."""

import json
from copy import deepcopy
from pathlib import Path
from unittest.mock import Mock

import pytest
from alembic import command
from alembic.config import Config
from app import catalog, db as database_module, security
from app.catalog_models import Edition, Entity, LearnedSkill, Rules, Source
from app.db import get_db, make_engine
from app.edition_metadata import (
    RELOAD_AFFINITY_CODES, RELOAD_AFFINITY_ELEMENTS, RELOAD_ARCANA, RELOAD_FEATURES,
    RELOAD_INHERITANCE_IDS, RELOAD_INHERITANCE_SCOPE, RELOAD_SKILL_ELEMENTS, RELOAD_SOURCE_ONLY,
)
from app.fusion_reload import ReloadFusion
from app.main import app
from app.seed import ROYAL, seed
from fastapi.testclient import TestClient
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, sessionmaker

ORIGIN = "https://compendium.example"
OWNER = "X-Velvet-Expected-User"
SOURCE = "synthetic-p3r-test"
BACKEND = Path(__file__).resolve().parents[1]


class FixtureReloadAdapter:
    """Synthetic structural fixture, never a game-mechanics implementation."""

    def __init__(self, entities, skills, specials, rules):
        self.by_name = {row["name"]: row for row in entities}
        self.allowed = {row["name"]: list(row["skills"]) for row in entities}
        self.recipes = {row["name"]: [] for row in entities}

    def fuse(self, ingredients, level=None):
        raise AssertionError("This metadata fixture does not model game fusion.")

    def optimize(self, target, owned, *, mode="classic"):
        raise AssertionError("This metadata fixture does not model game fusion.")


def fixture_snapshot():
    names = ["Orpheus", *(f"Fixture Persona {index:02}" for index in range(1, 29))]
    entities = [
        {
            "name": name, "name_ja": name, "name_ja_source_id": SOURCE,
            "arcana": RELOAD_ARCANA[index % len(RELOAD_ARCANA)], "level": index + 1,
            "stats": [2] * 5, "elems": ["-"] * 10, "skills": {"Fixture Slash": 0},
            "trait": "", "bonus_traits": [], "inherits": RELOAD_INHERITANCE_IDS[index],
            "area": "", "floor": "", "dlc": False, "special": index == 28, "treasure": False,
            "condition": "", "condition_source_ids": [], "source_id": SOURCE,
        }
        for index, name in enumerate(names)
    ]
    arcana = {
        a: {b: a if a == b else "Fool" for b in RELOAD_ARCANA if {a, b} != {"Death", "Aeon"}}
        for a in RELOAD_ARCANA
    }
    return {
        "edition": "p3r",
        "entities": entities,
        "skills": [{
            "name": "Fixture Slash", "element": "slash", "effect": "", "cost": "",
            "unique": "", "source_id": SOURCE, "transferable": True,
        }],
        "specials": [{
            "result": names[-1], "ingredients": names[:2], "source_id": SOURCE,
        }],
        "sources": [{
            "id": SOURCE, "url": "https://example.invalid", "imported": "2000-01-01",
            "status": "Unverified", "notes": "Synthetic test data, not game evidence", "conflicts": "",
        }],
        "rules": {
            "source_id": SOURCE, "arcana": arcana, "treasure": {},
            "inheritance": {profile: ["slash", "passive"] for profile in RELOAD_INHERITANCE_IDS},
            "metadata": {
                "default_persona": "Orpheus",
                "affinity_elements": list(RELOAD_AFFINITY_ELEMENTS),
                "affinity_codes": dict(RELOAD_AFFINITY_CODES),
                "skill_elements": list(RELOAD_SKILL_ELEMENTS),
                "features": dict(RELOAD_FEATURES),
                "source_only": list(RELOAD_SOURCE_ONLY),
                "inheritance_scope": RELOAD_INHERITANCE_SCOPE,
                "source_id": SOURCE,
            },
        },
    }


def write_snapshot(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


def test_reload_unregistered_gate_and_strict_prewrite_validation(tmp_path, monkeypatch):
    assert catalog.ENGINES["p3r"] is ReloadFusion
    monkeypatch.delitem(catalog.ENGINES, "p3r")
    path = tmp_path / "p3r_fixture.json"
    initial = fixture_snapshot()
    db = Mock(spec=Session)
    with pytest.raises(ValueError, match="No registered adapter for edition p3r"):
        seed(db, write_snapshot(path, initial), edition="p3r")
    assert db.mock_calls == []
    monkeypatch.setitem(catalog.ENGINES, "p3r", FixtureReloadAdapter)

    variants = [
        (lambda x: x.update(edition="p5r"), "Expected p3r snapshot edition"),
        (lambda x: x["rules"].pop("metadata"), "Invalid P3 Reload metadata fields"),
        (lambda x: x["rules"]["metadata"].update(affinity_elements=list(reversed(RELOAD_AFFINITY_ELEMENTS))),
         "Invalid P3 Reload affinity order"),
        (lambda x: x["rules"]["metadata"].update(
            affinity_elements=["Phys", "Gun", "Fire", "Ice", "Elec", "Wind", "Psy", "Nuke", "Bless", "Curse"]),
         "Invalid P3 Reload affinity order"),
        (lambda x: x["rules"]["metadata"]["affinity_codes"].update(wk="resist"),
         "Invalid P3 Reload affinity codes"),
        (lambda x: x["rules"]["metadata"].update(default_persona="Arsène"),
         "Invalid P3 Reload default Persona"),
        (lambda x: x["rules"]["metadata"].update(skill_elements=["phys", "gun"]),
         "Invalid P3 Reload skill elements"),
        (lambda x: x["rules"]["metadata"]["features"].update(skill_cards=True),
         "Invalid P3 Reload modeled features"),
        (lambda x: x["rules"]["metadata"]["features"].update(heart_items=0),
         "Invalid P3 Reload modeled features"),
        (lambda x: x["rules"]["metadata"].update(source_only=[]),
         "Invalid P3 Reload source-only scope"),
        (lambda x: x["rules"]["metadata"].update(inheritance_scope="all_skills"),
         "Invalid P3 Reload inheritance scope"),
        (lambda x: x["rules"]["metadata"].update(source_id="foreign"),
         "Missing P3 Reload metadata source"),
        (lambda x: x["entities"][0].update(heart_item="unsupported"),
         "Unexpected P3 Reload entity fields"),
        (lambda x: x["skills"][0].update(rank=3), "Unexpected P3 Reload skill fields"),
        (lambda x: x["sources"][0].update(extra="discarded"), "Unexpected P3 Reload source fields"),
        (lambda x: x["entities"][0].update(trait="Unsupported Trait"),
         "Unsupported P3 Reload Persona feature"),
        (lambda x: x["entities"][0].update(treasure=True),
         "Unsupported P3 Reload Persona feature"),
        (lambda x: x["entities"][0].update(inherits="Fire"),
         "Invalid P3 Reload Persona profile"),
        (lambda x: x["entities"][0]["stats"].__setitem__(0, 0), "Invalid P3 Reload Persona data"),
        (lambda x: x["entities"][0]["elems"].__setitem__(0, "bogus"), "Invalid data for Orpheus"),
        (lambda x: x["entities"][0]["skills"].update({"Fixture Slash": 5217}), "Invalid data for Orpheus"),
        (lambda x: x["rules"]["inheritance"].update(fireA=["gun"]), "Invalid P3 Reload inheritance mask"),
        (lambda x: x["rules"]["inheritance"].pop("fireA"), "Invalid P3 Reload inheritance profiles"),
        (lambda x: x["rules"].update(treasure={"Fool": {}}), "Invalid P3 Reload rule fields"),
        (lambda x: x["rules"]["arcana"]["Death"].update(Aeon="Fool"), "Invalid P3 Reload arcana chart"),
        (lambda x: x["skills"][0].update(element="gun"), "Invalid P3 Reload ordinary skill"),
        (lambda x: x["skills"][0].update(transferable=1), "Invalid P3 Reload ordinary skill"),
        (lambda x: x["skills"][0].update(unique="Orpheus", transferable=False), "Invalid P3 Reload ordinary skill"),
        (lambda x: x["skills"].append({**x["skills"][0], "name": "No native donor"}),
         "Invalid P3 Reload ordinary skill"),
        (lambda x: x["specials"][0].update(ingredients=[e["name"] for e in x["entities"][:7]]),
         "Invalid P3 Reload special ingredient count"),
    ]
    for mutate, message in variants:
        data = deepcopy(initial)
        mutate(data)
        with pytest.raises(ValueError, match=message):
            seed(db, write_snapshot(path, data), edition="p3r")
        assert db.mock_calls == []

    # Relabeling the actual Royal snapshot with a Reload marker and metadata
    # cannot authorize its P5 mechanics or positional affinity schema.
    legacy = json.loads(ROYAL.read_text(encoding="utf-8"))
    legacy["edition"] = "p3r"
    legacy["rules"]["metadata"] = {
        **initial["rules"]["metadata"], "source_id": legacy["sources"][0]["id"],
    }
    with pytest.raises(ValueError):
        seed(db, write_snapshot(path, legacy), edition="p3r")
    assert db.mock_calls == []


@pytest.fixture
def database(tmp_path, monkeypatch):
    engine = database_module.make_engine(f"sqlite:///{(tmp_path / 'metadata.db').as_posix()}")
    try:
        monkeypatch.setattr(database_module, "engine", engine)
        command.upgrade(Config(str(BACKEND / "alembic.ini")), "head")
        sessions = sessionmaker(bind=engine, expire_on_commit=False)

        def test_db():
            with sessions() as db:
                yield db

        monkeypatch.setitem(app.dependency_overrides, get_db, test_db)
        monkeypatch.setattr(security, "limiter", security.RateLimiter())
        monkeypatch.setattr(security, "COOKIE_SECURE", True)
        monkeypatch.setattr(security, "ALLOWED_ORIGINS", {ORIGIN})
        monkeypatch.setitem(catalog.ENGINES, "p3r", FixtureReloadAdapter)
        yield sessions
    finally:
        catalog._published.cache_clear()
        engine.dispose()


def browser():
    return TestClient(app, base_url=ORIGIN, headers={"X-Velvet": "1", "Origin": ORIGIN})


def register(client):
    result = client.post("/api/auth/register", json={
        "email": "alice@example.com", "password": "test-password-123", "display_name": "Alice",
    })
    assert result.status_code == 201
    return {OWNER: result.json()["id"]}


def availability(client):
    response = client.get("/api/games")
    assert response.status_code == 200
    return {edition["id"]: edition["available"] for edition in response.json()}


def test_reload_metadata_roundtrip_preserves_published_editions(database, tmp_path):
    fixture = fixture_snapshot()
    path = write_snapshot(tmp_path / "p3r_fixture.json", fixture)
    metadata = fixture["rules"]["metadata"]
    assert metadata["affinity_elements"] == [
        "slash", "strike", "pierce", "fire", "ice", "electric", "wind", "light", "dark", "almighty",
    ]
    assert metadata["default_persona"] == "Orpheus" and not any(metadata["features"].values())

    with database.begin() as db:
        seed(db)
        seed(db, edition="p5")
        before = {game: catalog.read_snapshot(db, game).public for game in ("p5r", "p5")}
        assert db.get(Edition, "p3r").engine is None
        assert db.get(Rules, "p3r") is None
        seed(db, path, edition="p3r")
        assert db.get(Rules, "p3r").data["metadata"] == metadata
        assert catalog.read_snapshot(db, "p3r").public["metadata"] == metadata

    with browser() as client:
        enabled = availability(client)
        assert enabled["p3r"] and enabled["p5"] and enabled["p5r"]
        payload = client.get("/api/games/p3r/catalog").json()
        assert payload["metadata"] == metadata
        assert {entity["name"] for entity in payload["entities"]} == {
            entity["name"] for entity in fixture["entities"]
        }
        for game in ("p5r", "p5"):
            response = client.get(f"/api/games/{game}/catalog")
            assert response.status_code == 200
            assert set(response.json()) == {"entities", "skills", "sources"}
            assert response.json() == before[game]
        headers = register(client)
        selected = client.patch("/api/me", headers=headers, json={
            "preferences": {"game": "p3r", "locale": "ja"},
        })
        assert selected.status_code == 200
        assert selected.json()["preferences"]["game"] == "p3r"
        assert selected.json()["preferences"]["locale"] == "ja"
        mark = {"kind": "owned", "entity": "Fixture Persona 01"}
        assert client.post("/api/records", headers=headers,
                           json={**mark, "game": "p3r"}).status_code == 201
        for game in ("p5r", "p5"):
            assert client.post("/api/records", headers=headers,
                               json={**mark, "game": game}).status_code == 422

    # Legacy reseeding must leave the exact edition metadata and personal marks intact.
    with database.begin() as db:
        seed(db)
        seed(db, edition="p5")
        assert db.get(Rules, "p3r").data["metadata"] == metadata


def test_corrupt_reload_metadata_or_own_references_remain_unavailable(database, tmp_path):
    fixture = fixture_snapshot()
    with database.begin() as db:
        seed(db)
        seed(db, edition="p5")
        assert db.get(Rules, "p3r") is None
        source_from_royal = db.scalar(select(Source.id).where(Source.version == "p5r"))
        seed(db, write_snapshot(tmp_path / "p3r_fixture.json", fixture), edition="p3r")
        original = deepcopy(db.get(Rules, "p3r").data)

    with browser() as client:
        headers = register(client)
        assert availability(client)["p3r"]
        assert client.get("/api/games/p3r/catalog").status_code == 200
        assert client.patch("/api/me", headers=headers,
                            json={"preferences": {"game": "p3r"}}).status_code == 200

        def assert_closed():
            catalog._published.cache_clear()
            enabled = availability(client)
            assert enabled["p3r"] is False
            assert enabled["p5r"] is True and enabled["p5"] is True
            assert client.get("/api/games/p3r/catalog").status_code == 404
            assert client.patch("/api/me", headers=headers,
                                json={"preferences": {"game": "p3r"}}).status_code == 422
            assert client.get("/api/games/p5r/catalog").status_code == 200
            assert client.get("/api/games/p5/catalog").status_code == 200

        wrong_order = deepcopy(original)
        wrong_order["metadata"]["affinity_elements"].reverse()
        missing_metadata = deepcopy(original)
        del missing_metadata["metadata"]
        foreign_source = deepcopy(original)
        foreign_source["metadata"]["source_id"] = source_from_royal
        for corrupted in (wrong_order, missing_metadata, foreign_source):
            with database.begin() as db:
                db.get(Rules, "p3r").data = corrupted
            assert_closed()

        # An own-edition default Persona is required, not the same name elsewhere.
        with database.begin() as db:
            db.get(Rules, "p3r").data = deepcopy(original)
            db.execute(delete(LearnedSkill).where(
                LearnedSkill.version == "p3r", LearnedSkill.entity == "Orpheus",
            ))
            db.delete(db.get(Entity, {"version": "p3r", "name": "Orpheus"}))
        assert_closed()
