"""Actual Reload, Royal and original P5 on a disposable migrated DB."""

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
from app.fusion_reload import ReloadFusion
from app.fusion_vanilla import VanillaFusion
from app.main import app
from app.seed import seed
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

ORIGIN = "https://compendium.example"
OWNER = "X-Velvet-Expected-User"
BACKEND = Path(__file__).resolve().parents[1]
GAMES = ("p5r", "p5", "p3r")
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


def test_registered_reload_requires_own_data_and_adapter(tmp_path, monkeypatch):
    assert catalog.ENGINES["p3r"] is ReloadFusion
    engine = make_engine(f"sqlite:///{(tmp_path / 'without_reload.db').as_posix()}")
    try:
        monkeypatch.setattr(database_module, "engine", engine)
        command.upgrade(Config(str(BACKEND / "alembic.ini")), "head")
        sessions = sessionmaker(bind=engine, expire_on_commit=False)
        with sessions.begin() as db:
            seed(db)
            seed(db, edition="p5")
            assert db.get(Edition, "p3r").engine is None
            assert db.get(Rules, "p3r") is None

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
            assert not available["p3r"] and available["p5"] and available["p5r"]
            assert client.get("/api/games/p3r/catalog").status_code == 404
            assert client.post("/api/games/p3r/fuse", json={"ingredients": ["Apsaras", "Silky"]}).status_code == 404
            registered = client.post("/api/auth/register", json={
                "email": "alice@example.com", "password": "test-password-123", "display_name": "Alice",
            })
            assert registered.status_code == 201
            headers = {OWNER: registered.json()["id"]}
            assert client.patch("/api/me", headers=headers,
                                json={"preferences": {"game": "p3r"}}).status_code == 422
        monkeypatch.delitem(catalog.ENGINES, "p3r")
        db = Mock(spec=Session)
        with pytest.raises(ValueError, match="No registered adapter for edition p3r"):
            seed(db, edition="p3r")
        assert db.mock_calls == []
    finally:
        catalog._published.cache_clear()
        engine.dispose()


