"""Actual six-edition production registry gate, disposable migrated databases only."""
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
from app.fusion_p3 import Persona3Fusion
from app.main import app
from app.models import Record, User
from fastapi.testclient import TestClient
from sqlalchemy import event, func, select
from sqlalchemy.orm import sessionmaker

ORIGIN = "https://compendium.example"
OWNER = "X-Velvet-Expected-User"
BACKEND = Path(__file__).resolve().parents[1]
PUBLISHED = ("p5r", "p5", "p3r", "p4g", "p4")
EDITIONS = (*PUBLISHED, "p3")
COUNTS = dict(zip(EDITIONS, (232, 210, 194, 205, 187, 145), strict=True))
MODELS = (Entity, Skill, LearnedSkill, SpecialRecipe, Source, Rules)
BEELZEBUB = ("Lilim", "Vetala", "Incubus", "Succubus", "Lilith", "Abaddon")
UNVERIFIED = ("Abaddon", "Alice", "Attis")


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
    # Exercise exact production binding, not a test-only registration.
    assert catalog.ENGINES["p3"] is Persona3Fusion
    engine = make_engine(f"sqlite:///{(tmp_path / 'p3_six_editions.db').as_posix()}")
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


def test_actual_p3_six_editions(database, monkeypatch):
    engine, sessions = database
    metrics = {}
    snapshot = json.loads((BACKEND / "data" / "p3.json").read_text(encoding="utf-8"))
    try:
        with sessions.begin() as db:
            for game in PUBLISHED:
                loader.seed(db, edition=game)
            assert db.get(Edition, "p3").engine is None and db.get(Rules, "p3") is None
            before = {game: edition_rows(db, game) for game in PUBLISHED}
        with browser() as client:
            assert client.get("/api/health").json() == {"status": "ok"}
            enabled = availability(client)
            assert all(enabled[game] for game in PUBLISHED) and not enabled["p3"]
            assert client.get("/api/games/p3/catalog").status_code == 404
            headers = register(client, "alice")
            assert client.patch("/api/me", headers=headers, json={"preferences": {"game": "p3"}}).status_code == 422
            started = perf_counter()
            catalogs = {game: client.get(f"/api/games/{game}/catalog").json() for game in PUBLISHED}
            metrics["five_prior_cold_catalogs_s"] = round(perf_counter() - started, 3)
            assert catalog._published.cache_info().currsize == 5

            with sessions.begin() as db:
                started = perf_counter()
                loader.seed(db, edition="p3")
                metrics["p3_seed_preflight_write_s"] = round(perf_counter() - started, 3)
                assert {game: edition_rows(db, game) for game in PUBLISHED} == before
                p3_rows = edition_rows(db, "p3")
            assert all(availability(client)[game] for game in EDITIONS)
            assert not availability(client)["p3-fes"] and not availability(client)["p3p"]
            started = perf_counter()
            response = client.get("/api/games/p3/catalog")
            metrics["p3_cold_catalog_s"] = round(perf_counter() - started, 3)
            assert response.status_code == 200
            catalogs["p3"] = response.json()
            before_cache = catalog._published.cache_info()
            assert before_cache.currsize == 6 <= before_cache.maxsize
            started = perf_counter()
            for _ in range(2):
                for game in EDITIONS:
                    assert client.get(f"/api/games/{game}/catalog").json() == catalogs[game]
            metrics["six_warm_cycles_s"] = round(perf_counter() - started, 3)
            after_cache = catalog._published.cache_info()
            assert after_cache.misses == before_cache.misses and after_cache.hits == before_cache.hits + 12

            entities = {game: {row["name"]: row for row in data["entities"]} for game, data in catalogs.items()}
            for game, count in COUNTS.items():
                assert len(entities[game]) == count
                ids = {row["id"] for row in catalogs[game]["sources"]}
                assert all(row["source_id"] in ids and set(row.get("condition_source_ids", [])) <= ids
                           for row in entities[game].values())
                assert all(row["source_id"] in ids for row in catalogs[game]["skills"])
                assert all(row["name_ja_source_id"] in ids for row in entities[game].values() if row.get("name_ja"))
            assert set(catalogs["p5"]) == set(catalogs["p5r"]) == {"entities", "skills", "sources"}
            assert all(set(catalogs[g]) == {"entities", "skills", "sources", "metadata"} for g in ("p3r", "p4g", "p4", "p3"))
            meta = catalogs["p3"]["metadata"]
            assert meta == snapshot["rules"]["metadata"]
            assert meta["default_persona"] == "Orpheus" and meta["max_ingredients"] == 6
            assert meta["affinity_elements"] == ["slash", "strike", "pierce", "fire", "ice", "electric", "wind", "light", "dark", "almighty"]
            assert len(meta["affinity_codes"]) == 6 and meta["skill_elements"][-1] == "special"
            assert not any(meta["features"].values()) and meta["source_only"] == ["heart_items", "accidents", "randomized_inheritance", "fusion_spells"]
            assert meta["inheritance_scope"] == "ordinary_native_donor"
            assert len(catalogs["p3"]["skills"]) == 247 and len(catalogs["p3"]["sources"]) == 105
            assert sum(len(row["skills"]) for row in entities["p3"].values()) == 867
            assert entities["p3"]["Orpheus"]["skills"] == {"Bash": 0, "Agi": 2, "Tarunda": 6}
            assert entities["p3r"]["Orpheus"]["skills"]["Agi"] == 0
            assert entities["p3"]["Jack Frost"]["skills"] == {"Bufu": 0, "Pulinpa": 0, "Re Patra": 0, "Sonic Punch": 10, "Ice Boost": 11, "Mabufu": 13}
            assert entities["p3"]["Messiah"]["level"] == 90 and entities["p3r"]["Messiah"]["level"] == 91
            trafuri = next(skill for skill in catalogs["p3"]["skills"] if skill["name"] == "Trafuri")
            assert (trafuri["element"], trafuri["cost"], trafuri["transferable"], trafuri["unique"]) == ("special", "25 SP", False, "")
            assert all(skill["transferable"] for skill in catalogs["p3"]["skills"] if skill["name"] != "Trafuri")

            def fuse(names, game="p3", **extra):
                return client.post(f"/api/games/{game}/fuse", json={"ingredients": list(names), **extra})

            def require_fuse(names, target, game="p3", **extra):
                response = fuse(names, game, **extra)
                assert response.status_code == 200, response.text
                assert response.json()["result"] == target
                return response.json()

            for names, target in (
                (("Yatagarasu", "Jatayu"), "Quetzalcoatl"),
                (("Beelzebub", "Ananta", "Vishnu"), "Seth"),
                (("Power", "Lamia", "Mithra"), "Parvati"),
                (("Abaddon", "Alilat", "Ara Mitama"), "Thor"),
            ):
                for order in permutations(names):
                    require_fuse(order, target)
            assert fuse(("Orpheus", "Legion")).status_code == 422
            assert fuse(("Power", "Lamia", "Mithra"), "p3r").status_code == 422

            trio = ("Power", "Lamia", "Mithra")
            for lv, target in (((25, 25, 22), "Parvati"), ((25, 26, 22), "Rangda")):
                for aligned in permutations(zip(trio, lv, strict=True)):
                    names, levels = zip(*aligned, strict=True)
                    require_fuse(names, target, current_levels=list(levels))
            for order in permutations(UNVERIFIED):
                denied = fuse(order)
                assert denied.status_code == 422 and denied.json() == {"detail": "This fusion result is not yet verified."}
            for aligned in permutations(zip(UNVERIFIED, (70, 71, 58), strict=True)):
                names, levels = zip(*aligned, strict=True)
                require_fuse(names, "Saturnus", current_levels=list(levels))
            for aligned in permutations(zip(("Abaddon", "Alilat", "Ara Mitama"), (85, 84, 6), strict=True)):
                names, levels = zip(*aligned, strict=True)
                denied = fuse(names, current_levels=list(levels))
                assert denied.status_code == 422 and denied.json() == {"detail": "This fusion result is not yet verified."}
            for special in snapshot["specials"]:
                for names in (special["ingredients"], special["ingredients"][::-1]):
                    assert require_fuse(names, special["result"])["kind"] == "special"
                if len(special["ingredients"]) == 3:
                    denied = fuse(special["ingredients"], current_levels=[99, 99, 99])
                    assert denied.status_code == 422 and denied.json() == {"detail": "Current levels apply only to ordinary three-Persona fusion."}
            assert len(require_fuse(BEELZEBUB, "Beelzebub")["ingredients"]) == 6
            assert fuse([*BEELZEBUB, "Orpheus"]).status_code == 422
            denied = fuse(trio, current_levels=[1, 25, 22])
            assert denied.status_code == 422 and denied.json() == {"detail": "Current levels cannot be lower than base levels."}
            for extra in ({"current_levels": [True, 25, 22]}, {"current_levels": [25, 25]},
                          {"current_levels": [25, 25, 100]}, {"level": 26}, {"level": 26, "current_levels": [25, 26, 22]}):
                assert fuse(trio, **extra).status_code == 422
            for game in ("p5r", "p5", "p3r"):
                assert isinstance(client.get(f"/api/games/{game}/recipes", params={"target": "Jack Frost"}).json(), list)

            def page(target, offset=0, limit=100):
                response = client.get("/api/games/p3/recipes", params={"target": target, "offset": offset, "limit": limit})
                assert response.status_code == 200
                value = response.json()
                assert value["basis"] == "base_levels" and value["offset"] == offset and value["limit"] == limit
                assert len(value["recipes"]) == min(limit, max(0, value["total"] - offset))
                assert value["next_offset"] == (offset + len(value["recipes"]) if offset + len(value["recipes"]) < value["total"] else None)
                return value

            first = page("Mot")
            last = page("Mot", 19389)
            assert first["total"] == last["total"] == 19390 and last["next_offset"] is None
            assert page("Mot", 19390)["recipes"] == [] and page("Mot", 100)["recipes"] != first["recipes"]
            assert page("Beelzebub")["recipes"][0]["kind"] == "special"
            fusion = catalog._published(engine, "p3").fusion
            assert isinstance(fusion, Persona3Fusion) and sum(map(len, fusion.recipes.values())) == 432807
            assert fusion.compact_index_bytes == 6890916
            owned = {"Beelzebub", "Chi You", "Susano-o"}
            assert set(last["recipes"][0]["ingredients"]) == owned
            eligible = [
                recipe for recipe in fusion.recipes["Mot"] if all(
                    name in owned or name != "Mot" and entities["p3"][name]["level"] < entities["p3"]["Mot"]["level"]
                    for name in recipe.ingredients
                )
            ]

            def score(recipe):
                missing = [entities["p3"][name] for name in recipe.ingredients if name not in owned]
                return (max((row["level"] for row in missing), default=0), sum(row["level"] for row in missing),
                        sum(sum(row["stats"]) for row in missing), len(missing))

            expected = min(eligible, key=score)
            started = perf_counter()
            preferred = client.post("/api/games/p3/recipes/preferred", json={
                "target": "Mot", "owned": sorted(owned), "lineage": ["Mot"], "mode": "progression",
            }).json()
            metrics["p3_global_preferred_s"] = round(perf_counter() - started, 3)
            assert preferred["basis"] == "base_levels" and preferred["eligible_total"] == len(eligible) == 1985
            assert preferred["recipe"]["ingredients"] == list(expected.ingredients)
            assert preferred["recipe"] == last["recipes"][0] and preferred["recipe"] not in first["recipes"]

            def optimize(target, mode, supplied=()):
                started = perf_counter()
                response = client.post("/api/games/p3/optimize", json={"target": target, "owned": list(supplied), "mode": mode})
                metrics[f"p3_optimize_{target}_{mode}_s"] = round(perf_counter() - started, 3)
                assert response.status_code == 200, response.text
                plan = response.json()
                assert plan["operations"] == len(plan["steps"])
                available = set(supplied) | set(plan["missing"])
                for step in plan["steps"]:
                    assert set(step["ingredients"]) <= available
                    assert require_fuse(step["ingredients"], step["result"])["kind"] == step["kind"]
                    if mode == "progression":
                        assert all(name in supplied or entities["p3"][name]["level"] < entities["p3"][step["result"]]["level"]
                                   for name in step["ingredients"])
                    available.add(step["result"])
                assert target in available
                return plan

            assert set(optimize("Parvati", "classic")["missing"]) == {"Ara Mitama", "Barong"}
            assert set(optimize("Parvati", "progression")["missing"]) == {"Flauros", "Jikokuten"}
            for mode in ("classic", "progression"):
                assert optimize("Messiah", mode)["operations"] == 3
            assert optimize("Mot", "progression", owned)["missing"] == []
            denied = client.post("/api/games/p3/optimize", json={"target": "Orpheus", "owned": [], "mode": "progression"})
            assert denied.status_code == 422 and denied.json() == {"detail": "No lower-level fusion route is available."}

            def allowed(target):
                return set(client.get("/api/games/p3/allowed-skills", params={"target": target}).json())

            assert "Trafuri" in allowed("Sati") and "Trafuri" not in allowed("Orpheus")
            assert "Agi" not in allowed("Jack Frost") and "Mudo" not in allowed("Parvati")
            assert "Bufu" in allowed("Parvati")

            # Independent HTTP replay of skill-witness actual levels, capacity
            # thresholds and occurrence consumption. No existing save is read.
            def build(target, wanted, supplied=(), mode="progression"):
                started = perf_counter()
                response = client.post("/api/games/p3/optimize-build", json={
                    "target": target, "wanted": list(wanted), "owned": list(supplied), "mode": mode,
                })
                metrics[f"p3_build_{target}_{mode}_s"] = round(perf_counter() - started, 3)
                assert response.status_code == 200, response.text
                result = response.json()
                assert result["selection"] == "randomized_eligibility"
                assert result["scope"] == "ordinary_native_donor" and result["basis"] == "base_recipes_actual_levels"
                assert set(result["limitations"]) >= {"randomized_selection_not_simulated", "capacity_lower_bound", "unverified_recipes_excluded"}
                reference = json.loads((BACKEND / "data" / "skill_inheritance_reference.json").read_text(encoding="utf-8"))
                source_urls = {entry["url"] for entry in reference["editions"]["p3"]["sources"]}
                assert len(result["sources"]) == 2 and all(entry["url"] in source_urls for entry in result["sources"])
                if result["status"] != "found":
                    assert not result["nodes"] and not result["achieved"]
                    return result
                assert result["achieved"] == list(wanted) and not result["unmet"]
                nodes, consumed = {}, set()
                for node in result["nodes"]:
                    assert node["id"] == len(nodes)+1
                    row = entities["p3"][node["persona"]]
                    native = {entry["skill"] for entry in node["native"]}
                    held = set(node["skills"])
                    innate = {skill for skill, lv in row["skills"].items() if lv <= row["level"]}
                    assert set(node["initial_skills"]) == innate and len(held) <= 8
                    assert native == held & row["skills"].keys()
                    assert all(entry["learned_at"] == row["skills"][entry["skill"]] <= node["level"] for entry in node["native"])
                    if node["origin"] == "fusion":
                        children = [nodes[i] for i in node["ingredients"]]
                        assert not consumed.intersection(node["ingredients"])
                        consumed.update(node["ingredients"])
                        names = [child["persona"] for child in children]
                        extra = {"current_levels": [child["level"] for child in children]} if node["recipe"]["kind"] == "normal" and len(children) == 3 else {}
                        assert require_fuse(names, node["persona"], **extra) == node["recipe"]
                        eligible = {x for child in children for x in child["skills"]} & (allowed(node["persona"]) - row["skills"].keys())
                        evidence = node["capacity_evidence"]
                        assert evidence["basis"] == "distinct_eligible_known" and evidence["conservative"] is True
                        assert evidence["counted_skills"] == len(eligible)
                        assert evidence["input_occupied_count"] == sum(len(child["skills"]) for child in children)
                        assert evidence["result_innate_count"] == len(innate)
                        threshold = max(cap for count, cap in ((0,0),(1,1),(6,2),(9,3),(12,4),(24,5),(32,6)) if count <= len(eligible))
                        assert node["capacity"] == min(threshold, 8-len(innate), len(eligible))
                        assert len(node["transfers"]) <= node["capacity"]
                        for transfer in node["transfers"]:
                            assert transfer["from_id"] in node["ingredients"] and transfer["skill"] in eligible
                            assert transfer["skill"] in nodes[transfer["from_id"]]["skills"]
                        assert held <= native | {transfer["skill"] for transfer in node["transfers"]}
                    else:
                        assert not node["transfers"] and not node["ingredients"]
                        if node["origin"] == "owned":
                            assert node["persona"] in supplied
                    nodes[node["id"]] = node
                assert consumed == set(nodes) - {result["final_id"]}
                assert set(wanted) <= set(nodes[result["final_id"]]["skills"])
                return result

            depth_two = build("Nekomata", ["Bash"])
            assert depth_two["status"] == "found" and depth_two["operations"] == 2
            assert len([node for node in depth_two["nodes"] if node["persona"] == "Pixie"]) >= 2
            trained = build("Jack Frost", ["Rakunda"])
            assert trained["status"] == "found" and any(node["persona"] == "Ara Mitama" and node["level"] == 7 for node in trained["nodes"])
            alice = build("Alice", ["Megido"], ("Lilim", "Pixie", "Nata Taishi", "Narcissus", "Decarabia", "Principality"))
            assert alice["status"] == "found" and alice["operations"] == 2
            lilim = build("Lilim", ["Agi", "Bufu", "Garu", "Zio"], ("Pixie", "Nekomata", "Angel"), "classic")
            assert lilim["status"] == "found"
            sati = build("Sati", ["Trafuri"], ("Sati",))
            assert sati["status"] == "found" and sati["operations"] == 0 and sati["nodes"][-1]["level"] == 25
            assert build("Orpheus", ["Trafuri"])["status"] == "unsupported"
            assert build("Jack Frost", ["Agi"])["status"] == "unsupported"
            assert build("Pixie", ["Dia"])["status"] == "incomplete"
            assert build("Pixie", ["Dia"], mode="classic")["status"] == "found"

            ids = []
            for game in EDITIONS:
                prefs = {"game": game, "locale": "ja"} if game == EDITIONS[0] else {"game": game}
                selected = client.patch("/api/me", headers=headers, json={"preferences": prefs})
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
            assert len(set(ids)) == 12
            records = client.get("/api/records", headers=headers).json()
            with browser() as other:
                other_headers = register(other, "bob")
                assert other.patch("/api/me", headers=other_headers, json={"preferences": {"game": "p3", "locale": "ko"}}).status_code == 200
                assert other.get("/api/records", headers=other_headers).json() == []
                assert other.patch("/api/me", headers=headers, json={"preferences": {"locale": "en"}}).status_code == 412
                for identifier in ids:
                    assert other.delete("/api/records/" + identifier, headers=other_headers).status_code == 404

            with sessions.begin() as db:
                for game in PUBLISHED:
                    loader.seed(db, edition=game)
                assert edition_rows(db, "p3") == p3_rows
                rules = deepcopy(db.get(Rules, "p3").data)

            # Each selected safety decision independently fails closed on a
            # corrupted persisted row. Clear immutable cache like worker restart.
            for mutate in (
                lambda row: row.update(unverified_boundaries=[]),
                lambda row: row["inheritance"]["recovery"].append("dark"),
                lambda row: row["triangle"]["Tower"].update(Sun="Star"),
            ):
                with sessions.begin() as db:
                    invalid = deepcopy(rules)
                    mutate(invalid)
                    db.get(Rules, "p3").data = invalid
                catalog._published.cache_clear()
                enabled = availability(client)
                assert not enabled["p3"] and all(enabled[game] for game in PUBLISHED)
                assert client.get("/api/games/p3/catalog").status_code == 404
                assert client.patch("/api/me", headers=headers, json={"preferences": {"game": "p3"}}).status_code == 422
                with sessions.begin() as db:
                    db.get(Rules, "p3").data = rules
                catalog._published.cache_clear()
                assert availability(client)["p3"]
            assert client.get("/api/games/p3/catalog").json() == catalogs["p3"]
            assert client.get("/api/records", headers=headers).json() == records
            assert client.get("/api/me", headers=headers).json()["preferences"]["locale"] == "ja"
            monkeypatch.delitem(catalog.ENGINES, "p3")
            catalog._published.cache_clear()
            assert not availability(client)["p3"]
            assert client.get("/api/games/p3/catalog").status_code == 404
            assert client.patch("/api/me", headers=headers, json={"preferences": {"game": "p3"}}).status_code == 422
            assert client.get("/api/records", headers=headers).json() == records
            with sessions.begin() as db:
                assert edition_rows(db, "p3") == p3_rows
    finally:
        print("P3 production registry isolated timings:", json.dumps(metrics, sort_keys=True))


