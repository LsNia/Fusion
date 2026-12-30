"""Actual thirteen-edition production gate with the independent Strikers adapter.

Migrations, seed, rule corruption and rollback probes use a disposable
SQLite database, while the production adapter binding must be exact.
"""
import hashlib
import json
import sys
from copy import deepcopy
from pathlib import Path
from unittest.mock import Mock

import pytest
from alembic import command
from alembic.config import Config
from app import catalog, db as database_module, security, seed as loader
from app.catalog_models import Edition, Entity, LearnedSkill, Rules, Skill, Source, SpecialRecipe
from app.db import get_db, make_engine
from app.fusion_strikers import StrikersFusion
from app.main import app
from fastapi.testclient import TestClient
from sqlalchemy import event, select
from sqlalchemy.orm import Session, sessionmaker

ORIGIN = "https://compendium.example"
OWNER = "X-Velvet-Expected-User"
BACKEND = Path(__file__).resolve().parents[1]
PUBLISHED = ("p5r", "p5", "p3r", "p4g", "p4", "p3", "p3-fes", "p3p", "p2-is", "p2-ep", "p1-ps1", "p1-psp")
EDITIONS = (*PUBLISHED, "p5s")
MODELS = (Entity, Skill, LearnedSkill, SpecialRecipe, Source, Rules)
SHA256 = "AD0224177CB400DBCF36A5C69B5022DA9AF1CA7623422F714849A81FC0D4D8FE"
RECIPE_COUNT = 352


def source_snapshot():
    content = (BACKEND / "data" / "p5s.json").read_bytes()
    assert hashlib.sha256(content).hexdigest().upper() == SHA256
    return json.loads(content)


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
    created = client.post("/api/auth/register", json={
        "email": f"{name}@example.com", "password": "test-password-123", "display_name": name,
    })
    assert created.status_code == 201
    return {OWNER: created.json()["id"]}


def browser():
    return TestClient(app, base_url=ORIGIN, headers={"X-Velvet": "1", "Origin": ORIGIN})


def recipe_row(data):
    return next(row for rows in data["rules"]["strikers_recipes"].values() for row in rows)


def test_strikers_candidate_profiles_reject_bad_snapshots_before_sql(tmp_path, monkeypatch):
    snapshot = source_snapshot()
    loader.check_snapshot(snapshot, "p5s")
    db = Mock(spec=Session)
    assert catalog.ENGINES["p5s"] is StrikersFusion
    monkeypatch.delitem(catalog.ENGINES, "p5s")
    with pytest.raises(ValueError, match="No registered adapter"):
        loader.seed(db, edition="p5s")
    assert db.mock_calls == []
    monkeypatch.setitem(catalog.ENGINES, "p5s", StrikersFusion)

    def ordinary(data):
        return next(row for row in data["entities"] if row["name"] == "Arsene")

    def change_min(data):
        first = recipe_row(data)["ingredients"][0]
        first["min_level"] = first["min_level"] + 1 if first["min_level"] < 99 else first["min_level"] - 1

    variants = [
        lambda x: x.update(edition="p5r"),
        lambda x: x["rules"].update(metadata={"mechanics": "fusion"}),
        lambda x: x["rules"]["metadata"].update(mechanics="fusion"),
        lambda x: x["rules"]["metadata"].update(max_ingredients=False),
        lambda x: x["rules"]["metadata"].update(strikers_max_ingredients=6),
        lambda x: x["rules"]["metadata"].update(learned_skill_basis="rank"),
        lambda x: x["rules"]["metadata"].update(inheritance_scope="ordinary_native_donor"),
        lambda x: x["rules"]["metadata"]["features"].update(strikers_fusion=1),
        lambda x: x["rules"]["metadata"]["features"].update(treasures=True),
        lambda x: x["rules"]["metadata"]["source_only"].clear(),
        lambda x: x["rules"]["metadata"]["affinity_elements"].reverse(),
        lambda x: x["rules"].update(arcana={}),
        lambda x: x["specials"].append({"result": ordinary(x)["name"], "ingredients": ["A", "B"], "source_id": ordinary(x)["source_id"]}),
        lambda x: ordinary(x).update(special=True),
        lambda x: ordinary(x).update(treasure=True),
        lambda x: ordinary(x).update(level=2),
        lambda x: ordinary(x)["skills"].update({next(iter(ordinary(x)["skills"])): True}),
        lambda x: ordinary(x)["p5s"].update(combo_skills=[{"name":"not-a-skill","source_id":"p5s-combos"}]),
        lambda x: x["skills"][0].update(transferable=True),
        lambda x: x["rules"]["strikers_recipes"].pop("Arsene"),
        lambda x: recipe_row(x)["ingredients"][0].update(name="not-a-persona"),
        lambda x: recipe_row(x)["ingredients"][0].update(min_level=0),
        lambda x: recipe_row(x)["ingredients"][0].update(min_level=True),
        lambda x: recipe_row(x)["ingredients"].append(deepcopy(recipe_row(x)["ingredients"][0])),
        lambda x: recipe_row(x).update(source_id="p5r-rules"),
        change_min,
        lambda x: x["rules"]["strikers_acquisitions"].pop("Arsene"),
        lambda x: x["rules"]["strikers_acquisitions"]["Arsene"].update(area="Fake Jail"),
        lambda x: x["rules"]["strikers_acquisitions"]["Arsene"].update(source_id="p5r-rules"),
    ]
    path = tmp_path / "bad.json"
    for change in variants:
        invalid = deepcopy(snapshot)
        change(invalid)
        path.write_text(json.dumps(invalid, ensure_ascii=False), encoding="utf-8")
        with pytest.raises(ValueError):
            loader.seed(db, path, edition="p5s")
        assert db.mock_calls == []


