"""Actual ten-edition production registry gate with two Tarot titles.

The migrated SQLite file and all transaction variants live under pytest
 tmp_path; the production adapter bindings must be exact and separate.
"""
import hashlib
import json
import sys
from copy import deepcopy
from pathlib import Path
from time import perf_counter
from unittest.mock import Mock

import pytest
from alembic import command
from alembic.config import Config
from app import catalog, db as database_module, security, seed as loader
from app.catalog_models import Edition, Entity, LearnedSkill, Rules, Skill, Source, SpecialRecipe
from app.db import get_db, make_engine
from app.main import app
from app.summoning_p2 import InnocentSinSummoning, EternalPunishmentSummoning
from fastapi.testclient import TestClient
from sqlalchemy import event, select
from sqlalchemy.orm import Session, sessionmaker

ORIGIN = "https://compendium.example"
OWNER = "X-Velvet-Expected-User"
BACKEND = Path(__file__).resolve().parents[1]
PUBLISHED = ("p5r", "p5", "p3r", "p4g", "p4", "p3", "p3-fes", "p3p")
P2 = ("p2-is", "p2-ep")
EDITIONS = (*PUBLISHED, *P2)
ADAPTERS = {"p2-is": InnocentSinSummoning, "p2-ep": EternalPunishmentSummoning}
COUNTS = dict(zip(EDITIONS, (232, 210, 194, 205, 187, 145, 169, 173, 152, 163), strict=True))
MODELS = (Entity, Skill, LearnedSkill, SpecialRecipe, Source, Rules)
# Data gate pins final artifact bytes, not a reconstruction from the other title.
SHA256 = {
    "p2-is": "666559ED318AEBE5A995DECB6EF5C3B1FCF76FDFFA61FB89E4A3BFC9280F438D",
    "p2-ep": "47D14DAA9CAF6B172C9A15D729815FF9375ED0BEB27CB287622240474E024D79",
}


def source_snapshot(game):
    content = (BACKEND / "data" / f"{game}.json").read_bytes()
    assert hashlib.sha256(content).hexdigest().upper() == SHA256[game]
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


@pytest.mark.parametrize("game", P2)
def test_candidate_profiles_reject_bad_snapshots_before_sql(game, tmp_path, monkeypatch):
    snapshot = source_snapshot(game)
    loader.check_snapshot(snapshot, game)
    db = Mock(spec=Session)
    assert catalog.ENGINES[game] is ADAPTERS[game]
    monkeypatch.delitem(catalog.ENGINES, game)
    with pytest.raises(ValueError, match="No registered adapter"):
        loader.seed(db, edition=game)
    assert db.mock_calls == []
    monkeypatch.setitem(catalog.ENGINES, game, ADAPTERS[game])
    other = "p2-ep" if game == "p2-is" else "p2-is"

    def tarot(data):
        return next(row for rows in data["rules"]["summoning"].values() for row in rows if row["kind"] == "tarot")

    def ordinary(data):
        return next(row for row in data["entities"] if row["skills"])

    def extras(data):
        return next(row["p2"]["extra_skills"] for row in data["entities"] if row["p2"]["extra_skills"])

    variants = [
        lambda x: x.update(edition=other),
        lambda x: x["rules"].update(metadata=source_snapshot(other)["rules"]["metadata"]),
        lambda x: x["rules"]["metadata"].update(mechanics="fusion"),
        lambda x: x["rules"]["metadata"].update(learned_skill_basis="level"),
        lambda x: x["rules"]["metadata"].update(max_ingredients=False),
        lambda x: x["rules"]["metadata"]["features"].update(tarot_summoning=1),
        lambda x: x["rules"]["metadata"]["platform_coverage"].update(port_specific_complete=True),
        lambda x: x["rules"]["metadata"]["affinity_elements"].reverse(),
        lambda x: x["rules"].update(arcana={}),
        lambda x: x["specials"].append({"result": ordinary(x)["name"], "ingredients": ["A", "B"], "source_id": ordinary(x)["source_id"]}),
        lambda x: ordinary(x).update(special=True),
        lambda x: ordinary(x)["skills"].update({next(iter(ordinary(x)["skills"])): 0}),
        lambda x: ordinary(x)["skills"].update({next(iter(ordinary(x)["skills"])): 9}),
        lambda x: ordinary(x).update(level=53.1),
        lambda x: ordinary(x)["p2"].update(base_sp=True),
        lambda x: ordinary(x)["p2"].update(party_affinity={}),
        lambda x: extras(x)[0].update(source_id=f"{other}-extras"),
        lambda x: x["skills"][0].update(transferable=True),
        lambda x: tarot(x).update(count=0),
        lambda x: tarot(x).update(count=True),
        lambda x: tarot(x).update(source_id=f"{other}-tarot"),
        lambda x: tarot(x).update(arcana="Not an Arcana"),
        lambda x: x["rules"]["summoning"].pop(ordinary(x)["name"]),
        lambda x: next(row for rows in x["rules"]["summoning"].values() for row in rows if row["kind"] == "mutation").update({"from": "Not a Persona"}),
    ]
    if game == "p2-ep":
        variants.append(lambda x: x["rules"]["summoning"].update(Nannar=[
            {"kind": "tarot", "arcana": "Moon", "count": 301, "material_card": "Moon of Ur",
             "condition": None, "source_id": "p2-ep-tarot"},
        ]))
    path = tmp_path / "bad.json"
    for change in variants:
        invalid = deepcopy(snapshot)
        change(invalid)
        path.write_text(json.dumps(invalid, ensure_ascii=False), encoding="utf-8")
        with pytest.raises(ValueError):
            loader.seed(db, path, edition=game)
        assert db.mock_calls == []


