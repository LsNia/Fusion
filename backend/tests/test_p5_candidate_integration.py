"""Original P5 and Royal use separate registered adapters and edition data."""

import json
from pathlib import Path
from unittest.mock import Mock

import pytest
from alembic import command
from alembic.config import Config
from app import catalog, db as database_module, security
from app.catalog_models import Edition, Entity, LearnedSkill, Rules, Skill, Source, SpecialRecipe
from app.db import get_db, make_engine
from app.fusion import RoyalFusion
from app.fusion_vanilla import VanillaFusion
from app.main import app
from app.seed import seed
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

ORIGIN = "https://compendium.example"
OWNER = "X-Velvet-Expected-User"
PAIR = ["Jack Frost", "Makami"]
CATALOG_MODELS = (Entity, Skill, LearnedSkill, SpecialRecipe, Source, Rules)


def version_rows(db, version):
    return {
        model.__tablename__: sorted(
            json.dumps(dict(row), ensure_ascii=False, sort_keys=True)
            for row in db.execute(
                select(model.__table__).where(model.version == version)
            ).mappings()
        )
        for model in CATALOG_MODELS
    }


def migrate(engine, monkeypatch):
    monkeypatch.setattr(database_module, "engine", engine)
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    command.upgrade(config, "head")


def test_registered_p5_requires_own_data_and_adapter(tmp_path, monkeypatch):
    assert catalog.ENGINES["p5"] is VanillaFusion
    assert catalog.ENGINES["p5r"] is RoyalFusion
    engine = make_engine(f"sqlite:///{(tmp_path / 'royal_only.db').as_posix()}")
    try:
        migrate(engine, monkeypatch)
        sessions = sessionmaker(bind=engine, expire_on_commit=False)
        with sessions.begin() as db:
            seed(db)
            assert db.get(Edition, "p5").engine is None
            assert db.get(Rules, "p5") is None

        def test_db():
            with sessions() as db:
                yield db

        monkeypatch.setitem(app.dependency_overrides, get_db, test_db)
        monkeypatch.setattr(security, "limiter", security.RateLimiter())
        monkeypatch.setattr(security, "COOKIE_SECURE", True)
        monkeypatch.setattr(security, "ALLOWED_ORIGINS", {ORIGIN})
        with TestClient(app, base_url=ORIGIN, headers={"X-Velvet": "1", "Origin": ORIGIN}) as client:
            response = client.get("/api/games")
            available = {edition["id"]: edition["available"] for edition in response.json()}
            assert available["p5"] is False
            assert available["p5r"] is True
            assert client.get("/api/games/p5/catalog").status_code == 404
            assert client.post("/api/games/p5/fuse", json={"ingredients": PAIR}).status_code == 404
            registered = client.post("/api/auth/register", json={
                "email": "alice@example.com", "password": "test-password-123", "display_name": "Alice",
            })
            assert registered.status_code == 201
            headers = {OWNER: registered.json()["id"]}
            assert client.patch("/api/me", headers=headers,
                                json={"preferences": {"game": "p5"}}).status_code == 422
            assert client.patch("/api/me", headers=headers,
                                json={"preferences": {"game": "p5r"}}).status_code == 200
        # Simulate the registry being rolled back: a stale marked edition cannot
        # be imported solely on the strength of its snapshot file.
        monkeypatch.delitem(catalog.ENGINES, "p5")
        db = Mock(spec=Session)
        with pytest.raises(ValueError, match="No registered adapter for edition p5"):
            seed(db, edition="p5")
        assert db.mock_calls == []
    finally:
        catalog._published.cache_clear()
        engine.dispose()


