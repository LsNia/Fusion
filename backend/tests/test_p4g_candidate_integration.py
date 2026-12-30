"""Actual published Golden and prior editions, on fresh disposable migrated databases."""

import json
from itertools import permutations
from pathlib import Path
from time import perf_counter
from unittest.mock import Mock

import pytest
from alembic import command
from alembic.config import Config
from app import catalog, db as database_module, security
from app.catalog_models import Edition, Entity, LearnedSkill, Rules, Skill, Source, SpecialRecipe
from app.db import get_db, make_engine
from app.fusion_golden import GoldenFusion
from app.main import app
from app.seed import seed
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

ORIGIN = "https://compendium.example"
OWNER = "X-Velvet-Expected-User"
BACKEND = Path(__file__).resolve().parents[1]
PUBLISHED = ("p5r", "p5", "p3r")
GAMES = (*PUBLISHED, "p4g")
CATALOG_MODELS = (Entity, Skill, LearnedSkill, SpecialRecipe, Source, Rules)
WORLD = (
    "Izanagi", "Sandman", "Nata Taishi", "Girimehkala", "Norn", "Okuninushi",
    "Orthrus", "Kartikeya", "Mithra", "Tzitzimitl", "Cu Chulainn", "Legion",
)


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


def test_golden_missing_adapter_fails_closed_before_sql(monkeypatch):
    assert catalog.ENGINES["p4g"] is GoldenFusion
    monkeypatch.delitem(catalog.ENGINES, "p4g")
    db = Mock(spec=Session)
    with pytest.raises(ValueError, match="No registered adapter for edition p4g"):
        seed(db, edition="p4g")
    assert db.mock_calls == []


def test_golden_registered_but_unseeded_is_unavailable(tmp_path, monkeypatch):
    assert catalog.ENGINES["p4g"] is GoldenFusion
    engine = make_engine(f"sqlite:///{(tmp_path / 'golden_unseeded.db').as_posix()}")
    try:
        monkeypatch.setattr(database_module, "engine", engine)
        command.upgrade(Config(str(BACKEND / "alembic.ini")), "head")
        sessions = sessionmaker(bind=engine, expire_on_commit=False)
        with sessions.begin() as db:
            seed(db)
            assert db.get(Edition, "p4g").engine is None
            assert db.get(Rules, "p4g") is None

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
            assert available["p5r"] and not available["p4g"]
            assert client.get("/api/games/p4g/catalog").status_code == 404
            registered = client.post("/api/auth/register", json={
                "email": "unseeded@example.com",
                "password": "test-password-123",
                "display_name": "Unseeded",
            })
            assert registered.status_code == 201
            headers = {OWNER: registered.json()["id"]}
            denied = client.patch("/api/me", headers=headers, json={"preferences": {"game": "p4g"}})
            assert denied.status_code == 422
            assert client.patch("/api/me", headers=headers, json={"preferences": {"game": "p5r"}}).status_code == 200
    finally:
        catalog._published.cache_clear()
        engine.dispose()


