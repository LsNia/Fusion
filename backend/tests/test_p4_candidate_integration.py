"""Five-edition production registry gate on disposable migrated databases."""
import json
import sys
from copy import deepcopy
from itertools import permutations
from pathlib import Path
from time import perf_counter

import pytest
from alembic import command
from alembic.config import Config
from app import catalog, db as database_module, security, seed as loader
from app.catalog_models import Edition, Entity, LearnedSkill, Rules, Skill, Source, SpecialRecipe
from app.db import get_db, make_engine
from app.fusion_p4 import Persona4Fusion
from app.main import app
from app.models import Record, User
from fastapi.testclient import TestClient
from sqlalchemy import event, func, select
from sqlalchemy.orm import sessionmaker

ORIGIN = "https://compendium.example"
OWNER = "X-Velvet-Expected-User"
BACKEND = Path(__file__).resolve().parents[1]
PUBLISHED = ("p5r", "p5", "p3r", "p4g")
EDITION_IDS = (*PUBLISHED, "p4")
COUNTS = dict(zip(EDITION_IDS, (232, 210, 194, 205, 187), strict=True))
MODELS = (Entity, Skill, LearnedSkill, SpecialRecipe, Source, Rules)
WORLD = (
    "Izanagi", "Sandman", "Nata Taishi", "Girimehkala", "Norn", "Okuninushi",
    "Orthrus", "Kartikeya", "Mithra", "Tzitzimitl", "Cu Chulainn", "Legion",
)
UNVERIFIED = ("Ukobach", "Omoikane", "Taotie")


def edition_rows(db, game):
    return {
        model.__tablename__: sorted(
            json.dumps(dict(row), ensure_ascii=False, sort_keys=True)
            for row in db.execute(select(model.__table__).where(model.version == game)).mappings()
        )
        for model in MODELS
    }


@pytest.fixture
def database(tmp_path, monkeypatch):
    # Exercise the actual production binding, not a test-only registration.
    assert catalog.ENGINES["p4"] is Persona4Fusion
    engine = make_engine(f"sqlite:///{(tmp_path / 'p4_five_editions.db').as_posix()}")
    catalog._published.cache_clear()
    try:
        monkeypatch.setattr(database_module, "engine", engine)
        command.upgrade(Config(str(BACKEND / "alembic.ini")), "head")
        sessions = sessionmaker(bind=engine, expire_on_commit=False)
        monkeypatch.setattr(loader, "SessionLocal", sessions)

        def test_db():
            with sessions() as db:
                yield db

        monkeypatch.setitem(app.dependency_overrides, get_db, test_db)
        monkeypatch.setattr(security, "limiter", security.RateLimiter())
        monkeypatch.setattr(security, "COOKIE_SECURE", True)
        monkeypatch.setattr(security, "ALLOWED_ORIGINS", {ORIGIN})
        yield engine, sessions
    finally:
        catalog._published.cache_clear()
        engine.dispose()


def browser():
    return TestClient(app, base_url=ORIGIN, headers={"X-Velvet": "1", "Origin": ORIGIN})


def register(client, name):
    response = client.post("/api/auth/register", json={
        "email": f"{name}@example.com", "password": "test-password-123", "display_name": name,
    })
    assert response.status_code == 201
    return {OWNER: response.json()["id"]}


def availability(client):
    response = client.get("/api/games")
    assert response.status_code == 200
    return {edition["id"]: edition["available"] for edition in response.json()}