def test_actual_reload_and_triple_edition_isolation(tmp_path, monkeypatch):
    # Exercise the actual production registry on a fresh migrated DB, not the
    # user's database or an injected candidate adapter.
    assert catalog.ENGINES["p3r"] is ReloadFusion
    engine = make_engine(f"sqlite:///{(tmp_path / 'triple_edition.db').as_posix()}")
    try:
        monkeypatch.setattr(database_module, "engine", engine)
        command.upgrade(Config(str(BACKEND / "alembic.ini")), "head")
        sessions = sessionmaker(bind=engine, expire_on_commit=False)
        with sessions.begin() as db:
            seed(db)
            seed(db, edition="p5")
            assert db.get(Edition, "p3r").engine is None
            assert db.get(Rules, "p3r") is None
            assert not catalog.edition_available(db.get(Edition, "p3r"), None, db)
            seed(db, edition="p3r")
            assert isinstance(catalog.read_snapshot(db, "p5r").fusion, RoyalFusion)
            assert isinstance(catalog.read_snapshot(db, "p5").fusion, VanillaFusion)
            assert isinstance(catalog.read_snapshot(db, "p3r").fusion, ReloadFusion)
            before_reload = version_rows(db, "p3r")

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
            assert "locale" not in response.json()["preferences"]
            return {OWNER: response.json()["id"]}

        with browser() as client:
            response = client.get("/api/health")
            assert response.status_code == 200 and response.json() == {"status": "ok"}
            response = client.get("/api/games")
            available = {edition["id"]: edition["available"] for edition in response.json()}
            assert all(available[game] for game in GAMES)
            assert available["p3"] is False and available["p3-fes"] is False
            catalogs, entities = {}, {}
            for game in GAMES:
                response = client.get(f"/api/games/{game}/catalog")
                assert response.status_code == 200
                payload = response.json()
                catalogs[game] = payload
                entities[game] = {entry["name"]: entry for entry in payload["entities"]}
                source_ids = {source["id"] for source in payload["sources"]}
                assert source_ids
                assert all(entry["source_id"] in source_ids for entry in payload["entities"])
                assert all(skill["source_id"] in source_ids for skill in payload["skills"])
                assert all(set(entry.get("condition_source_ids", [])) <= source_ids
                           for entry in payload["entities"])
                assert all(entry["name_ja_source_id"] in source_ids for entry in payload["entities"]
                           if entry.get("name_ja"))

            assert set(catalogs["p5r"]) == set(catalogs["p5"]) == {"entities", "skills", "sources"}
            assert set(catalogs["p3r"]) == {"entities", "skills", "sources", "metadata"}
            metadata = catalogs["p3r"]["metadata"]
            snapshot = json.loads((BACKEND / "data" / "p3r.json").read_text(encoding="utf-8"))
            assert metadata == snapshot["rules"]["metadata"]
            assert metadata["source_id"] in {source["id"] for source in catalogs["p3r"]["sources"]}
            assert metadata["default_persona"] == "Orpheus"
            assert metadata["affinity_elements"] == [
                "slash", "strike", "pierce", "fire", "ice", "electric", "wind", "light", "dark", "almighty",
            ]
            assert metadata["affinity_codes"] == {
                "-": "neutral", "wk": "weak", "rs": "resist", "nu": "null", "rp": "repel", "ab": "drain",
            }
            assert metadata["skill_elements"] == metadata["affinity_elements"] + [
                "ailment", "healing", "support", "passive",
            ]
            assert metadata["features"] == {
                "traits": False, "treasures": False, "skill_cards": False, "heart_items": False, "theurgy": False,
            }
            assert metadata["source_only"] == ["heart_items", "skill_cards", "theurgy"]
            assert metadata["inheritance_scope"] == "ordinary_native_donor"
            assert len(entities["p3r"]) == 194 and len(catalogs["p3r"]["skills"]) == 333
            assert len(entities["p5"]) == 210 and len(entities["p5r"]) == 232
            assert all(not row["trait"] and not row["bonus_traits"] and not row["treasure"]
                       for row in entities["p3r"].values())
            assert entities["p3r"]["Orpheus"]["level"] == 1
            assert entities["p3r"]["Jack Frost"]["level"] == 8

            # Independent Reload roster confirms the nine damage affinities;
            # the tenth Almighty position is explicitly carried by the pinned data.
            for name, reference in (
                ("Orpheus", {"slash": "-", "strike": "-", "pierce": "-", "fire": "rs", "ice": "-",
                             "electric": "wk", "wind": "-", "light": "-", "dark": "wk"}),
                ("Jack Frost", {"slash": "-", "strike": "-", "pierce": "-", "fire": "wk", "ice": "nu",
                                "electric": "-", "wind": "-", "light": "-", "dark": "-"}),
            ):
                affinity = dict(zip(metadata["affinity_elements"], entities["p3r"][name]["elems"], strict=True))
                assert {key: affinity[key] for key in reference} == reference
                assert affinity["almighty"] == "-"

            # Source-supported ordinary, same-arcana, upper-rank saturation
            # and two-ingredient special rules in Reload's own adapter.
            for ingredients, target, kind in (
                (["Apsaras", "Silky"], "Jack Frost", "normal"),
                (["Jack Frost", "Jack-o'-Lantern"], "Nekomata", "normal"),
                (["Saturnus", "Odin"], "Daisoujou", "normal"),
                (["Orpheus", "Thanatos"], "Messiah", "special"),
            ):
                for pair in (ingredients, ingredients[::-1]):
                    direct = client.post("/api/games/p3r/fuse", json={"ingredients": pair})
                    assert direct.status_code == 200
                    assert direct.json()["result"] == target and direct.json()["kind"] == kind
                reverse = client.get("/api/games/p3r/recipes", params={"target": target})
                assert reverse.status_code == 200
                assert any(set(recipe["ingredients"]) == set(ingredients) for recipe in reverse.json())
            assert client.post("/api/games/p3r/fuse", json={
                "ingredients": ["Apsaras", "Silky"], "level": 99,
            }).json()["result"] == "Jack Frost"
            assert client.post("/api/games/p3r/fuse", json={"ingredients": ["Pisaca", "Nidhoggr"]}).status_code == 422
            assert client.post("/api/games/p3r/fuse", json={"ingredients": ["Orpheus", "Apsaras", "Pixie"]}).status_code == 422

            # A high-level missing ingredient is never used by progression mode,
            # while already-available higher levels remain valid leaves.
            classic = client.post("/api/games/p3r/optimize", json={"target": "Orpheus", "owned": []})
            assert classic.status_code == 200 and classic.json()["operations"] > 0
            blocked = client.post("/api/games/p3r/optimize", json={
                "target": "Orpheus", "owned": [], "mode": "progression",
            })
            assert blocked.status_code == 422
            assert blocked.json() == {"detail": "No lower-level fusion route is available."}
            owned = ["Slime", "Legion"]
            supplied = client.post("/api/games/p3r/optimize", json={
                "target": "Orpheus", "owned": owned, "mode": "progression",
            })
            assert supplied.status_code == 200
            assert supplied.json()["missing"] == [] and supplied.json()["operations"] == 1
            assert set(supplied.json()["steps"][0]["ingredients"]) == set(owned)
            safe = client.post("/api/games/p3r/optimize", json={
                "target": "Jack Frost", "owned": ["Apsaras", "Silky"], "mode": "progression",
            })
            assert safe.status_code == 200
            assert safe.json()["missing"] == [] and safe.json()["operations"] == 1

            for game, entity, skill, expected in (
                ("p3r", "Jack Frost", "Bufu", True),
                ("p3r", "Jack Frost", "Agi", False),
                ("p3r", "Futsunushi", "Power Slash", True),
                ("p3r", "Futsunushi", "Megido", True),
                ("p3r", "Futsunushi", "Agi", False),
                ("p3r", "Futsunushi", "Dia", False),
                ("p3r", "Orpheus", "Unshaken Will", True),
                ("p3r", "Orpheus", "Black Viper", False),
                ("p3r", "Satan", "Black Viper", True),
                ("p3r", "Alice", "Die For Me!", True),
                ("p3r", "Cendrillon", "Slash Driver", True),
                ("p5", "Arsène", "Black Viper", True),
                ("p5r", "Arsène", "Black Viper", False),
                ("p5", "Arsène", "Unshaken Will", False),
            ):
                response = client.get(f"/api/games/{game}/allowed-skills", params={"target": entity})
                assert response.status_code == 200
                assert (skill in response.json()) is expected
            skill_names = {skill["name"] for skill in catalogs["p3r"]["skills"]}
            assert not {"Jack Brothers", "Cadenza", "Scarlet Havoc", "Magic Mastery", "Almighty Amp"} & skill_names
            assert all(0 <= level <= 99 for entry in entities["p3r"].values()
                       for level in entry["skills"].values())
            # No Treasure Demon or other-edition Persona is substituted.
            assert client.get("/api/games/p3r/recipes", params={"target": "Regent"}).status_code == 404
            assert client.post("/api/games/p3r/fuse", json={"ingredients": ["Jack Frost", "Regent"]}).status_code == 422
            assert client.get("/api/games/p5/recipes", params={"target": "Orpheus Telos"}).status_code == 404
            assert client.get("/api/games/p5r/recipes", params={"target": "Orpheus Telos"}).status_code == 404

            headers = register(client, "alice")
            marks, plans = {}, {}
            for game in ("p3r", "p5", "p5r"):
                preferences = {"game": game, "locale": "ja"} if game == "p3r" else {"game": game}
                selected = client.patch("/api/me", headers=headers, json={"preferences": preferences})
                assert selected.status_code == 200
                assert selected.json()["preferences"]["game"] == game
                assert selected.json()["preferences"]["locale"] == "ja"
                mark = {"game": game, "kind": "owned", "entity": "Jack Frost"}
                created = client.post("/api/records", headers=headers, json=mark)
                assert created.status_code == 201
                marks[game] = created.json()
                assert client.post("/api/records", headers=headers, json=mark).status_code == 409
                plan = {
                    "game": game, "kind": "plan", "entity": "Jack Frost",
                    "title": "Shared plan", "payload": {"owned": ["Jack Frost"], "mode": "progression"},
                }
                created = client.post("/api/records", headers=headers, json=plan)
                assert created.status_code == 201
                plans[game] = created.json()
                assert created.json()["payload"]["mode"] == "progression"
                assert client.post("/api/records", headers=headers, json=plan).status_code == 409
            assert len({record["id"] for record in [*marks.values(), *plans.values()]}) == 6

            builds = (
                ("p3r", "Satan", "Black Viper", 201),
                ("p3r", "Orpheus", "Black Viper", 422),
                ("p3r", "Orpheus", "Unshaken Will", 201),
                ("p3r", "Orpheus", "Jack Brothers", 422),
                ("p3r", "Jack Frost", "Agi", 422),
                ("p5", "Arsène", "Black Viper", 201),
                ("p5r", "Arsène", "Black Viper", 422),
            )
            for game, persona, skill, status in builds:
                response = client.post("/api/records", headers=headers, json={
                    "game": game, "kind": "build", "entity": persona, "title": skill,
                    "payload": {"skills": [skill]},
                })
                assert response.status_code == status
            assert client.post("/api/records", headers=headers, json={
                "game": "p3r", "kind": "owned", "entity": "Regent",
            }).status_code == 422
            assert client.post("/api/records", headers=headers, json={
                "game": "p5r", "kind": "owned", "entity": "Orpheus Telos",
            }).status_code == 422
            records_before = client.get("/api/records", headers=headers).json()
            assert len(records_before) == 6 + sum(status == 201 for _, _, _, status in builds)

            with browser() as other:
                other_headers = register(other, "bob")
                selected = other.patch("/api/me", headers=other_headers,
                                       json={"preferences": {"game": "p3r", "locale": "ko"}})
                assert selected.status_code == 200
                assert selected.json()["preferences"]["locale"] == "ko"
                assert other.get("/api/records", headers=other_headers).json() == []
                for record in [*marks.values(), *plans.values()]:
                    path = "/api/records/" + record["id"]
                    assert other.patch(path, json={"pinned": True}, headers=other_headers).status_code == 404
                    assert other.delete(path, headers=other_headers).status_code == 404

            # Both published editions may be reseeded together without changing
            # any Reload row, its metadata or personal records.
            with sessions.begin() as db:
                seed(db)
                seed(db, edition="p5")
                assert version_rows(db, "p3r") == before_reload
                assert db.get(Edition, "p3r").engine == "p3r"
            catalog._published.cache_clear()
            assert client.get("/api/games/p3r/catalog").json() == catalogs["p3r"]
            assert client.get("/api/records", headers=headers).json() == records_before
            assert client.get("/api/me", headers=headers).json()["preferences"]["locale"] == "ja"

            # Simulate rolling the production registry back and restarting the
            # API; catalog rows and accounts remain intact but Reload is unavailable.
            monkeypatch.delitem(catalog.ENGINES, "p3r")
            catalog._published.cache_clear()
            available = {game["id"]: game["available"] for game in client.get("/api/games").json()}
            assert not available["p3r"] and available["p5"] and available["p5r"]
            assert client.get("/api/games/p3r/catalog").status_code == 404
            assert client.patch("/api/me", headers=headers,
                                json={"preferences": {"game": "p3r"}}).status_code == 422
            assert client.get("/api/games/p5r/catalog").status_code == 200
            assert client.get("/api/games/p5/catalog").status_code == 200
            assert client.get("/api/records", headers=headers).json() == records_before
            with sessions.begin() as db:
                assert version_rows(db, "p3r") == before_reload
    finally:
        catalog._published.cache_clear()
        engine.dispose()
