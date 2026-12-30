"""Combined eight-edition production registry gate, one disposable migrated database."""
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
from app.fusion_p3_legacy import Persona3FesFusion, Persona3PortableFusion
from app.main import app
from fastapi.testclient import TestClient
from sqlalchemy import event, select
from sqlalchemy.orm import sessionmaker

ORIGIN = "https://compendium.example"
OWNER = "X-Velvet-Expected-User"
BACKEND = Path(__file__).resolve().parents[1]
PUBLISHED = ("p5r", "p5", "p3r", "p4g", "p4", "p3")
DUAL = ("p3-fes", "p3p")
EDITIONS = (*PUBLISHED, *DUAL)
ADAPTERS = {"p3-fes": Persona3FesFusion, "p3p": Persona3PortableFusion}
COUNTS = dict(zip(EDITIONS, (232, 210, 194, 205, 187, 145, 169, 173), strict=True))
MODELS = (Entity, Skill, LearnedSkill, SpecialRecipe, Source, Rules)
TELOS_FIXED = ("Asura", "Thanatos", "Messiah", "Chi You", "Metatron", "Helel")
TELOS_ORDINARY = ("Surt", "Skadi", "Cybele")
MOT_OWNED = {"Chi You", "Messiah", "Orpheus Telos"}


def edition_rows(db, game):
    return {
        model.__tablename__: sorted(
            json.dumps(dict(row), ensure_ascii=False, sort_keys=True)
            for row in db.execute(select(model.__table__).where(model.version == game)).mappings()
        )
        for model in MODELS
    }


def cli(monkeypatch, editions=()):
    args = [value for edition in editions for value in ("--edition", edition)]
    monkeypatch.setattr(sys, "argv", ["app.seed", *args])
    loader.main()


def available(client):
    response = client.get("/api/games")
    assert response.status_code == 200
    return {edition["id"]: edition["available"] for edition in response.json()}


def register(client, name):
    response = client.post("/api/auth/register", json={
        "email": f"{name}@example.com", "password": "test-password-123", "display_name": name,
    })
    assert response.status_code == 201
    return {OWNER: response.json()["id"]}


def browser():
    return TestClient(app, base_url=ORIGIN, headers={"X-Velvet": "1", "Origin": ORIGIN})