def test_actual_golden_four_editions(tmp_path, monkeypatch):
    assert catalog.ENGINES["p4g"] is GoldenFusion
    engine = make_engine(f"sqlite:///{(tmp_path / 'golden_four_editions.db').as_posix()}")
    metrics = {}
    try:
        monkeypatch.setattr(database_module, "engine", engine)
        command.upgrade(Config(str(BACKEND / "alembic.ini")), "head")
        sessions = sessionmaker(bind=engine, expire_on_commit=False)
        with sessions.begin() as db:
            seed(db)
            seed(db, edition="p5")
            seed(db, edition="p3r")
            assert db.get(Edition, "p4g").engine is None
            assert db.get(Rules, "p4g") is None
            assert not catalog.edition_available(db.get(Edition, "p4g"), None, db)
            before_published = {game: version_rows(db, game) for game in PUBLISHED}
            started = perf_counter()
            seed(db, edition="p4g")
            metrics["golden_seed_preflight_and_write_s"] = round(perf_counter() - started, 3)
            assert all(version_rows(db, game) == before_published[game] for game in PUBLISHED)
            before_golden = version_rows(db, "p4g")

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
            assert available["p4"] is False
            catalogs, entities = {}, {}
            for game in GAMES:
                started = perf_counter()
                response = client.get(f"/api/games/{game}/catalog")
                if game == "p4g":
                    metrics["golden_cold_catalog_s"] = round(perf_counter() - started, 3)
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
            assert set(catalogs["p3r"]) == set(catalogs["p4g"]) == {"entities", "skills", "sources", "metadata"}
            metadata = catalogs["p4g"]["metadata"]
            snapshot = json.loads((BACKEND / "data" / "p4g.json").read_text(encoding="utf-8"))
            assert metadata == snapshot["rules"]["metadata"]
            assert metadata["default_persona"] == "Izanagi"
            assert metadata["affinity_elements"] == ["phys", "fire", "ice", "electric", "wind", "light", "dark", "almighty"]
            assert metadata["affinity_codes"]["s50"] == "neutral_50"
            assert metadata["max_ingredients"] == 12
            assert metadata["source_only"] == ["skill_cards", "fusion_forecast", "accidents"]
            assert not any(metadata["features"].values())
            assert metadata["inheritance_scope"] == "ordinary_native_donor"
            assert metadata["source_id"] in {source["id"] for source in catalogs["p4g"]["sources"]}
            assert len(entities["p4g"]) == 205 and len(catalogs["p4g"]["skills"]) == 277
            assert len(entities["p3r"]) == 194 and len(entities["p5"]) == 210 and len(entities["p5r"]) == 232
            assert all(not row["trait"] and not row["bonus_traits"] and not row["treasure"] and not row["dlc"]
                       for row in entities["p4g"].values())
            for name, level, codes in (
                ("Izanagi", 1, ["-", "-", "-", "rs", "wk", "s50", "nu", "-"]),
                ("Jack Frost", 16, ["-", "wk", "nu", "-", "-", "s50", "s50", "-"]),
                ("Izanagi-no-Okami", 91, ["rs", "rs", "rs", "rs", "rs", "s50", "s50", "-"]),
            ):
                assert entities["p4g"][name]["level"] == level
                assert entities["p4g"][name]["elems"] == codes

            def fuse(ingredients, **extra):
                return client.post("/api/games/p4g/fuse", json={"ingredients": list(ingredients), **extra})

            for ingredients, target, kind in (
                (["Fortuna", "Yoshitsune"], "Thor", "normal"),
                (["Fortuna", "Atropos"], "Lachesis", "normal"),
                (["Fortuna", "Atropos", "Yoshitsune"], "Surt", "normal"),
                (WORLD, "Izanagi-no-Okami", "special"),
            ):
                for pair in (ingredients, ingredients[::-1]):
                    direct = fuse(pair)
                    assert direct.status_code == 200, direct.text
                    assert direct.json()["result"] == target and direct.json()["kind"] == kind
            assert len(fuse(WORLD).json()["ingredients"]) == 12
            assert fuse(["Izanagi-no-Okami", "Izanagi"]).status_code == 422
            disputed = (
                ("Atavaka", "Chernobog"), ("Atavaka", "Seiten Taisei"),
                ("Atavaka", "Magatsu-Izanagi"),
            )
            for pair in disputed:
                for order in (pair, pair[::-1]):
                    uncertain = fuse(order)
                    assert uncertain.status_code == 422
                    assert uncertain.json() == {"detail": "This fusion result is not yet verified."}

            trio = ["Valkyrie", "Anzu", "Slime"]
            assert fuse(trio).json()["result"] == "Gurr"
            for aligned in permutations(zip(trio, (16, 15, 2), strict=True)):
                direct = fuse([name for name, _ in aligned], current_levels=[level for _, level in aligned])
                assert direct.status_code == 200
                assert direct.json()["result"] == "Taotie"
            for aligned in permutations(zip(trio, (15, 15, 2), strict=True)):
                direct = fuse([name for name, _ in aligned], current_levels=[level for _, level in aligned])
                assert direct.status_code == 200
                assert direct.json()["result"] == "Gurr"
            denied = fuse(trio, current_levels=[1, 15, 2])
            assert denied.status_code == 422
            assert denied.json() == {"detail": "Current levels cannot be lower than base levels."}
            denied = fuse(["Clotho", "Lachesis", "Atropos"], current_levels=[99, 99, 99])
            assert denied.status_code == 422
            assert denied.json() == {"detail": "Current levels apply only to ordinary three-Persona fusion."}
            for game in PUBLISHED:
                denied = client.post(f"/api/games/{game}/fuse", json={"ingredients": list(WORLD)})
                assert denied.status_code == 422
                assert denied.json() == {"detail": "Invalid request data."}
                assert isinstance(client.get(f"/api/games/{game}/recipes", params={"target": "Jack Frost"}).json(), list)

            def page(target, offset=0, limit=100):
                response = client.get("/api/games/p4g/recipes", params={"target": target, "offset": offset, "limit": limit})
                assert response.status_code == 200
                result = response.json()
                assert result["basis"] == "base_levels"
                assert result["offset"] == offset and result["limit"] == limit
                assert len(result["recipes"]) == min(limit, max(0, result["total"] - offset))
                assert result["next_offset"] == (
                    offset + len(result["recipes"]) if offset + len(result["recipes"]) < result["total"] else None
                )
                return result

            first = page("Thor")
            assert first["total"] == 18064
            second = page("Thor", 100)
            assert second["total"] == first["total"]
            assert not ({tuple(r["ingredients"]) for r in first["recipes"]} &
                        {tuple(r["ingredients"]) for r in second["recipes"]})
            last = page("Thor", first["total"] - 1)
            assert last["next_offset"] is None and len(last["recipes"]) == 1
            owned = {"Throne", "Uriel", "Yoshitsune"}
            assert set(last["recipes"][0]["ingredients"]) == owned
            assert page("Thor", first["total"] + 1)["recipes"] == []
            assert page("Izanagi-no-Okami")["recipes"][0]["kind"] == "special"

            # Independent Manual policy oracle on the entire compact target
            # index, never just the first API page.
            fusion = catalog._published(engine, "p4g").fusion
            assert isinstance(fusion, GoldenFusion)
            rows = fusion.recipes["Thor"]
            assert len(rows) == first["total"]
            assert sum(len(recipes) for recipes in fusion.recipes.values()) == 1326979
            assert not ({frozenset(pair) for pair in disputed} &
                        {frozenset(recipe.ingredients) for recipe in rows if len(recipe.ingredients) == 2})
            levels = {name: entry["level"] for name, entry in entities["p4g"].items()}
            body = {"target": "Thor", "owned": sorted(owned), "lineage": ["Thor"], "mode": "progression"}
            eligible = [
                recipe for recipe in rows if all(
                    name in owned or name != "Thor" and levels[name] < levels["Thor"]
                    for name in recipe.ingredients
                )
            ]

            def score(recipe):
                missing = [entities["p4g"][name] for name in recipe.ingredients if name not in owned]
                return (max((entry["level"] for entry in missing), default=0),
                        sum(entry["level"] for entry in missing),
                        sum(sum(entry["stats"]) for entry in missing), len(missing))

            expected = min(eligible, key=score)
            started = perf_counter()
            preferred = client.post("/api/games/p4g/recipes/preferred", json=body)
            metrics["golden_preferred_full_index_s"] = round(perf_counter() - started, 3)
            assert preferred.status_code == 200
            assert preferred.json()["basis"] == "base_levels"
            assert preferred.json()["eligible_total"] == len(eligible) == 2142
            assert preferred.json()["recipe"]["ingredients"] == list(expected.ingredients)
            assert preferred.json()["recipe"] == last["recipes"][0]
            assert preferred.json()["recipe"] not in first["recipes"]

            def optimize(target, mode, supplied=()):
                started = perf_counter()
                response = client.post("/api/games/p4g/optimize", json={
                    "target": target, "owned": list(supplied), "mode": mode,
                })
                metrics[f"golden_optimize_{target}_{mode}_s"] = round(perf_counter() - started, 3)
                assert response.status_code == 200, response.text
                plan = response.json()
                assert plan["operations"] == len(plan["steps"])
                available = set(supplied) | set(plan["missing"])
                for step in plan["steps"]:
                    assert set(step["ingredients"]) <= available
                    assert fuse(step["ingredients"]).json()["result"] == step["result"]
                    if mode == "progression":
                        assert all(name in supplied or levels[name] < levels[step["result"]]
                                   for name in step["ingredients"])
                    available.add(step["result"])
                assert target in available
                return plan

            assert set(optimize("Gurr", "classic")["missing"]) == {"Pale Rider", "Take-Minakata"}
            assert set(optimize("Gurr", "progression")["missing"]) == {"Forneus", "Slime", "Ukobach"}
            for mode in ("classic", "progression"):
                world_plan = optimize("Izanagi-no-Okami", mode)
                assert world_plan["steps"][-1]["kind"] == "special"
                assert set(world_plan["steps"][-1]["ingredients"]) == set(WORLD)
            no_route = client.post("/api/games/p4g/optimize", json={
                "target": "Pixie", "owned": [], "mode": "progression",
            })
            assert no_route.status_code == 422
            assert no_route.json() == {"detail": "No lower-level fusion route is available."}

            for game, entity, skill, expected in (
                ("p4g", "Satan", "Black Viper", True),
                ("p4g", "Izanagi", "Black Viper", False),
                ("p4g", "Helel", "Morning Star", True),
                ("p4g", "Izanagi", "Morning Star", False),
                ("p4g", "Asura", "Unshaken Will", True),
                ("p4g", "Izanagi", "Unshaken Will", False),
                ("p4g", "Alice", "Die for Me!", True),
                ("p4g", "Yoshitsune", "Heat Riser", True),
                ("p4g", "Izanagi", "Heat Riser", False),
                ("p4g", "Jack Frost", "Agi", False),
                ("p4g", "Izanagi-no-Okami", "Agi", True),
                ("p3r", "Orpheus", "Unshaken Will", True),
                ("p5", "Arsène", "Black Viper", True),
                ("p5r", "Arsène", "Black Viper", False),
            ):
                response = client.get(f"/api/games/{game}/allowed-skills", params={"target": entity})
                assert response.status_code == 200
                assert (skill in response.json()) is expected

            headers = register(client, "alice")
            marks, plans = {}, {}
            for game in ("p4g", "p3r", "p5", "p5r"):
                preferences = {"game": game, "locale": "ja"} if game == "p4g" else {"game": game}
                selected = client.patch("/api/me", headers=headers, json={"preferences": preferences})
                assert selected.status_code == 200
                assert selected.json()["preferences"]["game"] == game
                assert selected.json()["preferences"]["locale"] == "ja"
                mark = {"game": game, "kind": "owned", "entity": "Jack Frost"}
                created = client.post("/api/records", headers=headers, json=mark)
                assert created.status_code == 201
                marks[game] = created.json()
                assert client.post("/api/records", headers=headers, json=mark).status_code == 409
                plan = {"game": game, "kind": "plan", "entity": "Jack Frost", "title": "Shared plan",
                        "payload": {"owned": ["Jack Frost"], "mode": "progression"}}
                created = client.post("/api/records", headers=headers, json=plan)
                assert created.status_code == 201
                plans[game] = created.json()
                assert client.post("/api/records", headers=headers, json=plan).status_code == 409
            assert len({record["id"] for record in [*marks.values(), *plans.values()]}) == 8

            for entity, skill, status in (
                ("Satan", "Black Viper", 201),
                ("Izanagi", "Black Viper", 422),
                ("Asura", "Unshaken Will", 201),
                ("Izanagi", "Unshaken Will", 422),
                ("Izanagi-no-Okami", "Agi", 201),
            ):
                response = client.post("/api/records", headers=headers, json={
                    "game": "p4g", "kind": "build", "entity": entity, "title": skill,
                    "payload": {"skills": [skill]},
                })
                assert response.status_code == status
            records_before = client.get("/api/records", headers=headers).json()
            assert len(records_before) == 11

            with browser() as other:
                other_headers = register(other, "bob")
                selected = other.patch("/api/me", headers=other_headers,
                                       json={"preferences": {"game": "p4g", "locale": "ko"}})
                assert selected.status_code == 200 and selected.json()["preferences"]["locale"] == "ko"
                assert other.get("/api/records", headers=other_headers).json() == []
                assert other.patch("/api/me", headers=headers,
                                   json={"preferences": {"locale": "en"}}).status_code == 412
                for record in [*marks.values(), *plans.values()]:
                    path = "/api/records/" + record["id"]
                    assert other.patch(path, json={"pinned": True}, headers=other_headers).status_code == 404
                    assert other.delete(path, headers=other_headers).status_code == 404

            with sessions.begin() as db:
                seed(db)
                seed(db, edition="p5")
                seed(db, edition="p3r")
                assert version_rows(db, "p4g") == before_golden
                assert db.get(Edition, "p4g").engine == "p4g"
            catalog._published.cache_clear()
            assert client.get("/api/games/p4g/catalog").json() == catalogs["p4g"]
            assert client.get("/api/records", headers=headers).json() == records_before
            assert client.get("/api/me", headers=headers).json()["preferences"]["locale"] == "ja"

            monkeypatch.delitem(catalog.ENGINES, "p4g")
            catalog._published.cache_clear()
            enabled = {game["id"]: game["available"] for game in client.get("/api/games").json()}
            assert not enabled["p4g"] and all(enabled[game] for game in PUBLISHED)
            assert client.get("/api/games/p4g/catalog").status_code == 404
            assert client.patch("/api/me", headers=headers,
                                json={"preferences": {"game": "p4g"}}).status_code == 422
            assert client.get("/api/records", headers=headers).json() == records_before
            with sessions.begin() as db:
                assert version_rows(db, "p4g") == before_golden
    finally:
        catalog._published.cache_clear()
        engine.dispose()
        print("P4G isolated API timings:", json.dumps(metrics, sort_keys=True))