def model_reachable(target, owned, mode, raw, entities):
    """Independent finite fixed-point reachability, not the adapter search."""
    recipes, acquisitions = raw["strikers_recipes"], raw["strikers_acquisitions"]
    reachable = set(owned) | (set(acquisitions) - {target})
    changed = True
    while changed:
        before = len(reachable)
        for result, rows in recipes.items():
            for row in rows:
                if all(i["name"] in reachable for i in row["ingredients"]) and (
                    mode == "classic" or all(
                        i["name"] in owned or i["min_level"] < entities[result]["level"] for i in row["ingredients"]
                    )
                ):
                    reachable.add(result)
        changed = len(reachable) > before
    return target in reachable


def test_actual_strikers_thirteen_edition_production_gate(tmp_path, monkeypatch, capsys):
    assert catalog.ENGINES["p5s"] is StrikersFusion
    snapshot = source_snapshot()
    engine = make_engine(f"sqlite:///{(tmp_path / 'thirteen_editions.db').as_posix()}")
    catalog._published.cache_clear()
    try:
        # Alembic and CLI use only this disposable binding.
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

        cli(monkeypatch)
        assert capsys.readouterr().out.strip() == "p5r snapshot imported."
        with sessions.begin() as db:
            assert db.get(Edition, "p5s").engine is None and db.get(Rules, "p5s") is None
            before_royal = edition_rows(db, "p5r")
        with browser() as client:
            state = available(client)
            assert len(state) == 18 and state["p5r"] and not state["p5s"]
            headers = register(client, "alice")
            assert client.get("/api/games/p5s/catalog").status_code == 404
            assert client.get("/api/games/p5s/strikers-recipes", params={"target":"Arsene"}).status_code == 404
            assert client.patch("/api/me", headers=headers, json={"preferences": {"game": "p5s"}}).status_code == 422

            cli(monkeypatch, EDITIONS)
            assert capsys.readouterr().out.splitlines() == [f"{game} snapshot imported." for game in EDITIONS]
            with sessions.begin() as db:
                before = {game: edition_rows(db, game) for game in EDITIONS}
                assert before["p5r"] == before_royal
                assert len(before["p5s"]["entity_skills"]) == 360 and not before["p5s"]["special_recipes"]
            assert all(available(client)[game] for game in EDITIONS)
            catalogs = {}
            for game in EDITIONS:
                resp = client.get(f"/api/games/{game}/catalog")
                assert resp.status_code == 200, (game, resp.text[:500])
                catalogs[game] = resp.json()
            info = catalog._published.cache_info()
            assert info.currsize == 13 and info.maxsize >= 14
            for game in EDITIONS:
                assert client.get(f"/api/games/{game}/catalog").json() == catalogs[game]
            after = catalog._published.cache_info()
            assert after.misses == info.misses and after.hits == info.hits + 13
            assert set(catalogs["p5r"]) == set(catalogs["p5"]) == {"entities", "skills", "sources"}
            assert all(set(catalogs[game]) == {"entities", "skills", "sources", "metadata"} for game in EDITIONS[2:])

            public = catalogs["p5s"]
            entities = {row["name"]: row for row in public["entities"]}
            assert public["metadata"] == snapshot["rules"]["metadata"]
            assert entities == {row["name"]: row for row in snapshot["entities"]}
            assert {row["name"]: row for row in public["skills"]} == {row["name"]: row for row in snapshot["skills"]}
            assert {row["id"]: row for row in public["sources"]} == {row["id"]: row for row in snapshot["sources"]}
            assert len(entities) == 67 and len(public["skills"]) == 215
            assert all(not row["treasure"] and not row["trait"] for row in entities.values())
            assert all(not row["transferable"] and not row["unique"] for row in public["skills"])
            assert len({name for row in entities.values() for name in row["skills"]}) == 214
            assert all(0 <= level <= 99 for row in entities.values() for level in row["skills"].values())
            raw = snapshot["rules"]
            assert len(raw["strikers_acquisitions"]) == 42 and "Archangel" not in raw["strikers_acquisitions"]

            def requirements(target):
                result = client.get("/api/games/p5s/strikers-recipes", params={"target": target})
                assert result.status_code == 200, result.text
                return result.json()

            def direct(ingredients, levels=None, target=None):
                payload = {"ingredients": list(ingredients)}
                if levels is not None:
                    payload["current_levels"] = list(levels)
                if target is not None:
                    payload["target"] = target
                response = client.post("/api/games/p5s/strikers-fuse", json=payload)
                assert response.status_code == 200, response.text
                assert response.headers["Cache-Control"] == "no-store"
                return response.json()

            def plan(target, owned=(), mode="progression"):
                payload = {"target": target, "owned": list(owned), "mode": mode}
                response = client.post("/api/games/p5s/strikers-plan", json=payload)
                assert response.status_code == 200, response.text
                assert response.headers["Cache-Control"] == "no-store"
                return response.json()

            # All verified reverse rows round-trip exactly, then direct
            # target-selected replay verifies every minimum and source.
            corpus = []
            for target, rows in raw["strikers_recipes"].items():
                result = requirements(target)
                expected = [{"result": target, "ingredients": row["ingredients"],
                             "condition": entities[target]["condition"] or None, "source_id": row["source_id"]}
                            for row in rows]
                assert result["basis"] == "verified_fixed_recipes" and result["target"] == target
                canonical = lambda row: json.dumps(row, ensure_ascii=False, sort_keys=True)
                assert sorted(map(canonical, result["recipes"])) == sorted(map(canonical, expected))
                for row in result["recipes"]:
                    parts = [i["name"] for i in row["ingredients"]]
                    levels = [i["min_level"] for i in row["ingredients"]]
                    match = direct(reversed(parts), reversed(levels), target)
                    assert match["status"] == "matches" and len(match["recipes"]) == 1
                    assert match["recipes"][0]["recipe"] == row and match["recipes"][0]["level_status"] == "met"
                    assert all(check["missing_levels"] == 0 for check in match["recipes"][0]["checks"])
                    corpus.append(row)
            assert len(corpus) == RECIPE_COUNT
            overlap = direct(("Setanta", "Principality"), (31, 27))
            assert {"Kaiwan", "Mitra"} <= {row["recipe"]["result"] for row in overlap["recipes"]}
            lower = direct(("Setanta", "Principality"), (26, 27), "Mitra")
            assert lower["recipes"][0]["level_status"] == "missing"
            assert any(check["missing_levels"] == 5 for check in lower["recipes"][0]["checks"])
            unknown = direct(("Setanta", "Principality"), target="Mitra")
            assert unknown["recipes"][0]["level_status"] == "unknown"
            assert all(check["current_level"] is None and check["missing_levels"] is None for check in unknown["recipes"][0]["checks"])

            # Exhaustively compare actual public route status with an
            # independent reachability oracle for every goal and both modes.
            for target in entities:
                for mode in ("classic", "progression"):
                    route = plan(target, mode=mode)
                    reachable = model_reachable(target, (), mode, raw, entities)
                    assert route["status"] == ("found" if reachable else "no_verified_route")
                    if reachable:
                        assert route["root_id"] == len(route["nodes"]) and route["nodes"][-1]["persona"] == target
                        for node in route["nodes"]:
                            assert node["current_level"] is None and node["training_levels"] is None
                            assert node["training_from_base"] == max(0, node["required_level"] - node["base_level"])
                            if node["origin"] == "acquire":
                                assert node["area"] == raw["strikers_acquisitions"][node["persona"]]["area"]
                    else:
                        classic_reachable = model_reachable(target, (), "classic", raw, entities)
                        assert route["reason"] == ("progression_restricted" if mode == "progression" and classic_reachable else "source_limited")
            some = next(row for row in corpus if row["result"] == "King Frost")
            owned = [{"name": i["name"], "current_level": entities[i["name"]]["level"]} for i in some["ingredients"]]
            owned_route = plan(some["result"], owned)
            assert owned_route["status"] == "found" and owned_route["operations"] == 1 and not owned_route["missing"]
            assert any((node["training_levels"] or 0) > 0 for node in owned_route["nodes"] if node["origin"] == "owned")
            unknown_route = plan(some["result"], [{"name": i["name"]} for i in some["ingredients"]])
            assert unknown_route["status"] == "found" and all(node["training_levels"] is None for node in unknown_route["nodes"])
            already = plan("Arsene", [{"name": "Arsene", "current_level": entities["Arsene"]["level"]}])
            assert already["status"] == "already_owned" and not already["missing"] and already["operations"] == 0

            for path, body in (("fuse", {"ingredients": ["Jack Frost", "Arsene"]}),
                               ("recipes/preferred", {"target": "Jack Frost", "owned": [], "lineage": ["Jack Frost"]}),
                               ("optimize", {"target": "Jack Frost", "owned": []}),
                               ("optimize-build", {"target": "Jack Frost", "wanted": ["Bufu"], "owned": []})):
                denied = client.post(f"/api/games/p5s/{path}", json=body)
                assert denied.status_code == 422 and denied.json()["detail"] == catalog.STRIKERS_ONLY
            for path in ("recipes", "allowed-skills"):
                denied = client.get(f"/api/games/p5s/{path}", params={"target": "Jack Frost"})
                assert denied.status_code == 422 and denied.json()["detail"] == catalog.STRIKERS_ONLY
            denied = client.get("/api/games/p5s/summoning", params={"target":"Jack Frost"})
            assert denied.status_code == 422 and denied.json()["detail"] == catalog.STRIKERS_NOT_SUMMONING
            denied = client.get("/api/games/p5s/spell-cards")
            assert denied.status_code == 422 and denied.json()["detail"] == catalog.STRIKERS_NOT_SPELL_CARD
            for game in PUBLISHED:
                denied = client.get(f"/api/games/{game}/strikers-recipes", params={"target":"Jack Frost"})
                assert denied.status_code == 422 and denied.json()["detail"] == catalog.NOT_STRIKERS
                denied = client.post(f"/api/games/{game}/strikers-fuse", json={"ingredients":["Jack Frost","Arsene"]})
                assert denied.status_code == 422 and denied.json()["detail"] == catalog.NOT_STRIKERS
                denied = client.post(f"/api/games/{game}/strikers-plan", json={"target":"Jack Frost","owned":[]})
                assert denied.status_code == 422 and denied.json()["detail"] == catalog.NOT_STRIKERS
            assert client.get("/api/games/p2-is/summoning", params={"target":"Jack Frost"}).json()["methods"][0]["count"] == 72
            assert client.post("/api/games/p1-ps1/spell-fuse", json={"cards":["Preta","Hoodlum"]}).json()["result"] == "Lilim"

            identifiers = []
            for game in EDITIONS:
                preferences = {"game": game, "locale": "ja"} if game == EDITIONS[0] else {"game": game}
                response = client.patch("/api/me", headers=headers, json={"preferences": preferences})
                assert response.status_code == 200 and response.json()["preferences"]["locale"] == "ja"
                kinds = ("owned", "favorite", "pin", "goal") if game in ("p1-ps1","p1-psp","p2-is","p2-ep","p5s") else ("owned", "plan")
                for kind in kinds:
                    expected = {"game":game,"kind":kind,"entity":"Jack Frost","title":"Shared title"}
                    if kind == "plan":
                        expected["payload"] = {"owned":["Jack Frost"],"mode":"progression"}
                    created = client.post("/api/records", headers=headers, json=expected)
                    assert created.status_code == 201
                    identifiers.append(created.json()["id"])
            assert len(identifiers) == len(set(identifiers)) == 36
            for kind, payload in (("plan", {"owned": []}), ("build", {"skills": ["Bufu"]})):
                denied = client.post("/api/records", headers=headers, json={
                    "game":"p5s","kind":kind,"entity":"Jack Frost","title":"Unsupported","payload":payload,
                })
                assert denied.status_code == 422 and denied.json()["detail"] == catalog.STRIKERS_ONLY
            records = client.get("/api/records", headers=headers).json()
            assert len(records) == 36
            with browser() as bob:
                bob_headers = register(bob, "bob")
                assert bob.patch("/api/me", headers=bob_headers, json={"preferences":{"game":"p5s","locale":"ko"}}).status_code == 200
                assert bob.get("/api/records", headers=bob_headers).json() == []
                assert bob.patch("/api/me", headers=headers, json={"preferences":{"locale":"en"}}).status_code == 412
                for identifier in identifiers:
                    assert bob.delete("/api/records/" + identifier, headers=bob_headers).status_code == 404

            cli(monkeypatch)
            assert capsys.readouterr().out.strip() == "p5r snapshot imported."
            cli(monkeypatch, ("p5s",))
            assert capsys.readouterr().out.strip() == "p5s snapshot imported."
            with sessions.begin() as db:
                assert all(edition_rows(db, game) == before[game] for game in EDITIONS)
                original = deepcopy(db.get(Rules, "p5s").data)

            def corrupt_requirement(data):
                row = next(row for rows in data["strikers_recipes"].values() for row in rows)
                ing = row["ingredients"][0]
                ing["min_level"] = ing["min_level"] + 1 if ing["min_level"] < 99 else ing["min_level"] - 1

            for mutate in (
                lambda data: data["metadata"].update(mechanics="fusion"),
                lambda data: data["metadata"].update(strikers_max_ingredients=6),
                lambda data: data["strikers_recipes"].pop("Arsene"),
                corrupt_requirement,
                lambda data: data["strikers_acquisitions"]["Arsene"].update(area="Fake Jail"),
                lambda data: data["strikers_acquisitions"]["Arsene"].update(source_id="p5r-rules"),
            ):
                with sessions.begin() as db:
                    invalid = deepcopy(original)
                    mutate(invalid)
                    db.get(Rules, "p5s").data = invalid
                catalog._published.cache_clear()
                state = available(client)
                assert not state["p5s"] and all(state[game] for game in PUBLISHED)
                assert client.get("/api/games/p5s/catalog").status_code == 404
                assert client.get("/api/games/p5s/strikers-recipes", params={"target":"Arsene"}).status_code == 404
                assert client.patch("/api/me", headers=headers, json={"preferences":{"game":"p5s"}}).status_code == 422
                with sessions.begin() as db:
                    db.get(Rules, "p5s").data = original
                catalog._published.cache_clear()
                assert available(client)["p5s"]

            with sessions.begin() as db:
                row = db.get(Entity, {"version":"p5s","name":"Arsene"})
                row.level += 1
            catalog._published.cache_clear()
            assert not available(client)["p5s"]
            assert client.get("/api/games/p5s/catalog").status_code == 404
            assert client.patch("/api/me", headers=headers, json={"preferences":{"game":"p5s"}}).status_code == 422
            with sessions.begin() as db:
                db.get(Entity, {"version":"p5s","name":"Arsene"}).level = entities["Arsene"]["level"]
            catalog._published.cache_clear()
            assert available(client)["p5s"]
            assert client.get("/api/games/p5s/catalog").json() == public
            monkeypatch.delitem(catalog.ENGINES, "p5s")
            catalog._published.cache_clear()
            assert not available(client)["p5s"]
            assert client.get("/api/games/p5s/catalog").status_code == 404
            monkeypatch.setitem(catalog.ENGINES, "p5s", StrikersFusion)
            assert client.get("/api/records", headers=headers).json() == records
            assert client.get("/api/me", headers=headers).json()["preferences"]["locale"] == "ja"

            # A foreign thirteenth marker fails after twelve actual writes.
            # Atomic CLI transaction rolls all earlier imports back.
            variants = tmp_path / "rollback_snapshots"
            variants.mkdir()
            saved_notes = {}
            for game in PUBLISHED:
                data = json.loads((loader.DATA_DIR / f"{game}.json").read_text(encoding="utf-8"))
                source = data["sources"][0]
                saved_notes[game] = (source["id"], source["notes"])
                source["notes"] = "Temporary transaction rollback probe " + game
                (variants / f"{game}.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            (variants / "p5s.json").write_text(json.dumps({"edition":"p5r"}), encoding="utf-8")
            monkeypatch.setattr(loader, "DATA_DIR", variants)
            inserts = []
            def observe_insert(_conn, _cursor, statement, _params, _context, _executemany):
                if statement.lstrip().upper().startswith("INSERT INTO SOURCES"):
                    inserts.append(True)
            event.listen(engine, "before_cursor_execute", observe_insert)
            try:
                with pytest.raises(ValueError, match="Expected p5s snapshot edition"):
                    cli(monkeypatch, EDITIONS)
            finally:
                event.remove(engine, "before_cursor_execute", observe_insert)
            assert len(inserts) >= 12 and "snapshot imported" not in capsys.readouterr().out
            with sessions.begin() as db:
                for game, (source_id, note) in saved_notes.items():
                    assert db.get(Source, (game, source_id)).notes == note
                assert all(edition_rows(db, game) == before[game] for game in EDITIONS)
            assert client.get("/api/records", headers=headers).json() == records
    finally:
        catalog._published.cache_clear()
        engine.dispose()