def test_actual_dual_eight_edition_candidate_gate(tmp_path, monkeypatch, capsys):
    for game, adapter in ADAPTERS.items():
        # Exercise exact production binding, not a test-only registration.
        assert catalog.ENGINES[game] is adapter
    engine = make_engine(f"sqlite:///{(tmp_path / 'eight_editions.db').as_posix()}")
    metrics = {}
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
        snapshots = {game: json.loads((BACKEND / "data" / f"{game}.json").read_text(encoding="utf-8")) for game in DUAL}
        reference = json.loads((BACKEND / "data" / "skill_inheritance_reference.json").read_text(encoding="utf-8"))

        cli(monkeypatch, PUBLISHED)
        assert capsys.readouterr().out.splitlines() == [f"{game} snapshot imported." for game in PUBLISHED]
        with sessions.begin() as db:
            assert all(db.get(Edition, game).engine is None and db.get(Rules, game) is None for game in DUAL)
            before = {game: edition_rows(db, game) for game in PUBLISHED}
        with browser() as client:
            assert client.get("/api/health").json() == {"status": "ok"}
            state = available(client)
            assert all(state[game] for game in PUBLISHED) and not any(state[game] for game in DUAL)
            headers = register(client, "alice")
            for game in DUAL:
                assert client.get(f"/api/games/{game}/catalog").status_code == 404
                assert client.patch("/api/me", headers=headers, json={"preferences": {"game": game}}).status_code == 422
            started = perf_counter()
            catalogs = {}
            for game in PUBLISHED:
                response = client.get(f"/api/games/{game}/catalog")
                assert response.status_code == 200
                catalogs[game] = response.json()
            metrics["six_prior_cold_catalogs_s"] = round(perf_counter() - started, 3)
            assert catalog._published.cache_info().currsize == 6

            started = perf_counter()
            cli(monkeypatch, EDITIONS)
            metrics["atomic_eight_seed_s"] = round(perf_counter() - started, 3)
            assert capsys.readouterr().out.splitlines() == [f"{game} snapshot imported." for game in EDITIONS]
            with sessions.begin() as db:
                assert all(edition_rows(db, game) == before[game] for game in PUBLISHED)
                dual_rows = {game: edition_rows(db, game) for game in DUAL}
            assert all(available(client)[game] for game in EDITIONS)
            assert not available(client).get("p3-answer", False)
            for game in DUAL:
                started = perf_counter()
                response = client.get(f"/api/games/{game}/catalog")
                metrics[f"{game}_cold_catalog_s"] = round(perf_counter() - started, 3)
                assert response.status_code == 200
                catalogs[game] = response.json()
            cache_before = catalog._published.cache_info()
            assert cache_before.currsize == 8 <= cache_before.maxsize
            started = perf_counter()
            for _ in range(2):
                for game in EDITIONS:
                    assert client.get(f"/api/games/{game}/catalog").json() == catalogs[game]
            metrics["eight_two_warm_cycles_s"] = round(perf_counter() - started, 3)
            cache_after = catalog._published.cache_info()
            assert cache_after.misses == cache_before.misses and cache_after.hits == cache_before.hits + 16

            entities = {game: {row["name"]: row for row in data["entities"]} for game, data in catalogs.items()}
            for game, count in COUNTS.items():
                assert len(entities[game]) == count
                ids = {row["id"] for row in catalogs[game]["sources"]}
                assert all(row["source_id"] in ids and set(row.get("condition_source_ids", [])) <= ids
                           for row in entities[game].values())
                assert all(row["source_id"] in ids for row in catalogs[game]["skills"])
                assert all(row["name_ja_source_id"] in ids for row in entities[game].values() if row.get("name_ja"))
            assert set(catalogs["p5"]) == set(catalogs["p5r"]) == {"entities", "skills", "sources"}
            assert all(set(catalogs[g]) == {"entities", "skills", "sources", "metadata"} for g in EDITIONS[2:])

            for game, skills, links, sources in (("p3-fes", 255, 1022, 14), ("p3p", 251, 1050, 15)):
                data = catalogs[game]
                metadata = data["metadata"]
                assert metadata == snapshots[game]["rules"]["metadata"]
                assert metadata["source_id"] == f"{game}-metadata" and metadata["default_persona"] == "Orpheus"
                assert metadata["max_ingredients"] == 6 and len(metadata["affinity_codes"]) == 6
                assert metadata["affinity_elements"] == ["slash", "strike", "pierce", "fire", "ice", "electric", "wind", "light", "dark", "almighty"]
                assert metadata["skill_elements"][-1] == "special" and not any(metadata["features"].values())
                assert metadata["source_only"] == ["heart_items", "accidents", "randomized_inheritance", "fusion_spells", "weapon_fusion"] + (["skill_cards"] if game == "p3p" else [])
                assert len(data["skills"]) == skills and len(data["sources"]) == sources
                assert sum(len(row["skills"]) for row in entities[game].values()) == links
                assert entities[game]["Orpheus"]["skills"] == {"Bash": 0, "Agi": 2, "Tarunda": 6}
                telos = entities[game]["Orpheus Telos"]
                assert telos["special"] and telos["level"] == 90 and telos["skills"] == {"Victory Cry": 97}
                assert "ordinary triple" in telos["condition"]
                assert next(row for row in data["skills"] if row["name"] == "Trafuri")["transferable"] is False
            assert "Tam Lin" not in entities["p3-fes"] and "Tam Lin" in entities["p3p"]
            assert "Mokoi" not in entities["p3-fes"] and "Mokoi" in entities["p3p"]
            assert "Magic Skill Up" not in entities["p3-fes"]["Messiah"]["skills"] and entities["p3p"]["Messiah"]["skills"]["Magic Skill Up"] == 98
            assert all("Orpheus Telos" not in entities[game] for game in ("p3",))
            skill_rows = {game: {row["name"]: row for row in catalogs[game]["skills"]} for game in DUAL}
            assert skill_rows["p3-fes"]["Black Viper"]["transferable"] and not skill_rows["p3p"]["Black Viper"]["transferable"]
            assert not skill_rows["p3-fes"]["Vorpal Blade"]["transferable"] and skill_rows["p3p"]["Vorpal Blade"]["transferable"]

            def fuse(game, names, **extra):
                return client.post(f"/api/games/{game}/fuse", json={"ingredients": list(names), **extra})

            def require_fuse(game, names, target, **extra):
                response = fuse(game, names, **extra)
                assert response.status_code == 200, response.text
                assert response.json()["result"] == target
                return response.json()

            def allowed(game, target):
                response = client.get(f"/api/games/{game}/allowed-skills", params={"target": target})
                assert response.status_code == 200
                return set(response.json())

            def page(game, target, offset=0, limit=100):
                response = client.get(f"/api/games/{game}/recipes", params={"target": target, "offset": offset, "limit": limit})
                assert response.status_code == 200
                value = response.json()
                assert value["basis"] == "base_levels" and value["offset"] == offset and value["limit"] == limit
                assert len(value["recipes"]) == min(limit, max(0, value["total"] - offset))
                assert value["next_offset"] == (offset + len(value["recipes"]) if offset + len(value["recipes"]) < value["total"] else None)
                return value

            def check_unverified(game, names, **extra):
                response = fuse(game, names, **extra)
                assert response.status_code == 422 and response.json() == {"detail": "This fusion result is not yet verified."}

            def aligned(game, names, levels, target):
                for parts in permutations(zip(names, levels, strict=True)):
                    names_order, levels_order = zip(*parts, strict=True)
                    if target is None:
                        check_unverified(game, names_order, current_levels=list(levels_order))
                    else:
                        require_fuse(game, names_order, target, current_levels=list(levels_order))

            def optimize(game, target, owned, mode):
                response = client.post(f"/api/games/{game}/optimize", json={"target": target, "owned": list(owned), "mode": mode})
                assert response.status_code == 200, response.text
                plan = response.json()
                pool = set(owned) | set(plan["missing"])
                for step in plan["steps"]:
                    assert set(step["ingredients"]) <= pool
                    assert require_fuse(game, step["ingredients"], step["result"]) == step
                    if mode == "progression":
                        assert all(name in owned or entities[game][name]["level"] < entities[game][step["result"]]["level"]
                                   for name in step["ingredients"])
                    pool.add(step["result"])
                assert target in pool and len(plan["steps"]) == plan["operations"]
                return plan

            # Independent HTTP replay of a returned skill witness, including
            # actual levels, native training, distinct eligible capacity and
            # consumed occurrence IDs (both variants are randomized).
            def build(game, target, wanted, owned=(), mode="progression"):
                started = perf_counter()
                response = client.post(f"/api/games/{game}/optimize-build", json={
                    "target": target, "wanted": list(wanted), "owned": list(owned), "mode": mode,
                })
                metrics[f"{game}_build_{target}_{mode}_s"] = round(perf_counter() - started, 3)
                assert response.status_code == 200, response.text
                result = response.json()
                assert result["selection"] == "randomized_eligibility" and result["scope"] == "ordinary_native_donor"
                assert result["basis"] == "base_recipes_actual_levels"
                assert set(result["limitations"]) >= {"randomized_selection_not_simulated", "capacity_lower_bound", "unverified_recipes_excluded"}
                known_sources = {row["url"] for row in reference["editions"][game]["sources"]}
                assert len(result["sources"]) == 2 and all(row["url"] in known_sources for row in result["sources"])
                if result["status"] != "found":
                    assert not result["nodes"] and not result["achieved"]
                    return result
                assert result["achieved"] == list(wanted) and not result["unmet"]
                nodes, consumed = {}, set()
                for node in result["nodes"]:
                    assert node["id"] == len(nodes)+1
                    row = entities[game][node["persona"]]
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
                        assert require_fuse(game, names, node["persona"], **extra) == node["recipe"]
                        eligible = {x for child in children for x in child["skills"]} & (allowed(game, node["persona"]) - row["skills"].keys())
                        evidence = node["capacity_evidence"]
                        assert evidence["basis"] == "distinct_eligible_known" and evidence["conservative"] is True
                        assert evidence["counted_skills"] == len(eligible)
                        assert evidence["input_occupied_count"] == sum(len(child["skills"]) for child in children)
                        assert evidence["result_innate_count"] == len(innate)
                        threshold = max(cap for count, cap in reference["editions"][game]["thresholds"] if count <= len(eligible))
                        assert node["capacity"] == min(threshold, 8-len(innate), len(eligible))
                        assert len(node["transfers"]) <= node["capacity"]
                        for transfer in node["transfers"]:
                            assert transfer["from_id"] in node["ingredients"] and transfer["skill"] in eligible
                            assert transfer["skill"] in nodes[transfer["from_id"]]["skills"]
                            assert skill_rows[game][transfer["skill"]]["transferable"]
                        assert held <= native | {transfer["skill"] for transfer in node["transfers"]}
                    else:
                        assert not node["transfers"] and not node["ingredients"]
                        if node["origin"] == "owned":
                            assert node["persona"] in owned
                    nodes[node["id"]] = node
                assert consumed == set(nodes) - {result["final_id"]}
                assert set(wanted) <= set(nodes[result["final_id"]]["skills"])
                return result

            for game, route_count, packed, mot_total, mot_eligible, raised_result, raised_uncertain in (
                ("p3-fes", 675870, 10767704, 30374, 1635, "Narcissus", "Vetala"),
                ("p3p", 722432, 11510548, 31567, 1741, "Tam Lin", "Mokoi"),
            ):
                for names, target in (
                    (("Black Frost", "Narcissus"), "Ganga"),
                    (("Slime", "Legion"), "Orpheus"),
                    (("Abaddon", "Raphael"), "Siegfried"),
                    (("Pixie", "Apsaras", "Nekomata"), "Jack Frost"),
                    (TELOS_ORDINARY, "Orpheus Telos"),
                ):
                    for order in permutations(names):
                        require_fuse(game, order, target)
                aligned(game, ("Pixie", "Apsaras", "Nekomata"), (2, 3, 5), "Jack Frost")
                aligned(game, ("Pixie", "Apsaras", "Nekomata"), (5, 3, 5), "Jack Frost")
                aligned(game, ("Pixie", "Apsaras", "Nekomata"), (6, 3, 5), raised_result)
                for order in permutations(("Oberon", "Slime", "Orpheus")):
                    check_unverified(game, order)
                aligned(game, ("Oberon", "Slime", "Orpheus"), (15, 16, 1), raised_uncertain)
                for order in permutations(("Abaddon", "Alice", "Attis")):
                    check_unverified(game, order)
                aligned(game, ("Abaddon", "Alice", "Attis"), (68, 69, 67), "Kartikeya")
                aligned(game, ("Orpheus", "Pixie", "Apsaras"), (1, 2, 3), "Unicorn")
                aligned(game, ("Orpheus", "Pixie", "Apsaras"), (1, 4, 3), "Inugami")

                for special in snapshots[game]["specials"]:
                    for names in (special["ingredients"], special["ingredients"][::-1]):
                        assert require_fuse(game, names, special["result"])["kind"] == "special"
                    if len(special["ingredients"]) == 3:
                        denied = fuse(game, special["ingredients"], current_levels=[99, 99, 99])
                        assert denied.status_code == 422
                        assert denied.json() == {"detail": "Current levels apply only to ordinary three-Persona fusion."}
                assert require_fuse(game, TELOS_FIXED, "Orpheus Telos")["kind"] == "special"
                assert require_fuse(game, TELOS_ORDINARY, "Orpheus Telos")["kind"] == "normal"
                assert fuse(game, [*TELOS_FIXED, "Orpheus"]).status_code == 422
                denied = fuse(game, ["Pixie", "Apsaras", "Nekomata"], current_levels=[1, 3, 5])
                assert denied.status_code == 422 and denied.json() == {"detail": "Current levels cannot be lower than base levels."}
                for extra in ({"current_levels": [True, 3, 5]}, {"current_levels": [2, 3]},
                              {"current_levels": [2, 3, 100]}, {"level": 6}, {"level": 6, "current_levels": [6, 3, 5]}):
                    assert fuse(game, ["Pixie", "Apsaras", "Nekomata"], **extra).status_code == 422

                fusion = catalog._published(engine, game).fusion
                assert isinstance(fusion, ADAPTERS[game])
                assert sum(map(len, fusion.recipes.values())) == route_count
                assert fusion.compact_index_bytes == packed
                telos_recipes = fusion.recipes["Orpheus Telos"]
                assert any(r.kind == "normal" and len(r.ingredients) == 3 for r in telos_recipes)
                assert any(r.kind == "special" and set(r.ingredients) == set(TELOS_FIXED) for r in telos_recipes)
                assert all(len(r.ingredients) != 2 for r in telos_recipes)
                first, last = page(game, "Mot"), page(game, "Mot", mot_total-1)
                assert first["total"] == last["total"] == mot_total and last["next_offset"] is None
                assert set(last["recipes"][0]["ingredients"]) == MOT_OWNED and page(game, "Mot", mot_total)["recipes"] == []
                eligible = [r for r in fusion.recipes["Mot"] if all(
                    name in MOT_OWNED or name != "Mot" and entities[game][name]["level"] < entities[game]["Mot"]["level"]
                    for name in r.ingredients
                )]

                def score(recipe):
                    missing = [entities[game][name] for name in recipe.ingredients if name not in MOT_OWNED]
                    return (max((row["level"] for row in missing), default=0), sum(row["level"] for row in missing),
                            sum(sum(row["stats"]) for row in missing), len(missing))

                started = perf_counter()
                response = client.post(f"/api/games/{game}/recipes/preferred", json={
                    "target": "Mot", "owned": sorted(MOT_OWNED), "lineage": ["Mot"], "mode": "progression",
                })
                metrics[f"{game}_preferred_s"] = round(perf_counter() - started, 3)
                assert response.status_code == 200
                preferred = response.json()
                assert preferred["eligible_total"] == len(eligible) == mot_eligible
                assert preferred["recipe"]["ingredients"] == list(min(eligible, key=score).ingredients)
                assert preferred["recipe"] == last["recipes"][0] and preferred["recipe"] not in first["recipes"]
                assert optimize(game, "Mot", MOT_OWNED, "progression")["missing"] == []
                telos_plan = optimize(game, "Orpheus Telos", TELOS_ORDINARY, "progression")
                assert telos_plan["operations"] == 1 and not telos_plan["missing"]

                assert "Trafuri" in allowed(game, "Sati") and "Trafuri" not in allowed(game, "Orpheus")
                assert entities[game]["Pixie"]["inherits"] == "recovery" and "Mudo" not in allowed(game, "Pixie")
                assert entities[game]["Alp"]["inherits"] == "recovery" and "Mudo" in entities[game]["Alp"]["skills"] and "Mudo" in allowed(game, "Alp")
                assert entities[game]["Parvati"]["inherits"] == "ice" and "Mudo" in allowed(game, "Parvati")
                lilim = build(game, "Lilim", ["Agi", "Bufu", "Garu", "Zio"], ("Pixie", "Nekomata", "Angel"), "classic")
                assert lilim["status"] == "found" and lilim["operations"] == 1
                jack = build(game, "Jack Frost", ["Dia"], ("Pixie", "Unicorn"), "classic")
                assert jack["status"] == "found" and jack["operations"] == 1
                valkyrie = build(game, "Valkyrie", ["Tarukaja"], ("Forneus", "Yomotsu Shikome"))
                assert valkyrie["status"] == "found" and valkyrie["operations"] == 1
                telos_skill = build(game, "Orpheus Telos", ["Victory Cry"], TELOS_ORDINARY)
                assert telos_skill["status"] == "found" and telos_skill["operations"] == 1
                assert telos_skill["nodes"][-1]["level"] == 97 and telos_skill["nodes"][-1]["recipe"]["kind"] == "normal"
                sati = build(game, "Sati", ["Trafuri"], ("Sati",))
                assert sati["status"] == "found" and sati["operations"] == 0 and sati["nodes"][-1]["level"] == 31
                assert build(game, "Orpheus", ["Trafuri"])["status"] == "unsupported"
                # Conservative plateau is not a hard in-game upper bound:
                # Telos has zero innate and a fixed six spread, so no false
                # native-capacity proof solely from a six/five lower bound.
                desired = sorted(allowed(game, "Orpheus Telos") - {"Victory Cry"})[:(7 if game == "p3-fes" else 6)]
                limited = build(game, "Orpheus Telos", desired, TELOS_FIXED)
                assert limited["status"] == "incomplete" and limited["reason"] in {"search_limit", "scope_limited", "native_capacity"}

            assert "Black Viper" in allowed("p3-fes", "Orpheus") and "Black Viper" not in allowed("p3p", "Orpheus")
            assert "Black Viper" in allowed("p3p", "Satan")

            identifiers = []
            for game in EDITIONS:
                prefs = {"game": game, "locale": "ja"} if game == EDITIONS[0] else {"game": game}
                response = client.patch("/api/me", headers=headers, json={"preferences": prefs})
                assert response.status_code == 200
                assert response.json()["preferences"]["game"] == game and response.json()["preferences"]["locale"] == "ja"
                for record in (
                    {"game": game, "kind": "owned", "entity": "Jack Frost"},
                    {"game": game, "kind": "plan", "entity": "Jack Frost", "title": "Shared plan",
                     "payload": {"owned": ["Jack Frost"], "mode": "progression"}},
                ):
                    created = client.post("/api/records", headers=headers, json=record)
                    assert created.status_code == 201
                    identifiers.append(created.json()["id"])
                    assert client.post("/api/records", headers=headers, json=record).status_code == 409
            assert len(set(identifiers)) == 16
            for game, target, status in (("p3-fes", "Orpheus", 201), ("p3p", "Orpheus", 422), ("p3p", "Satan", 201)):
                response = client.post("/api/records", headers=headers, json={
                    "game": game, "kind": "build", "entity": target, "title": "Black Viper", "payload": {"skills": ["Black Viper"]},
                })
                assert response.status_code == status
            records = client.get("/api/records", headers=headers).json()
            assert len(records) == 18
            with browser() as bob:
                bob_headers = register(bob, "bob")
                assert bob.patch("/api/me", headers=bob_headers, json={"preferences": {"game": "p3p", "locale": "ko"}}).status_code == 200
                assert bob.get("/api/records", headers=bob_headers).json() == []
                assert bob.patch("/api/me", headers=headers, json={"preferences": {"locale": "en"}}).status_code == 412
                for identifier in identifiers:
                    assert bob.delete("/api/records/" + identifier, headers=bob_headers).status_code == 404

            cli(monkeypatch)
            assert capsys.readouterr().out.strip() == "p5r snapshot imported."
            cli(monkeypatch, PUBLISHED)
            assert capsys.readouterr().out.splitlines() == [f"{game} snapshot imported." for game in PUBLISHED]
            with sessions.begin() as db:
                assert all(edition_rows(db, game) == dual_rows[game] for game in DUAL)
                original_rules = {game: deepcopy(db.get(Rules, game).data) for game in DUAL}

            for game in DUAL:
                for mutate in (
                    lambda data: data.update(ordinary_specials=[]),
                    lambda data: data.update(unverified_boundaries=[]),
                    lambda data: data.update(unverified_triangle=[]),
                    lambda data: data["inheritance"]["recovery"].append("dark"),
                    lambda data: data["triangle"]["Chariot"].update(Hierophant="Temperance"),
                ):
                    with sessions.begin() as db:
                        invalid = deepcopy(original_rules[game])
                        mutate(invalid)
                        db.get(Rules, game).data = invalid
                    catalog._published.cache_clear()
                    state = available(client)
                    assert not state[game] and all(state[other] for other in EDITIONS if other != game)
                    assert client.get(f"/api/games/{game}/catalog").status_code == 404
                    assert client.patch("/api/me", headers=headers, json={"preferences": {"game": game}}).status_code == 422
                    with sessions.begin() as db:
                        db.get(Rules, game).data = original_rules[game]
                    catalog._published.cache_clear()
                    assert available(client)[game]
                assert client.get(f"/api/games/{game}/catalog").json() == catalogs[game]
                monkeypatch.delitem(catalog.ENGINES, game)
                catalog._published.cache_clear()
                assert not available(client)[game]
                assert client.get(f"/api/games/{game}/catalog").status_code == 404
                assert client.patch("/api/me", headers=headers, json={"preferences": {"game": game}}).status_code == 422
                monkeypatch.setitem(catalog.ENGINES, game, ADAPTERS[game])
            assert client.get("/api/records", headers=headers).json() == records
            assert client.get("/api/me", headers=headers).json()["preferences"]["locale"] == "ja"

            # A deliberately foreign eighth marker fails after every preceding
            # source insert, and the sole transaction rolls back all seven.
            variants = tmp_path / "rollback_snapshots"
            variants.mkdir()
            saved_notes = {}
            for game in EDITIONS[:-1]:
                data = json.loads((loader.DATA_DIR / f"{game}.json").read_text(encoding="utf-8"))
                source = data["sources"][0]
                saved_notes[game] = (source["id"], source["notes"])
                source["notes"] = "Temporary transaction rollback probe " + game
                (variants / f"{game}.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            (variants / "p3p.json").write_text(json.dumps({"edition": "p3-fes"}), encoding="utf-8")
            monkeypatch.setattr(loader, "DATA_DIR", variants)
            inserts = []

            def observe_insert(_conn, _cursor, statement, _params, _context, _executemany):
                if statement.lstrip().upper().startswith("INSERT INTO SOURCES"):
                    inserts.append(True)

            event.listen(engine, "before_cursor_execute", observe_insert)
            try:
                with pytest.raises(ValueError, match="Expected p3p snapshot edition"):
                    cli(monkeypatch, EDITIONS)
            finally:
                event.remove(engine, "before_cursor_execute", observe_insert)
            assert len(inserts) >= 7 and "snapshot imported" not in capsys.readouterr().out
            with sessions.begin() as db:
                for game, (source_id, note) in saved_notes.items():
                    assert db.get(Source, (game, source_id)).notes == note
                assert all(edition_rows(db, game) == before[game] for game in PUBLISHED)
                assert all(edition_rows(db, game) == dual_rows[game] for game in DUAL)
            assert client.get("/api/records", headers=headers).json() == records
    finally:
        catalog._published.cache_clear()
        engine.dispose()
        print("Dual eight-edition production registry isolated timings:", json.dumps(metrics, sort_keys=True))