def test_actual_two_title_ten_edition_production_gate(tmp_path, monkeypatch, capsys):
    for game, adapter in ADAPTERS.items():
        assert catalog.ENGINES[game] is adapter
    snapshots = {game: source_snapshot(game) for game in P2}
    engine = make_engine(f"sqlite:///{(tmp_path / 'ten_editions.db').as_posix()}")
    metrics = {}
    catalog._published.cache_clear()
    try:
        # Never connect to the user's existing database; Alembic and CLI use
        # only this disposable binding.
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
            assert all(db.get(Edition, game).engine is None and db.get(Rules, game) is None for game in P2)
            before_royal = edition_rows(db, "p5r")
        with browser() as client:
            state = available(client)
            assert len(state) == 18 and state["p5r"] and not any(state[game] for game in P2)
            headers = register(client, "alice")
            for game in P2:
                assert client.get(f"/api/games/{game}/catalog").status_code == 404
                assert client.get(f"/api/games/{game}/summoning", params={"target": "Jack Frost"}).status_code == 404
                assert client.patch("/api/me", headers=headers, json={"preferences": {"game": game}}).status_code == 422
            started = perf_counter()
            cli(monkeypatch, EDITIONS)
            metrics["atomic_ten_seed_s"] = round(perf_counter() - started, 3)
            assert capsys.readouterr().out.splitlines() == [f"{game} snapshot imported." for game in EDITIONS]
            with sessions.begin() as db:
                before = {game: edition_rows(db, game) for game in EDITIONS}
                assert before["p5r"] == before_royal
                assert all(not before[game]["special_recipes"] for game in P2)
                assert [len(before[game]["entity_skills"]) for game in P2] == [872, 908]
            assert all(available(client)[game] for game in EDITIONS)
            started = perf_counter()
            catalogs = {}
            for game in EDITIONS:
                resp = client.get(f"/api/games/{game}/catalog")
                assert resp.status_code == 200, (game, resp.text[:500])
                catalogs[game] = resp.json()
                assert len(catalogs[game]["entities"]) == COUNTS[game]
            metrics["ten_cold_catalogs_s"] = round(perf_counter() - started, 3)
            info = catalog._published.cache_info()
            assert info.currsize == 10 <= info.maxsize
            for game in EDITIONS:
                assert client.get(f"/api/games/{game}/catalog").json() == catalogs[game]
            after = catalog._published.cache_info()
            assert after.misses == info.misses and after.hits == info.hits + 10
            assert set(catalogs["p5r"]) == set(catalogs["p5"]) == {"entities", "skills", "sources"}
            assert all(set(catalogs[game]) == {"entities", "skills", "sources", "metadata"} for game in EDITIONS[2:])

            entities = {game: {row["name"]: row for row in data["entities"]} for game, data in catalogs.items()}
            for game, raw in snapshots.items():
                public = catalogs[game]
                assert public["metadata"] == raw["rules"]["metadata"]
                assert entities[game] == {row["name"]: row for row in raw["entities"]}
                assert {row["name"]: row for row in public["skills"]} == {row["name"]: row for row in raw["skills"]}
                assert {row["id"]: row for row in public["sources"]} == {row["id"]: row for row in raw["sources"]}
                assert all(type(rank) is int and 1 <= rank <= 8 for row in entities[game].values() for rank in row["skills"].values())
                assert sum(len(row["p2"]["extra_skills"]) for row in entities[game].values()) == (194 if game == "p2-is" else 220)
                # All 315 public requirement responses round-trip typed source
                # rows, including the reserved "from" alias for mutation.
                for target, methods in raw["rules"]["summoning"].items():
                    response = client.get(f"/api/games/{game}/summoning", params={"target": target})
                    assert response.status_code == 200, (game, target, response.text)
                    assert response.json() == {"target": target, "methods": methods}

            assert entities["p2-is"]["Jack Frost"]["skills"] == {"Bufu": 1, "Sonic Punch": 2, "Patra": 4, "Sukukaja": 6, "Bufula": 8}
            assert entities["p2-ep"]["Jack Frost"]["skills"] == {"Bufu": 1, "Sonic Punch": 2, "Patra": 3, "Suku Kaja": 4, "Bufula": 5}
            assert entities["p2-is"]["Jack Frost"]["p2"]["physical_attack"] == 66
            assert entities["p2-ep"]["Jack Frost"]["p2"]["physical_attack"] == 63
            assert entities["p2-is"]["Abe no Seimei"]["level"] == 41 and entities["p2-ep"]["Abe no Seimei"]["level"] == 49

            def plan(game, target, tarot=0, free=0, materials=()):
                response = client.post(f"/api/games/{game}/summoning-plan", json={
                    "target": target, "tarot_count": tarot, "free_count": free, "material_cards": list(materials),
                })
                assert response.status_code == 200, response.text
                assert response.headers["Cache-Control"] == "no-store"
                return response.json()

            for game, cost, material in (("p2-is", 4, "Fuuma's Grimoire"), ("p2-ep", 5, "Book of the Fuuma")):
                missing = plan(game, "Jack Frost", 20, 30)
                assert (missing["required_tarot"], missing["direct_tarot_used"], missing["free_tarot_used"], missing["missing_tarot"]) == (72, 20, 30, 22)
                assert missing["status"] == "missing_cards" and missing["basis"] == "card_requirements_only"
                met = plan(game, "Jack Frost", 20, 999)
                assert met["status"] == "card_requirements_met" and met["free_tarot_used"] == 52 and met["missing_tarot"] == 0
                fool = plan(game, "Fuuma Kotarou", cost - 1, 999, (material,))
                assert fool["arcana"] == "Fool" and fool["free_tarot_used"] == 0 and fool["missing_tarot"] == 1
                card = plan(game, "Fuuma Kotarou", cost)
                assert card["missing_tarot"] == 0 and card["material_required"] == material and card["material_present"] is False
                assert card["status"] == "missing_cards"
                assert plan(game, "Fuuma Kotarou", cost, 999, (material,))["status"] == "card_requirements_met"
                story = plan(game, snapshots[game]["rules"]["metadata"]["default_persona"], 999, 999)
                assert story["status"] == "not_applicable" and story["required_tarot"] is None and story["missing_tarot"] is None
                unknown = client.post(f"/api/games/{game}/summoning-plan", json={
                    "target": "Fuuma Kotarou", "tarot_count": 0, "free_count": 0,
                    "material_cards": ["Book of the Fuuma" if game == "p2-is" else "Fuuma's Grimoire"],
                })
                assert unknown.status_code == 422 and unknown.json()["detail"] == "Unknown material card in this edition."
                for path, body in (("fuse", {"ingredients": ["Jack Frost", "Abe no Seimei"]}),
                                   ("recipes/preferred", {"target": "Jack Frost", "owned": [], "lineage": ["Jack Frost"]}),
                                   ("optimize", {"target": "Jack Frost", "owned": []}),
                                   ("optimize-build", {"target": "Jack Frost", "wanted": ["Bufu"], "owned": []})):
                    denied = client.post(f"/api/games/{game}/{path}", json=body)
                    assert denied.status_code == 422 and denied.json()["detail"] == catalog.SUMMONING_ONLY
                for path in ("recipes", "allowed-skills"):
                    denied = client.get(f"/api/games/{game}/{path}", params={"target": "Jack Frost"})
                    assert denied.status_code == 422 and denied.json()["detail"] == catalog.SUMMONING_ONLY
            for game in PUBLISHED:
                denied = client.get(f"/api/games/{game}/summoning", params={"target": "Jack Frost"})
                assert denied.status_code == 422 and denied.json()["detail"] == catalog.FUSION_ONLY
                denied = client.post(f"/api/games/{game}/summoning-plan", json={"target":"Jack Frost","tarot_count":0,"free_count":0})
                assert denied.status_code == 422 and denied.json()["detail"] == catalog.FUSION_ONLY
            for target, counts in (("Nannar", ("292", "301")), ("Satan", ("384", "396"))):
                unknown = plan("p2-ep", target, 999, 999)
                assert unknown["status"] == "unverified"
                assert all(unknown[key] is None for key in ("arcana", "required_tarot", "direct_tarot_used", "free_tarot_used", "missing_tarot"))
                assert all(value in unknown["methods"][0]["condition"] for value in counts)
            assert plan("p2-ep", "Pairika")["required_tarot"] == 80
            assert plan("p2-is", "Pairika")["required_tarot"] == 88
            assert plan("p2-ep", "Ankou")["required_tarot"] == 176
            assert "unlock" in plan("p2-ep", "Pallas Athena", 999)["methods"][0]["condition"]

            identifiers = []
            for game in EDITIONS:
                preferences = {"game": game, "locale": "ja"} if game == EDITIONS[0] else {"game": game}
                response = client.patch("/api/me", headers=headers, json={"preferences": preferences})
                assert response.status_code == 200 and response.json()["preferences"]["locale"] == "ja"
                kinds = ("owned", "favorite", "pin", "goal") if game in P2 else ("owned", "plan")
                for kind in kinds:
                    expected = {"game": game, "kind": kind, "entity": "Jack Frost", "title": "Shared title"}
                    if kind == "plan":
                        expected["payload"] = {"owned": ["Jack Frost"], "mode": "progression"}
                    created = client.post("/api/records", headers=headers, json=expected)
                    assert created.status_code == 201
                    identifiers.append(created.json()["id"])
                if game in P2:
                    for kind, payload in (("plan", {"owned": []}), ("build", {"skills": ["Bufu"]})):
                        denied = client.post("/api/records", headers=headers, json={
                            "game": game, "kind": kind, "entity": "Jack Frost", "title": "Unsupported", "payload": payload,
                        })
                        assert denied.status_code == 422 and denied.json()["detail"] == catalog.SUMMONING_ONLY
                    foreign = next(iter(entities["p2-ep" if game == "p2-is" else "p2-is"].keys() - entities[game].keys()))
                    assert client.post("/api/records", headers=headers, json={"game":game,"kind":"owned","entity":foreign}).status_code == 422
            assert len(identifiers) == len(set(identifiers)) == 24
            records = client.get("/api/records", headers=headers).json()
            assert len(records) == 24
            with browser() as bob:
                bob_headers = register(bob, "bob")
                assert bob.patch("/api/me", headers=bob_headers, json={"preferences": {"game": "p2-is", "locale": "ko"}}).status_code == 200
                assert bob.get("/api/records", headers=bob_headers).json() == []
                assert bob.patch("/api/me", headers=headers, json={"preferences": {"locale": "en"}}).status_code == 412
                for identifier in identifiers:
                    assert bob.delete("/api/records/" + identifier, headers=bob_headers).status_code == 404

            cli(monkeypatch)
            assert capsys.readouterr().out.strip() == "p5r snapshot imported."
            cli(monkeypatch, P2)
            assert capsys.readouterr().out.splitlines() == [f"{game} snapshot imported." for game in P2]
            with sessions.begin() as db:
                assert all(edition_rows(db, game) == before[game] for game in EDITIONS)
                original = {game: deepcopy(db.get(Rules, game).data) for game in P2}

            for game in P2:
                other = "p2-ep" if game == "p2-is" else "p2-is"
                for mutate in (
                    lambda data: data["metadata"].update(mechanics="fusion"),
                    lambda data: data["metadata"]["platform_coverage"].update(port_specific_complete=True),
                    lambda data: data["summoning"].pop("Jack Frost"),
                    lambda data: next(row for rows in data["summoning"].values() for row in rows if row["kind"] == "tarot").update(source_id=f"{other}-tarot"),
                ):
                    with sessions.begin() as db:
                        invalid = deepcopy(original[game])
                        mutate(invalid)
                        db.get(Rules, game).data = invalid
                    catalog._published.cache_clear()
                    state = available(client)
                    assert not state[game] and all(state[other_game] for other_game in EDITIONS if other_game != game)
                    assert client.get(f"/api/games/{game}/catalog").status_code == 404
                    assert client.get(f"/api/games/{game}/summoning", params={"target":"Jack Frost"}).status_code == 404
                    assert client.patch("/api/me", headers=headers, json={"preferences": {"game": game}}).status_code == 422
                    with sessions.begin() as db:
                        db.get(Rules, game).data = original[game]
                    catalog._published.cache_clear()
                    assert available(client)[game]
                assert client.get(f"/api/games/{game}/catalog").json() == catalogs[game]
                monkeypatch.delitem(catalog.ENGINES, game)
                catalog._published.cache_clear()
                assert not available(client)[game]
                assert client.get(f"/api/games/{game}/catalog").status_code == 404
                monkeypatch.setitem(catalog.ENGINES, game, ADAPTERS[game])
            assert client.get("/api/records", headers=headers).json() == records
            assert client.get("/api/me", headers=headers).json()["preferences"]["locale"] == "ja"

            # A deliberately foreign tenth marker fails after nine actual
            # source insert operations; the sole CLI transaction rolls all back.
            variants = tmp_path / "rollback_snapshots"
            variants.mkdir()
            saved_notes = {}
            for game in EDITIONS[:-1]:
                data = json.loads((loader.DATA_DIR / f"{game}.json").read_text(encoding="utf-8"))
                source = data["sources"][0]
                saved_notes[game] = (source["id"], source["notes"])
                source["notes"] = "Temporary transaction rollback probe " + game
                (variants / f"{game}.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            (variants / "p2-ep.json").write_text(json.dumps({"edition": "p2-is"}), encoding="utf-8")
            monkeypatch.setattr(loader, "DATA_DIR", variants)
            inserts = []

            def observe_insert(_conn, _cursor, statement, _params, _context, _executemany):
                if statement.lstrip().upper().startswith("INSERT INTO SOURCES"):
                    inserts.append(True)

            event.listen(engine, "before_cursor_execute", observe_insert)
            try:
                with pytest.raises(ValueError, match="Expected p2-ep snapshot edition"):
                    cli(monkeypatch, EDITIONS)
            finally:
                event.remove(engine, "before_cursor_execute", observe_insert)
            assert len(inserts) >= 9 and "snapshot imported" not in capsys.readouterr().out
            with sessions.begin() as db:
                for game, (source_id, note) in saved_notes.items():
                    assert db.get(Source, (game, source_id)).notes == note
                assert all(edition_rows(db, game) == before[game] for game in EDITIONS)
            assert client.get("/api/records", headers=headers).json() == records
    finally:
        catalog._published.cache_clear()
        engine.dispose()
        print("P2 ten-edition isolated production registry timings:", json.dumps(metrics, sort_keys=True))
