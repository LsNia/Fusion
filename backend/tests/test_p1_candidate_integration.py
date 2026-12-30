"""Actual twelve-edition production registry gate with two Spell Card ports.

All migration/seed/corruption/rollback probes use a disposable SQLite file;
the independent PS1 and PSP production bindings must be exact.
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
from app.spell_fusion_p1 import Persona1PS1SpellFusion, Persona1PSPSpellFusion
from fastapi.testclient import TestClient
from sqlalchemy import event, select
from sqlalchemy.orm import Session, sessionmaker

ORIGIN = "https://compendium.example"
OWNER = "X-Velvet-Expected-User"
BACKEND = Path(__file__).resolve().parents[1]
PUBLISHED = ("p5r", "p5", "p3r", "p4g", "p4", "p3", "p3-fes", "p3p", "p2-is", "p2-ep")
P1 = ("p1-ps1", "p1-psp")
EDITIONS = (*PUBLISHED, *P1)
ADAPTERS = {"p1-ps1": Persona1PS1SpellFusion, "p1-psp": Persona1PSPSpellFusion}
COUNTS = dict(zip(EDITIONS, (232, 210, 194, 205, 187, 145, 169, 173, 152, 163, 100, 100), strict=True))
MODELS = (Entity, Skill, LearnedSkill, SpecialRecipe, Source, Rules)
SHA256 = {
    "p1-ps1": "0B4815D4ADAD1F1BF8C271989F7569BC57A9F199728FFCF75F58F7C2854CCEC2",
    "p1-psp": "3FB122315B082A7E0210B9F28B468A6D673F7F92DB37797781FBFDE5FCABD875",
}
CONTROLS = (
    ("Preta", "Hoodlum", "Lilim"), ("Jack Frost D", "Cait Sith", "Ame no Uzume"),
    ("Pixie D", "Nacht Kobold", "Urvashi"), ("Ihika", "Mr. Zombie", "Fuutai"),
    ("Slime", "Mr. Zombie", "Janus"), ("Poltergeist", "Slime", "Pixie"),
    ("Gremlin", "Jack Frost D", "Gozu-Tennoh"), ("Megaera", "Kokkuri", "Azrael"),
    ("Paimon", "Zombie Painter", "Loki"), ("Cherub", "Moh Shuvuu", "Yatagarasu"),
)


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


def corrupt_chart(rules):
    chart = rules["card_fusion"]["chart"]
    first = next(iter(chart))
    second = next(iter(chart[first]))
    old = chart[first][second]
    replacement = "Magician" if old != "Magician" else "Lovers"
    chart[first][second] = chart[second][first] = replacement


@pytest.mark.parametrize("game", P1)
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
    other = "p1-psp" if game == "p1-ps1" else "p1-ps1"

    def ordinary(data):
        return next(row for row in data["entities"] if row["name"] == "Seimen Kongou")

    def fixed(data):
        return next(row for row in data["rules"]["totems"] if row["result"] == "Garuda")

    def card(data):
        return next(row for row in data["rules"]["spell_cards"] if row["name"] == "Preta")

    variants = [
        lambda x: x.update(edition=other),
        lambda x: x["rules"].update(metadata=source_snapshot(other)["rules"]["metadata"]),
        lambda x: x["rules"]["metadata"].update(mechanics="fusion"),
        lambda x: x["rules"]["metadata"].update(learned_skill_basis="level"),
        lambda x: x["rules"]["metadata"].update(max_ingredients=False),
        lambda x: x["rules"]["metadata"].update(spell_cards_per_fusion=3),
        lambda x: x["rules"]["metadata"]["features"].update(spell_card_fusion=1),
        lambda x: x["rules"]["metadata"]["platform_coverage"].update(port_specific_complete=True),
        lambda x: x["rules"]["metadata"]["platform_coverage"].update(platform="psp" if game == "p1-ps1" else "ps1"),
        lambda x: x["rules"]["metadata"]["affinity_elements"].reverse(),
        lambda x: x["rules"].update(arcana={}),
        lambda x: x["specials"].append({"result": ordinary(x)["name"], "ingredients": ["A", "B"], "source_id": ordinary(x)["source_id"]}),
        lambda x: ordinary(x).update(special=True),
        lambda x: ordinary(x)["skills"].update({next(iter(ordinary(x)["skills"])): 0}),
        lambda x: ordinary(x)["skills"].update({next(iter(ordinary(x)["skills"])): 2}),
        lambda x: ordinary(x).update(level=6),
        lambda x: ordinary(x)["p1"].update(base_sp=True),
        lambda x: ordinary(x)["p1"].update(party_affinity={}),
        lambda x: x["skills"][0].update(transferable=True),
        lambda x: card(x).update(level=4),
        lambda x: card(x).update(order="Fool"),
        lambda x: card(x).update(source_id=f"{other}-cards"),
        lambda x: card(x).update(transfers=["not a skill"]),
        lambda x: fixed(x).update(item="Wrong Totem"),
        lambda x: fixed(x).update(ingredients=["Preta", "Hoodlum"]),
        lambda x: fixed(x).update(source_id=f"{other}-totems"),
        lambda x: x["rules"]["card_fusion"].update(ordinary_threshold="inclusive"),
        lambda x: x["rules"]["card_fusion"].update(saturate=False),
        lambda x: x["rules"]["card_fusion"].update(generic_totems="unrestricted"),
        lambda x: x["rules"]["card_fusion"].update(threshold_source_id=f"{other}-threshold"),
        lambda x: corrupt_chart(x["rules"]),
    ]
    path = tmp_path / "bad.json"
    for change in variants:
        invalid = deepcopy(snapshot)
        change(invalid)
        path.write_text(json.dumps(invalid, ensure_ascii=False), encoding="utf-8")
        with pytest.raises(ValueError):
            loader.seed(db, path, edition=game)
        assert db.mock_calls == []


def test_actual_two_platform_twelve_edition_production_gate(tmp_path, monkeypatch, capsys):
    for game, adapter in ADAPTERS.items():
        assert catalog.ENGINES[game] is adapter
    snapshots = {game: source_snapshot(game) for game in P1}
    engine = make_engine(f"sqlite:///{(tmp_path / 'twelve_editions.db').as_posix()}")
    metrics = {}
    catalog._published.cache_clear()
    try:
        # Never connect to the user's real database; Alembic and CLI use only
        # this disposable binding.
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
            assert all(db.get(Edition, game).engine is None and db.get(Rules, game) is None for game in P1)
            before_royal = edition_rows(db, "p5r")
        with browser() as client:
            state = available(client)
            assert len(state) == 18 and state["p5r"] and not any(state[game] for game in P1)
            headers = register(client, "alice")
            for game in P1:
                assert client.get(f"/api/games/{game}/catalog").status_code == 404
                assert client.get(f"/api/games/{game}/spell-cards").status_code == 404
                assert client.patch("/api/me", headers=headers, json={"preferences": {"game": game}}).status_code == 422
            started = perf_counter()
            cli(monkeypatch, EDITIONS)
            metrics["atomic_twelve_seed_s"] = round(perf_counter() - started, 3)
            assert capsys.readouterr().out.splitlines() == [f"{game} snapshot imported." for game in EDITIONS]
            with sessions.begin() as db:
                before = {game: edition_rows(db, game) for game in EDITIONS}
                assert before["p5r"] == before_royal
                assert all(not before[game]["special_recipes"] for game in P1)
                assert [len(before[game]["entity_skills"]) for game in P1] == [519, 526]
            assert all(available(client)[game] for game in EDITIONS)
            started = perf_counter()
            catalogs = {}
            for game in EDITIONS:
                resp = client.get(f"/api/games/{game}/catalog")
                assert resp.status_code == 200, (game, resp.text[:500])
                catalogs[game] = resp.json()
                assert len(catalogs[game]["entities"]) == COUNTS[game]
            metrics["twelve_cold_catalogs_s"] = round(perf_counter() - started, 3)
            info = catalog._published.cache_info()
            assert info.currsize == 12 <= info.maxsize
            for game in EDITIONS:
                assert client.get(f"/api/games/{game}/catalog").json() == catalogs[game]
            after = catalog._published.cache_info()
            assert after.misses == info.misses and after.hits == info.hits + 12
            assert set(catalogs["p5r"]) == set(catalogs["p5"]) == {"entities", "skills", "sources"}
            assert all(set(catalogs[game]) == {"entities", "skills", "sources", "metadata"} for game in EDITIONS[2:])

            entities = {game: {row["name"]: row for row in data["entities"]} for game, data in catalogs.items()}
            for game, raw in snapshots.items():
                public = catalogs[game]
                assert public["metadata"] == raw["rules"]["metadata"]
                assert entities[game] == {row["name"]: row for row in raw["entities"]}
                assert {row["name"]: row for row in public["skills"]} == {row["name"]: row for row in raw["skills"]}
                assert {row["id"]: row for row in public["sources"]} == {row["id"]: row for row in raw["sources"]}
                assert all(rank in (1, 3, 4, 5, 7, 8) and type(rank) is int for row in entities[game].values() for rank in row["skills"].values())
                card_catalog = client.get(f"/api/games/{game}/spell-cards")
                assert card_catalog.status_code == 200
                assert card_catalog.json() == {"cards": raw["rules"]["spell_cards"], "totems": raw["rules"]["totems"]}
                assert len(card_catalog.json()["cards"]) == 142 and len(card_catalog.json()["totems"]) == 40
                assert entities[game]["Seimen Kongou"]["level"] == 5
                assert entities[game]["Seimen Kongou"]["p1"]["base_sp"] == 4
                assert entities[game]["Jack Frost"]["elems"][15] == "R"
                assert entities[game]["Garuda"]["elems"][8] == "X"
                assert entities[game]["Amen Ra"]["elems"][19] == "d"
            for name, skill, rank in (("Aonbharr", "Traesto", 5), ("Byakko", "Estoma", 4),
                                      ("Cu Chulainn", "Estoma", 5), ("Otohime", "Traesto", 3),
                                      ("Quetzalcoatl", "Traesto", 4), ("Shouki", "Estoma", 3), ("Urd", "Estoma", 4)):
                assert skill not in entities["p1-ps1"][name]["skills"]
                assert entities["p1-psp"][name]["skills"][skill] == rank

            def direct(game, cards, totem=None):
                response = client.post(f"/api/games/{game}/spell-fuse", json={"cards": list(cards), "totem": totem})
                assert response.status_code == 200, response.text
                assert response.headers["Cache-Control"] == "no-store"
                return response.json()

            def page(game, target, offset=0, limit=200):
                response = client.get(f"/api/games/{game}/spell-recipes", params={"target": target, "offset": offset, "limit": limit})
                assert response.status_code == 200, response.text
                return response.json()

            for game in P1:
                for first, second, result in CONTROLS:
                    for cards in ((first, second), (second, first)):
                        row = direct(game, cards)
                        assert row["status"] == "found" and row["result"] == result
                        assert row["cards"] == list(cards) and row["basis"] == "base_spell_cards"
                disputed = direct(game, ("Aello", "Enku"))
                assert disputed["status"] == "unverified" and disputed["result"] is None
                assert disputed["source_id"] == f"{game}-threshold"
                same = direct(game, ("Preta", "Preta"))
                assert same["status"] == "not_applicable" and same["result"] is None
                for item in snapshots[game]["rules"]["totems"]:
                    if item["ingredients"] is None:
                        # Only a verified no-item ordinary result with the
                        # matching Arcana permits this exact named generic Totem.
                        found = page(game, item["result"], 0, 1)
                        assert found["total"] > 0 and found["recipes"][0]["totem"] == item["item"]
                        example = found["recipes"][0]
                        ordinary = direct(game, example["cards"])
                        expected_arcana = entities[game][item["result"]]["arcana"]
                        assert ordinary["status"] == "found"
                        assert entities[game][ordinary["result"]]["arcana"] == expected_arcana
                        assert direct(game, example["cards"], item["item"]) == example
                        wrong = next((a, b) for a, b, result in CONTROLS
                                     if entities[game][result]["arcana"] != expected_arcana)
                        assert direct(game, wrong, item["item"])["status"] == "not_applicable"
                        assert direct(game, ("Preta", "Preta"), item["item"])["status"] == "not_applicable"
                        assert direct(game, ("Aello", "Enku"), item["item"])["status"] == "unverified"
                    else:
                        cards = item["ingredients"]
                        for order in (cards, list(reversed(cards))):
                            row = direct(game, order, item["item"])
                            assert row["status"] == "found" and row["result"] == item["result"]
                        wrong = "Preta" if "Preta" not in cards else "Hoodlum"
                        assert direct(game, (cards[0], wrong), item["item"])["status"] == "not_applicable"
                        assert page(game, item["result"])["total"] == 1
                assert page(game, "Narukami")["total"] == 0
                assert page(game, "Pyro Jack")["total"] == 600
                # Exercise the complete public reverse index, not an arbitrary
                # prefix. The HTTP handler independently replays every row.
                started = perf_counter()
                total_recipes = 0
                for target in entities[game]:
                    offset = 0
                    seen = set()
                    while True:
                        result = page(game, target, offset)
                        assert result["basis"] == "base_spell_cards" and result["offset"] == offset
                        for row in result["recipes"]:
                            assert row["status"] == "found" and row["result"] == target
                            key = (frozenset(row["cards"]), row["totem"])
                            assert key not in seen
                            seen.add(key)
                        if result["next_offset"] is None:
                            break
                        offset = result["next_offset"]
                    assert len(seen) == result["total"]
                    total_recipes += len(seen)
                assert total_recipes == 23317
                metrics[f"{game}_all_reverse_http_s"] = round(perf_counter() - started, 3)
                assert page(game, "Pyro Jack", 999)["recipes"] == []
                for body, detail in (
                    ({"cards": ["Jack Frost", "Preta"]}, "Unknown Spell Card in this edition."),
                    ({"cards": ["Preta", "Hoodlum"], "totem": "Book of the Fuuma"}, "Unknown Totem item in this edition."),
                ):
                    denied = client.post(f"/api/games/{game}/spell-fuse", json=body)
                    assert denied.status_code == 422 and denied.json()["detail"] == detail
                for path, body in (("fuse", {"ingredients": ["Jack Frost", "Pyro Jack"]}),
                                   ("recipes/preferred", {"target": "Jack Frost", "owned": [], "lineage": ["Jack Frost"]}),
                                   ("optimize", {"target": "Jack Frost", "owned": []}),
                                   ("optimize-build", {"target": "Jack Frost", "wanted": ["Bufu"], "owned": []})):
                    denied = client.post(f"/api/games/{game}/{path}", json=body)
                    assert denied.status_code == 422 and denied.json()["detail"] == catalog.SPELL_CARD_ONLY
                for path in ("recipes", "allowed-skills"):
                    denied = client.get(f"/api/games/{game}/{path}", params={"target": "Jack Frost"})
                    assert denied.status_code == 422 and denied.json()["detail"] == catalog.SPELL_CARD_ONLY
                denied = client.get(f"/api/games/{game}/summoning", params={"target": "Jack Frost"})
                assert denied.status_code == 422 and denied.json()["detail"] == catalog.SPELL_CARD_NOT_SUMMONING
                denied = client.post(f"/api/games/{game}/summoning-plan", json={"target":"Jack Frost","tarot_count":0,"free_count":0})
                assert denied.status_code == 422 and denied.json()["detail"] == catalog.SPELL_CARD_NOT_SUMMONING

            for game in PUBLISHED:
                detail = catalog.SUMMONING_NOT_SPELL_CARD if game in ("p2-is", "p2-ep") else catalog.FUSION_NOT_SPELL_CARD
                for path, params in (("spell-cards", {}), ("spell-recipes", {"target": "Jack Frost"})):
                    denied = client.get(f"/api/games/{game}/{path}", params=params)
                    assert denied.status_code == 422 and denied.json()["detail"] == detail
                denied = client.post(f"/api/games/{game}/spell-fuse", json={"cards":["Preta","Hoodlum"]})
                assert denied.status_code == 422 and denied.json()["detail"] == detail
            assert client.get("/api/games/p2-is/summoning", params={"target":"Jack Frost"}).json()["methods"][0]["count"] == 72

            identifiers = []
            for game in EDITIONS:
                preferences = {"game": game, "locale": "ja"} if game == EDITIONS[0] else {"game": game}
                response = client.patch("/api/me", headers=headers, json={"preferences": preferences})
                assert response.status_code == 200 and response.json()["preferences"]["locale"] == "ja"
                kinds = ("owned", "favorite", "pin", "goal") if game in (*P1, "p2-is", "p2-ep") else ("owned", "plan")
                for kind in kinds:
                    expected = {"game": game, "kind": kind, "entity": "Jack Frost", "title": "Shared title"}
                    if kind == "plan":
                        expected["payload"] = {"owned": ["Jack Frost"], "mode": "progression"}
                    created = client.post("/api/records", headers=headers, json=expected)
                    assert created.status_code == 201
                    identifiers.append(created.json()["id"])
                if game in P1:
                    for kind, payload in (("plan", {"owned": []}), ("build", {"skills": ["Bufu"]})):
                        denied = client.post("/api/records", headers=headers, json={
                            "game": game, "kind": kind, "entity": "Jack Frost", "title": "Unsupported", "payload": payload,
                        })
                        assert denied.status_code == 422 and denied.json()["detail"] == catalog.SPELL_CARD_ONLY
                    assert client.post("/api/records", headers=headers, json={"game":game,"kind":"owned","entity":"Jack Frost D"}).status_code == 422
            assert len(identifiers) == len(set(identifiers)) == 32
            records = client.get("/api/records", headers=headers).json()
            assert len(records) == 32
            with browser() as bob:
                bob_headers = register(bob, "bob")
                assert bob.patch("/api/me", headers=bob_headers, json={"preferences": {"game": "p1-psp", "locale": "ko"}}).status_code == 200
                assert bob.get("/api/records", headers=bob_headers).json() == []
                assert bob.patch("/api/me", headers=headers, json={"preferences": {"locale": "en"}}).status_code == 412
                for identifier in identifiers:
                    assert bob.delete("/api/records/" + identifier, headers=bob_headers).status_code == 404

            cli(monkeypatch)
            assert capsys.readouterr().out.strip() == "p5r snapshot imported."
            cli(monkeypatch, P1)
            assert capsys.readouterr().out.splitlines() == [f"{game} snapshot imported." for game in P1]
            with sessions.begin() as db:
                assert all(edition_rows(db, game) == before[game] for game in EDITIONS)
                original = {game: deepcopy(db.get(Rules, game).data) for game in P1}

            for game in P1:
                other = "p1-psp" if game == "p1-ps1" else "p1-ps1"
                for mutate in (
                    lambda data: data["metadata"]["platform_coverage"].update(platform="psp" if game == "p1-ps1" else "ps1"),
                    lambda data: data["card_fusion"].update(ordinary_threshold="strict"),
                    lambda data: data["card_fusion"].update(saturate=False),
                    lambda data: data["card_fusion"].update(generic_totems="unrestricted"),
                    lambda data: data["card_fusion"].update(source_id=f"{other}-chart"),
                    corrupt_chart,
                    lambda data: next(row for row in data["spell_cards"] if row["name"] == "Preta").update(level=4),
                    lambda data: next(row for row in data["totems"] if row["result"] == "Garuda").update(ingredients=["Preta", "Hoodlum"]),
                    lambda data: next(row for row in data["totems"] if row["result"] == "Garuda").update(item="Wrong Totem"),
                ):
                    with sessions.begin() as db:
                        invalid = deepcopy(original[game])
                        mutate(invalid)
                        db.get(Rules, game).data = invalid
                    catalog._published.cache_clear()
                    state = available(client)
                    assert not state[game] and all(state[other_game] for other_game in EDITIONS if other_game != game)
                    assert client.get(f"/api/games/{game}/catalog").status_code == 404
                    assert client.get(f"/api/games/{game}/spell-cards").status_code == 404
                    assert client.patch("/api/me", headers=headers, json={"preferences": {"game": game}}).status_code == 422
                    with sessions.begin() as db:
                        db.get(Rules, game).data = original[game]
                    catalog._published.cache_clear()
                    assert available(client)[game]
                with sessions.begin() as db:
                    db.get(Entity, {"version": game, "name": "Seimen Kongou"}).level = 6
                catalog._published.cache_clear()
                assert not available(client)[game]
                assert client.get(f"/api/games/{game}/catalog").status_code == 404
                assert client.patch("/api/me", headers=headers, json={"preferences": {"game": game}}).status_code == 422
                with sessions.begin() as db:
                    db.get(Entity, {"version": game, "name": "Seimen Kongou"}).level = 5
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

            # A deliberately foreign twelfth marker fails after eleven actual
            # source insert operations; the single CLI transaction rolls all back.
            variants = tmp_path / "rollback_snapshots"
            variants.mkdir()
            saved_notes = {}
            for game in EDITIONS[:-1]:
                data = json.loads((loader.DATA_DIR / f"{game}.json").read_text(encoding="utf-8"))
                source = data["sources"][0]
                saved_notes[game] = (source["id"], source["notes"])
                source["notes"] = "Temporary transaction rollback probe " + game
                (variants / f"{game}.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            (variants / "p1-psp.json").write_text(json.dumps({"edition": "p1-ps1"}), encoding="utf-8")
            monkeypatch.setattr(loader, "DATA_DIR", variants)
            inserts = []

            def observe_insert(_conn, _cursor, statement, _params, _context, _executemany):
                if statement.lstrip().upper().startswith("INSERT INTO SOURCES"):
                    inserts.append(True)

            event.listen(engine, "before_cursor_execute", observe_insert)
            try:
                with pytest.raises(ValueError, match="Expected p1-psp snapshot edition"):
                    cli(monkeypatch, EDITIONS)
            finally:
                event.remove(engine, "before_cursor_execute", observe_insert)
            assert len(inserts) >= 11 and "snapshot imported" not in capsys.readouterr().out
            with sessions.begin() as db:
                for game, (source_id, note) in saved_notes.items():
                    assert db.get(Source, (game, source_id)).notes == note
                assert all(edition_rows(db, game) == before[game] for game in EDITIONS)
            assert client.get("/api/records", headers=headers).json() == records
    finally:
        catalog._published.cache_clear()
        engine.dispose()
        print("P1 twelve-edition isolated production registry timings:", json.dumps(metrics, sort_keys=True))