def test_actual_p4_five_editions(database, monkeypatch):
    engine, sessions = database
    metrics = {}
    snapshot = json.loads((BACKEND / "data" / "p4.json").read_text(encoding="utf-8"))
    try:
        with sessions.begin() as db:
            for game in PUBLISHED:
                loader.seed(db, edition=game)
            assert db.get(Edition, "p4").engine is None
            assert db.get(Rules, "p4") is None
            before = {game: edition_rows(db, game) for game in PUBLISHED}

        with browser() as client:
            assert client.get("/api/health").json() == {"status": "ok"}
            enabled = availability(client)
            assert all(enabled[game] for game in PUBLISHED) and not enabled["p4"]
            assert client.get("/api/games/p4/catalog").status_code == 404
            headers = register(client, "alice")
            assert client.patch("/api/me", headers=headers, json={"preferences": {"game": "p4"}}).status_code == 422

            catalogs = {}
            started = perf_counter()
            for game in PUBLISHED:
                response = client.get(f"/api/games/{game}/catalog")
                assert response.status_code == 200
                catalogs[game] = response.json()
            metrics["four_existing_cold_catalogs_s"] = round(perf_counter() - started, 3)
            assert catalog._published.cache_info().currsize == 4

            with sessions.begin() as db:
                started = perf_counter()
                loader.seed(db, edition="p4")
                metrics["p4_seed_preflight_write_s"] = round(perf_counter() - started, 3)
                assert {game: edition_rows(db, game) for game in PUBLISHED} == before
                p4_rows = edition_rows(db, "p4")
            assert all(availability(client)[game] for game in EDITION_IDS)

            started = perf_counter()
            response = client.get("/api/games/p4/catalog")
            metrics["p4_cold_catalog_s"] = round(perf_counter() - started, 3)
            assert response.status_code == 200
            catalogs["p4"] = response.json()
            cache_before = catalog._published.cache_info()
            assert cache_before.currsize == 5 <= cache_before.maxsize
            started = perf_counter()
            for _ in range(2):
                for game in EDITION_IDS:
                    assert client.get(f"/api/games/{game}/catalog").json() == catalogs[game]
            metrics["five_edition_two_warm_cycles_s"] = round(perf_counter() - started, 3)
            cache_after = catalog._published.cache_info()
            assert cache_after.misses == cache_before.misses
            assert cache_after.hits == cache_before.hits + 10

            entities = {game: {row["name"]: row for row in data["entities"]} for game, data in catalogs.items()}
            for game, expected in COUNTS.items():
                assert len(entities[game]) == expected
                source_ids = {row["id"] for row in catalogs[game]["sources"]}
                assert source_ids
                assert all(row["source_id"] in source_ids and set(row.get("condition_source_ids", [])) <= source_ids
                           for row in entities[game].values())
                assert all(row["source_id"] in source_ids for row in catalogs[game]["skills"])
                assert all(row["name_ja_source_id"] in source_ids for row in entities[game].values() if row.get("name_ja"))
            assert set(catalogs["p5"]) == set(catalogs["p5r"]) == {"entities", "skills", "sources"}
            assert set(catalogs["p3r"]) == set(catalogs["p4g"]) == set(catalogs["p4"]) == {"entities", "skills", "sources", "metadata"}
            metadata = catalogs["p4"]["metadata"]
            assert metadata == snapshot["rules"]["metadata"]
            assert metadata["default_persona"] == "Izanagi"
            assert metadata["affinity_elements"] == ["phys", "fire", "ice", "electric", "wind", "light", "dark", "almighty"]
            assert metadata["affinity_codes"]["s50"] == "neutral_50"
            assert metadata["max_ingredients"] == 12 and not any(metadata["features"].values())
            assert metadata["source_only"] == ["fusion_forecast", "accidents", "randomized_inheritance"]
            assert metadata["inheritance_scope"] == "ordinary_native_donor"
            assert "randomized_inheritance" not in catalogs["p4g"]["metadata"]["features"]
            assert len(catalogs["p4"]["skills"]) == 275 and len(catalogs["p4"]["sources"]) == 51
            assert len({field for row in entities["p4"].values() for field in row["skills"]}) == 275
            assert sum(len(row["skills"]) for row in entities["p4"].values()) == 1276
            assert entities["p4"]["Izanagi"]["elems"] == ["-", "-", "-", "rs", "wk", "s50", "nu", "-"]
            assert entities["p4"]["Izanagi"]["stats"] == [3, 2, 2, 3, 2]
            assert entities["p4"]["Ishtar"]["skills"]["Maziodyne"] == 72
            assert entities["p4g"]["Ishtar"]["skills"]["Maziodyne"] == 73
            assert entities["p4"]["Fortuna"]["skills"]["Auto-Sukukaja"] == 39
            assert entities["p4g"]["Fortuna"]["skills"]["Auto-Sukukaja"] == 40
            assert entities["p4"]["Fortuna"]["skills"]["Wind Boost"] == 40
            assert entities["p4g"]["Fortuna"]["skills"]["Wind Boost"] == 41
            skills = {game: {row["name"]: row for row in catalogs[game]["skills"]} for game in ("p4", "p4g")}
            for name, ps2, golden in (("Megido", "18 SP", "15 SP"), ("Megidola", "32 SP", "24 SP"),
                                      ("Black Viper", "64 SP", "48 SP"), ("Morning Star", "72 SP", "55 SP")):
                assert skills["p4"][name]["cost"] == ps2 and skills["p4g"][name]["cost"] == golden

            def fuse(names, game="p4", **extra):
                return client.post(f"/api/games/{game}/fuse", json={"ingredients": list(names), **extra})

            def require_fuse(names, target, game="p4", **extra):
                direct = fuse(names, game, **extra)
                assert direct.status_code == 200, direct.text
                assert direct.json()["result"] == target
                return direct.json()

            for names, target in (
                (("Attis", "Isis"), "Vishnu"), (("Futsunushi", "Satan"), "Vishnu"),
                (("Mada", "Isis"), "Sraosha"), (("Sandalphon", "Helel"), "Odin"),
                (("Cu Chulainn", "Gorgon", "Yatsufusa"), "Kali"),
            ):
                for order in permutations(names):
                    require_fuse(order, target)
            require_fuse(("Jack Frost", "Narcissus"), "King Frost", "p4g")
            assert fuse(("Jack Frost", "Narcissus")).status_code == 422

            trio = ("Valkyrie", "Anzu", "Slime")
            require_fuse(trio, "Anubis")
            require_fuse(trio, "Gurr", "p4g")
            for lv, target in (((15, 15, 2), "Anubis"), ((16, 15, 2), "Taotie")):
                for aligned in permutations(zip(trio, lv, strict=True)):
                    require_fuse([name for name, _ in aligned], target, current_levels=[level for _, level in aligned])
            # Base-level uncertainty is explicit and order-invariant; actual
            # current-level leader changes produce independently known results.
            for names in permutations(UNVERIFIED):
                denied = fuse(names)
                assert denied.status_code == 422 and denied.json() == {"detail": "This fusion result is not yet verified."}
            for lv, target in (((3, 7, 35), None), ((3, 36, 35), "Ares"), ((36, 7, 35), "Power")):
                for aligned in permutations(zip(UNVERIFIED, lv, strict=True)):
                    names, levels = zip(*aligned, strict=True)
                    if target is None:
                        denied = fuse(names, current_levels=list(levels))
                        assert denied.status_code == 422 and denied.json() == {"detail": "This fusion result is not yet verified."}
                    else:
                        require_fuse(names, target, current_levels=list(levels))
            require_fuse(UNVERIFIED, "High Pixie", "p4g")

            for special in snapshot["specials"]:
                target = special["result"]
                for names in (special["ingredients"], special["ingredients"][::-1]):
                    assert require_fuse(names, target)["kind"] == "special"
                if len(special["ingredients"]) == 3:
                    denied = fuse(special["ingredients"], current_levels=[99, 99, 99])
                    assert denied.status_code == 422
                    assert denied.json() == {"detail": "Current levels apply only to ordinary three-Persona fusion."}
            assert len(require_fuse(WORLD, "Izanagi-no-Okami")["ingredients"]) == 12
            assert fuse(("Izanagi-no-Okami", "Izanagi")).status_code == 422
            denied = fuse(trio, current_levels=[1, 15, 2])
            assert denied.status_code == 422 and denied.json() == {"detail": "Current levels cannot be lower than base levels."}
            for extra in ({"current_levels": [True, 15, 2]}, {"current_levels": [16, 15]},
                          {"current_levels": [16, 15, 100]}, {"level": 16}, {"level": 16, "current_levels": [16, 15, 2]}):
                assert fuse(trio, **extra).status_code == 422
            for game in ("p5r", "p5", "p3r"):
                for denied in (fuse(WORLD, game), fuse(trio, game, current_levels=[16, 15, 2])):
                    assert denied.status_code == 422 and denied.json() == {"detail": "Invalid request data."}
                assert isinstance(client.get(f"/api/games/{game}/recipes", params={"target": "Jack Frost"}).json(), list)

            def page(target, offset=0, limit=100, game="p4"):
                response = client.get(f"/api/games/{game}/recipes", params={"target": target, "offset": offset, "limit": limit})
                assert response.status_code == 200
                value = response.json()
                assert value["basis"] == "base_levels" and value["offset"] == offset and value["limit"] == limit
                assert len(value["recipes"]) == min(limit, max(0, value["total"] - offset))
                assert value["next_offset"] == (
                    offset + len(value["recipes"]) if offset + len(value["recipes"]) < value["total"] else None
                )
                return value

            first = page("Thor")
            last = page("Thor", 13927)
            assert first["total"] == last["total"] == 13928 and last["next_offset"] is None
            assert page("Thor", 100)["recipes"] != first["recipes"]
            assert page("Thor", 13929)["recipes"] == []
            assert page("Thor", game="p4g")["total"] == 18064
            assert page("Izanagi-no-Okami")["recipes"][0]["kind"] == "special"
            assert client.get("/api/games/p4/recipes", params={"target": "Thor", "limit": 201}).status_code == 422
            fusion = catalog._published(engine, "p4").fusion
            assert isinstance(fusion, Persona4Fusion)
            assert sum(map(len, fusion.recipes.values())) == 995076
            assert fusion.compact_index_bytes == 15854996
            owned = {"Throne", "Uriel", "Yoshitsune"}
            assert set(last["recipes"][0]["ingredients"]) == owned
            rows = fusion.recipes["Thor"]
            eligible = [
                recipe for recipe in rows if all(
                    name in owned or name != "Thor" and entities["p4"][name]["level"] < entities["p4"]["Thor"]["level"]
                    for name in recipe.ingredients
                )
            ]

            def score(recipe):
                missing = [entities["p4"][name] for name in recipe.ingredients if name not in owned]
                return (max((row["level"] for row in missing), default=0), sum(row["level"] for row in missing),
                        sum(sum(row["stats"]) for row in missing), len(missing))

            expected = min(eligible, key=score)
            started = perf_counter()
            response = client.post("/api/games/p4/recipes/preferred", json={
                "target": "Thor", "owned": sorted(owned), "lineage": ["Thor"], "mode": "progression",
            })
            metrics["p4_global_preferred_s"] = round(perf_counter() - started, 3)
            assert response.status_code == 200
            preferred = response.json()
            assert preferred["basis"] == "base_levels" and preferred["eligible_total"] == len(eligible) == 1583
            assert preferred["recipe"]["ingredients"] == list(expected.ingredients)
            assert preferred["recipe"] == last["recipes"][0] and preferred["recipe"] not in first["recipes"]
            assert all(frozenset(recipe.ingredients) != frozenset(UNVERIFIED) for recipe in fusion.recipes["High Pixie"])

            def optimize(target, mode, supplied=()):
                started = perf_counter()
                response = client.post("/api/games/p4/optimize", json={"target": target, "owned": list(supplied), "mode": mode})
                metrics[f"p4_optimize_{target}_{mode}_s"] = round(perf_counter() - started, 3)
                assert response.status_code == 200, response.text
                plan = response.json()
                assert plan["operations"] == len(plan["steps"])
                available = set(supplied) | set(plan["missing"])
                for step in plan["steps"]:
                    assert set(step["ingredients"]) <= available
                    assert require_fuse(step["ingredients"], step["result"])["kind"] == step["kind"]
                    if mode == "progression":
                        assert all(name in supplied or entities["p4"][name]["level"] < entities["p4"][step["result"]]["level"]
                                   for name in step["ingredients"])
                    available.add(step["result"])
                assert target in available
                return plan

            assert set(optimize("Anubis", "classic")["missing"]) == {"Michael", "Satan"}
            assert set(optimize("Anubis", "progression")["missing"]) == {"Angel", "Izanagi", "Slime"}
            for mode in ("classic", "progression"):
                world = optimize("Izanagi-no-Okami", mode)
                assert set(world["steps"][-1]["ingredients"]) == set(WORLD)
            assert optimize("Pixie", "progression", ("Jack Frost", "Orobas"))["missing"] == []
            denied = client.post("/api/games/p4/optimize", json={"target": "Pixie", "owned": [], "mode": "progression"})
            assert denied.status_code == 422 and denied.json() == {"detail": "No lower-level fusion route is available."}

            def allowed(game, target):
                response = client.get(f"/api/games/{game}/allowed-skills", params={"target": target})
                assert response.status_code == 200
                return set(response.json())

            assert allowed("p4", "Izanagi-no-Okami") == set(entities["p4"]["Izanagi-no-Okami"]["skills"])
            assert len(allowed("p4", "Izanagi-no-Okami")) == 12 and "Salvation" not in allowed("p4", "Izanagi-no-Okami")
            assert "Salvation" in allowed("p4g", "Izanagi-no-Okami")
            assert "Unshaken Will" in allowed("p4", "Asura") and "Unshaken Will" not in allowed("p4", "Izanagi")
            assert "Black Viper" in allowed("p4", "Satan") and "Black Viper" not in allowed("p4", "Izanagi")

            ids = []
            for game in EDITION_IDS:
                preferences = {"game": game, "locale": "ja"} if game == EDITION_IDS[0] else {"game": game}
                selected = client.patch("/api/me", headers=headers, json={"preferences": preferences})
                assert selected.status_code == 200
                assert selected.json()["preferences"]["game"] == game and selected.json()["preferences"]["locale"] == "ja"
                for record in (
                    {"game": game, "kind": "owned", "entity": "Jack Frost"},
                    {"game": game, "kind": "plan", "entity": "Jack Frost", "title": "Shared plan",
                     "payload": {"owned": ["Jack Frost"], "mode": "progression"}},
                ):
                    created = client.post("/api/records", headers=headers, json=record)
                    assert created.status_code == 201
                    ids.append(created.json()["id"])
                    assert client.post("/api/records", headers=headers, json=record).status_code == 409
            assert len(set(ids)) == 10
            for game, skill, status in (
                ("p4", "Megidolaon", 201), ("p4", "Salvation", 422), ("p4g", "Salvation", 201),
            ):
                response = client.post("/api/records", headers=headers, json={
                    "game": game, "kind": "build", "entity": "Izanagi-no-Okami", "title": skill,
                    "payload": {"skills": [skill]},
                })
                assert response.status_code == status
            records = client.get("/api/records", headers=headers).json()
            assert len(records) == 12
            with browser() as other:
                other_headers = register(other, "bob")
                selected = other.patch("/api/me", headers=other_headers, json={"preferences": {"game": "p4", "locale": "ko"}})
                assert selected.status_code == 200 and selected.json()["preferences"]["locale"] == "ko"
                assert other.get("/api/records", headers=other_headers).json() == []
                assert other.patch("/api/me", headers=headers, json={"preferences": {"locale": "en"}}).status_code == 412
                for record_id in ids:
                    assert other.delete("/api/records/" + record_id, headers=other_headers).status_code == 404

            # Another edition's reseed never replaces PS2 rows or user data.
            with sessions.begin() as db:
                for game in PUBLISHED:
                    loader.seed(db, edition=game)
                assert edition_rows(db, "p4") == p4_rows
                assert db.get(Edition, "p4").engine == "p4"
                rules = deepcopy(db.get(Rules, "p4").data)

            # A corrupt persisted marker is unavailable across all entrypoints.
            # Cache clear mirrors the documented API worker restart after seed.
            with sessions.begin() as db:
                invalid = deepcopy(rules)
                invalid["unverified_triangle"] = []
                db.get(Rules, "p4").data = invalid
            catalog._published.cache_clear()
            enabled = availability(client)
            assert not enabled["p4"] and all(enabled[game] for game in PUBLISHED)
            assert client.get("/api/games/p4/catalog").status_code == 404
            assert client.patch("/api/me", headers=headers, json={"preferences": {"game": "p4"}}).status_code == 422
            with sessions.begin() as db:
                db.get(Rules, "p4").data = rules
            catalog._published.cache_clear()
            assert availability(client)["p4"] and client.get("/api/games/p4/catalog").json() == catalogs["p4"]
            assert client.get("/api/records", headers=headers).json() == records
            assert client.get("/api/me", headers=headers).json()["preferences"]["locale"] == "ja"

            monkeypatch.delitem(catalog.ENGINES, "p4")
            catalog._published.cache_clear()
            assert not availability(client)["p4"]
            assert client.get("/api/games/p4/catalog").status_code == 404
            assert client.patch("/api/me", headers=headers, json={"preferences": {"game": "p4"}}).status_code == 422
            assert client.get("/api/records", headers=headers).json() == records
            with sessions.begin() as db:
                assert edition_rows(db, "p4") == p4_rows
    finally:
        print("P4 production registry isolated timings:", json.dumps(metrics, sort_keys=True))