def test_six_cli_atomic_rollback_and_legacy_default(database, monkeypatch, tmp_path, capsys):
    engine, sessions = database
    args = tuple(value for edition in EDITIONS for value in ("--edition", edition))

    def cli(*selected):
        monkeypatch.setattr(sys, "argv", ["app.seed", *selected])
        loader.main()

    cli(*args)
    assert capsys.readouterr().out.splitlines() == [f"{game} snapshot imported." for game in EDITIONS]
    with sessions.begin() as db:
        for game, count in COUNTS.items():
            assert db.scalar(select(func.count()).select_from(Entity).where(Entity.version == game)) == count
            assert db.get(Edition, game).engine == game
        p3_before = edition_rows(db, "p3")
        db.add(User(id="p3-cli", email="p3-cli@example.invalid", password_hash="fixture", display_name="Test"))
        db.flush()
        db.add(Record(id="p3-cli-record", user_id="p3-cli", game="p3", kind="owned", entity="Orpheus"))
    cli()
    assert capsys.readouterr().out.strip() == "p5r snapshot imported."
    with sessions.begin() as db:
        assert edition_rows(db, "p3") == p3_before

    candidates = tmp_path / "six_snapshots"
    candidates.mkdir()
    original_notes = {}
    for game in PUBLISHED:
        data = json.loads((loader.DATA_DIR / f"{game}.json").read_text(encoding="utf-8"))
        source = data["sources"][0]
        original_notes[game] = (source["id"], source["notes"])
        source["notes"] = "Temporary transaction rollback probe " + game
        (candidates / f"{game}.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    (candidates / "p3.json").write_text(json.dumps({"edition": "p3r"}), encoding="utf-8")
    monkeypatch.setattr(loader, "DATA_DIR", candidates)
    inserts = []

    def observe_insert(_conn, _cursor, statement, _params, _context, _executemany):
        if statement.lstrip().upper().startswith("INSERT INTO SOURCES"):
            inserts.append(True)

    event.listen(engine, "before_cursor_execute", observe_insert)
    try:
        with pytest.raises(ValueError, match="Expected p3 snapshot edition"):
            cli(*args)
    finally:
        event.remove(engine, "before_cursor_execute", observe_insert)
    assert len(inserts) >= 5 and "snapshot imported" not in capsys.readouterr().out
    with sessions.begin() as db:
        for game, (source_id, note) in original_notes.items():
            assert db.get(Source, (game, source_id)).notes == note
        for game, count in COUNTS.items():
            assert db.scalar(select(func.count()).select_from(Entity).where(Entity.version == game)) == count
            assert db.get(Edition, game).engine == game
        assert edition_rows(db, "p3") == p3_before
        assert db.get(Record, "p3-cli-record").entity == "Orpheus"