def test_p5_api_and_royal_reseed_isolation(tmp_path, monkeypatch):
    # Exercise the actual production registry on a fresh migrated DB, without
    # ever connecting to the user's database.
    assert catalog.ENGINES["p5"] is VanillaFusion
    assert catalog.ENGINES["p5r"] is RoyalFusion
    engine = make_engine(f"sqlite:///{(tmp_path / 'dual_edition.db').as_posix()}")
    try:
        migrate(engine, monkeypatch)
        sessions = sessionmaker(bind=engine, expire_on_commit=False)
        with sessions.begin() as db:
            seed(db)
            seed(db, edition="p5")
            assert isinstance(catalog.read_snapshot(db, "p5").fusion, VanillaFusion)
            assert isinstance(catalog.read_snapshot(db, "p5r").fusion, RoyalFusion)
            before_p5 = version_rows(db, "p5")

        def test_db():
            with sessions() as db:
                yield db

        monkeypatch.setitem(app.dependency_overrides, get_db, test_db)
        monkeypatch.setattr(security, "limiter", security.RateLimiter())
        monkeypatch.setattr(security, "COOKIE_SECURE", True)
        monkeypatch.setattr(security, "ALLOWED_ORIGINS", {ORIGIN})

        def browser():
            return TestClient(app, base_url=ORIGIN, headers={"X-Velvet": "1", "Origin": ORIGIN})

        def register(client, name):
            response = client.post("/api/auth/register", json={
                "email": f"{name}@example.com",
                "password": "test-password-123",
                "display_name": name,
            })
            assert response.status_code == 201
            return {OWNER: response.json()["id"]}

        with browser() as client:
            response = client.get("/api/games")
            assert response.status_code == 200
            available = {edition["id"]: edition["available"] for edition in response.json()}
            assert available["p5"] is True and available["p5r"] is True
            assert available["smt5"] is False
            catalogs = {}
            entities = {}
            for version in ("p5", "p5r"):
                response = client.get(f"/api/games/{version}/catalog")
                assert response.status_code == 200
                payload = response.json()
                catalogs[version] = payload
                entities[version] = {entity["name"]: entity for entity in payload["entities"]}
                source_ids = {source["id"] for source in payload["sources"]}
                assert source_ids
                assert all(entry["source_id"] in source_ids for entry in payload["entities"])
                assert all(skill["source_id"] in source_ids for skill in payload["skills"])
                assert all(set(entry.get("condition_source_ids", [])) <= source_ids
                           for entry in payload["entities"])
                assert all(entry["name_ja_source_id"] in source_ids for entry in payload["entities"]
                           if entry.get("name_ja"))
            assert len(entities["p5"]) == 210
            assert len(entities["p5r"]) == 232
            assert entities["p5"]["Alice"]["level"] == 79
            assert entities["p5r"]["Alice"]["level"] == 83
            assert all(not entity["trait"] and not entity.get("bonus_traits")
                       for entity in entities["p5"].values())
            assert "Raoul" not in entities["p5"] and "Raoul" in entities["p5r"]
            assert len(catalogs["p5"]["skills"]) == 358
            assert len(catalogs["p5"]["sources"]) == 88
            assert sum(source["status"] == "Conflicting" for source in catalogs["p5"]["sources"]) == 36

            # Confirmed original/Royal divergence, not a disputed upper-bound pair.
            for version, target in (("p5", "Shiisaa"), ("p5r", "Shiki-Ouji")):
                direct = client.post(f"/api/games/{version}/fuse", json={"ingredients": PAIR})
                assert direct.status_code == 200
                assert direct.json()["result"] == target
                reverse = client.get(f"/api/games/{version}/recipes", params={"target": target})
                assert reverse.status_code == 200
                assert any(set(recipe["ingredients"]) == set(PAIR) for recipe in reverse.json())
                plan = client.post(f"/api/games/{version}/optimize", json={
                    "target": target, "owned": PAIR,
                })
                assert plan.status_code == 200
                assert plan.json()["missing"] == [] and plan.json()["operations"] == 1
                assert plan.json()["steps"][0]["result"] == target
                progression = client.post(f"/api/games/{version}/optimize", json={
                    "target": "Bicorn", "owned": [], "mode": "progression",
                })
                assert progression.status_code == 200
                assert set(progression.json()["missing"]) == {"Jack-o'-Lantern", "Mandrake"}
                special = client.post(f"/api/games/{version}/fuse", json={
                    "ingredients": ["Belial", "Nebiros"],
                })
                assert special.status_code == 200
                assert special.json()["result"] == "Alice" and special.json()["kind"] == "special"

            treasure = client.post("/api/games/p5/fuse", json={
                "ingredients": ["Sandman", "Regent"], "level": 24,
            })
            assert treasure.status_code == 200
            assert treasure.json()["result"] == "Choronzon"
            # Edition-only inputs do not fall through to the other adapter.
            assert client.get("/api/games/p5/recipes", params={"target": "Raoul"}).status_code == 404
            assert client.post("/api/games/p5/fuse", json={
                "ingredients": ["Raoul", "Jack Frost"],
            }).status_code == 422
            assert client.post("/api/games/p5/optimize", json={
                "target": "Alice", "owned": ["Raoul"],
            }).status_code == 422

            headers = register(client, "alice")
            assert "locale" not in client.get("/api/me", headers=headers).json()["preferences"]
            localized = client.patch("/api/me", headers=headers,
                                     json={"preferences": {"game": "p5", "locale": "ja"}})
            assert localized.status_code == 200
            for version in ("p5", "p5r"):
                selected = client.patch("/api/me", json={"preferences": {"game": version}},
                                        headers=headers)
                assert selected.status_code == 200
                assert selected.json()["preferences"]["game"] == version
                assert selected.json()["preferences"]["locale"] == "ja"
            marks = {}
            for version in ("p5", "p5r"):
                body = {"game": version, "kind": "owned", "entity": "Alice"}
                created = client.post("/api/records", json=body, headers=headers)
                assert created.status_code == 201
                marks[version] = created.json()
                assert client.post("/api/records", json=body, headers=headers).status_code == 409
            assert marks["p5"]["id"] != marks["p5r"]["id"]
            assert client.post("/api/records", headers=headers, json={
                "game": "p5", "kind": "owned", "entity": "Raoul",
            }).status_code == 422
            assert client.post("/api/records", headers=headers, json={
                "game": "p5", "kind": "plan", "entity": "Alice", "payload": {"owned": ["Raoul"]},
            }).status_code == 422
            allowed = client.get("/api/games/p5/allowed-skills", params={"target": "Alice"})
            assert allowed.status_code == 200 and allowed.json()
            assert set(allowed.json()) <= {skill["name"] for skill in catalogs["p5"]["skills"]}
            build = client.post("/api/records", headers=headers, json={
                "game": "p5", "kind": "build", "entity": "Alice",
                "title": "Original edition", "payload": {"skills": [allowed.json()[0]]},
            })
            assert build.status_code == 201

            # Edition-specific inheritance corrections are enforced in both
            # public allowed-skills and persisted personal builds.
            for version, entity, skill, expected in (
                ("p5", "Arsène", "Black Viper", True),
                ("p5r", "Arsène", "Black Viper", False),
                ("p5", "Satanael", "Black Viper", True),
                ("p5r", "Satan", "Black Viper", True),
                ("p5r", "Satanael", "Black Viper", True),
                ("p5", "Arsène", "Unshaken Will", False),
                ("p5", "Pixie", "Unshaken Will", False),
                ("p5", "Satanael", "Unshaken Will", True),
                ("p5", "Yamata-no-Orochi", "Unshaken Will", True),
                ("p5", "Asura-Ou", "Unshaken Will", True),
                ("p5", "Mada", "Unshaken Will", True),
                ("p5r", "Satanael", "Unshaken Will", False),
                ("p5r", "Asura", "Unshaken Will", True),
            ):
                skills = client.get(f"/api/games/{version}/allowed-skills", params={"target": entity})
                assert skills.status_code == 200
                assert (skill in skills.json()) is expected
            skill_builds = (
                ("p5", "Arsène", "Black Viper", 201),
                ("p5r", "Arsène", "Black Viper", 422),
                ("p5", "Arsène", "Unshaken Will", 422),
                ("p5", "Satanael", "Unshaken Will", 201),
                ("p5r", "Satanael", "Unshaken Will", 422),
                ("p5r", "Satan", "Black Viper", 201),
                ("p5r", "Asura", "Unshaken Will", 201),
            )
            for version, entity, skill, status in skill_builds:
                build = client.post("/api/records", headers=headers, json={
                    "game": version, "kind": "build", "entity": entity,
                    "title": skill, "payload": {"skills": [skill]},
                })
                assert build.status_code == status
            records_before = client.get("/api/records", headers=headers).json()
            assert len(records_before) == 3 + sum(status == 201 for _, _, _, status in skill_builds)

            with browser() as other:
                other_headers = register(other, "bob")
                assert "locale" not in other.get("/api/me", headers=other_headers).json()["preferences"]
                selected = other.patch("/api/me", headers=other_headers,
                                       json={"preferences": {"locale": "ko", "game": "p5"}})
                assert selected.status_code == 200
                assert selected.json()["preferences"]["locale"] == "ko"
                assert other.get("/api/records", headers=other_headers).json() == []
                for mark in marks.values():
                    path = "/api/records/" + mark["id"]
                    assert other.patch(path, json={"pinned": True}, headers=other_headers).status_code == 404
                    assert other.delete(path, headers=other_headers).status_code == 404

            # Reseeding Royal preserves every P5 source/rule/entity/skill/relation
            # and both users' account state. Recreate catalog cache as on restart.
            with sessions.begin() as db:
                seed(db)
                assert db.get(Edition, "p5").engine == "p5"
                assert version_rows(db, "p5") == before_p5
            catalog._published.cache_clear()
            assert client.get("/api/games/p5/catalog").json() == catalogs["p5"]
            assert client.get("/api/records", headers=headers).json() == records_before
            assert client.get("/api/me", headers=headers).json()["preferences"]["locale"] == "ja"

            # Simulate rolling the production registry back and restarting the
            # API; loaded catalog rows alone must not publish the edition.
            monkeypatch.delitem(catalog.ENGINES, "p5")
            catalog._published.cache_clear()
            available = {edition["id"]: edition["available"]
                         for edition in client.get("/api/games").json()}
            assert available["p5"] is False
            assert available["p5r"] is True
            assert client.get("/api/games/p5/catalog").status_code == 404
            assert client.patch("/api/me", headers=headers,
                                json={"preferences": {"game": "p5"}}).status_code == 422
            assert client.get("/api/games/p5r/catalog").status_code == 200
            assert client.get("/api/records", headers=headers).json() == records_before
    finally:
        catalog._published.cache_clear()
        engine.dispose()