def test_five_cli_atomic_rollback_and_legacy_default(database, monkeypatch, tmp_path, capsys):
    engine, sessions = database
    args = tuple(value for edition in EDITION_IDS for value in ("--edition", edition))

    def cli(*selected):
        monkeypatch.setattr(sys, "argv", ["app.seed", *selected])
        loader.main()

    cli(*args)
    assert capsys.readouterr().out.splitlines() == [f"{game} snapshot imported." for game in EDITION_IDS]
    with sessions.begin() as db:
        for game, count in COUNTS.items():
            assert db.scalar(select(func.count()).select_from(Entity).where(Entity.version == game)) == count
            assert db.get(Edition, game).engine == game
        p4_before = edition_rows(db, "p4")
        db.add(User(id="p4-cli", email="p4-cli@example.invalid", password_hash="fixture", display_name="Test"))
        db.flush()
        db.add(Record(id="p4-cli-record", user_id="p4-cli", game="p4", kind="owned", entity="Izanagi"))

    cli()
    assert capsys.readouterr().out.strip() == "p5r snapshot imported."
    with sessions.begin() as db:
        assert edition_rows(db, "p4") == p4_before

    candidates = tmp_path / "five_snapshots"
    candidates.mkdir()
    original_notes = {}
    for game in PUBLISHED:
        data = json.loads((loader.DATA_DIR / f"{game}.json").read_text(encoding="utf-8"))
        source = data["sources"][0]
        original_notes[game] = (source["id"], source["notes"])
        source["notes"] = "Temporary transaction rollback probe " + game
        (candidates / f"{game}.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    (candidates / "p4.json").write_text(json.dumps({"edition": "p4g"}), encoding="utf-8")
    monkeypatch.setattr(loader, "DATA_DIR", candidates)
    inserts = []

    def observe_insert(_conn, _cursor, statement, _params, _context, _executemany):
        if statement.lstrip().upper().startswith("INSERT INTO SOURCES"):
            inserts.append(True)

    event.listen(engine, "before_cursor_execute", observe_insert)
    try:
        with pytest.raises(ValueError, match="Expected p4 snapshot edition"):
            cli(*args)
    finally:
        event.remove(engine, "before_cursor_execute", observe_insert)
    assert len(inserts) >= 4
    assert "snapshot imported" not in capsys.readouterr().out
    with sessions.begin() as db:
        for game, (source_id, note) in original_notes.items():
            assert db.get(Source, (game, source_id)).notes == note
        for game, count in COUNTS.items():
            assert db.scalar(select(func.count()).select_from(Entity).where(Entity.version == game)) == count
            assert db.get(Edition, game).engine == game
        assert edition_rows(db, "p4") == p4_before
        assert db.get(Record, "p4-cli-record").entity == "Izanagi"
