"""Skill route API, actual migrated five editions, independently replayed certificates."""
import json
from copy import deepcopy
from pathlib import Path
from time import perf_counter

import pytest
from alembic import command
from alembic.config import Config
from app import build_routes, catalog, db as database_module, security
from app.db import get_db, make_engine
from app.fusion_build import plan_build
from app.main import app
from app.seed import seed
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

ORIGIN = "https://compendium.example"
OWNER = "X-Velvet-Expected-User"
BACKEND = Path(__file__).resolve().parents[1]
EDITION_IDS = ("p5r", "p5", "p3r", "p4g", "p4")
REFERENCE = json.loads((BACKEND / "data" / "skill_inheritance_reference.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def database(tmp_path_factory):
    path = tmp_path_factory.mktemp("skill_route") / "five.db"
    engine = make_engine(f"sqlite:///{path.as_posix()}")
    catalog._published.cache_clear()
    try:
        with pytest.MonkeyPatch.context() as monkeypatch:
            monkeypatch.setattr(database_module, "engine", engine)
            command.upgrade(Config(str(BACKEND / "alembic.ini")), "head")
            sessions = sessionmaker(bind=engine, expire_on_commit=False)
            with sessions.begin() as db:
                for game in EDITION_IDS:
                    seed(db, edition=game)

            def test_db():
                with sessions() as db:
                    yield db

            monkeypatch.setitem(app.dependency_overrides, get_db, test_db)
            monkeypatch.setattr(security, "limiter", security.RateLimiter())
            monkeypatch.setattr(security, "COOKIE_SECURE", True)
            monkeypatch.setattr(security, "ALLOWED_ORIGINS", {ORIGIN})
            yield engine
    finally:
        catalog._published.cache_clear()
        engine.dispose()


def browser():
    return TestClient(app, base_url=ORIGIN, headers={"X-Velvet": "1", "Origin": ORIGIN})


def route(client, game, target, wanted, *, owned=(), mode="progression"):
    response = client.post(f"/api/games/{game}/optimize-build", json={
        "target": target, "wanted": list(wanted), "owned": list(owned), "mode": mode,
    })
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    result = response.json()
    assert result["wanted"] == list(wanted) and result["target"] == target and result["mode"] == mode
    assert result["scope"] == "ordinary_native_donor" and result["basis"] == "base_recipes_actual_levels"
    assert result["selection"] == ("randomized_eligibility" if game == "p4" else "manual_eligibility")
    assert set(result["assumptions"]) >= {"species_marks_only", "native_training", "known_retained_skills_only"}
    assert "level_variants_not_enumerated" in result["limitations"]
    urls = {row["url"] for row in REFERENCE["editions"][game]["sources"]}
    assert result["sources"] and all(row["url"] in urls and row["label"] for row in result["sources"])
    return result


def independently_replay(client, game, result, owned=()):
    """Another implementation of the certificate proof, using direct HTTP fusion."""
    assert result["status"] == "found" and result["reason"] is None
    assert result["achieved"] == result["wanted"] and result["unmet"] == []
    catalog_payload = client.get(f"/api/games/{game}/catalog").json()
    entities = {row["name"]: row for row in catalog_payload["entities"]}
    skill_rows = {row["name"]: row for row in catalog_payload["skills"]}
    nodes, consumed, missing = {}, set(), []
    operations = 0
    for node in result["nodes"]:
        identifier = node["id"]
        assert identifier == len(nodes) + 1 and identifier not in nodes
        row = entities[node["persona"]]
        assert row["level"] <= node["level"] <= 99
        held = set(node["skills"])
        initial = {s for s, lv in row["skills"].items() if lv <= row["level"]}
        assert set(node["initial_skills"]) == initial and len(held) == len(node["skills"]) <= 8
        native = {item["skill"] for item in node["native"]}
        assert native == held & row["skills"].keys()
        for learned in node["native"]:
            assert learned["learned_at"] == row["skills"][learned["skill"]] <= node["level"]

        if node["origin"] != "fusion":
            assert not node["ingredients"] and not node["transfers"] and node["recipe"] is None
            assert node["capacity"] == 0 and node["capacity_evidence"] is None
            assert held == native
            if node["origin"] == "owned":
                assert node["persona"] in owned
            else:
                assert not row["special"] and node["persona"] not in owned
                missing.append(node["persona"])
        else:
            operations += 1
            children = [nodes[i] for i in node["ingredients"]]
            assert not set(node["ingredients"]) & consumed
            consumed.update(node["ingredients"])
            ingredients = [child["persona"] for child in children]
            assert ingredients == node["recipe"]["ingredients"]
            body = {"ingredients": ingredients}
            if game in {"p5", "p5r"} and node["recipe"]["kind"] == "treasure":
                ordinary = [child for child in children if not entities[child["persona"]]["treasure"]]
                assert len(ordinary) == 1
                body["level"] = ordinary[0]["level"]
            elif game in {"p4", "p4g"} and node["recipe"]["kind"] == "normal" and len(children) == 3:
                body["current_levels"] = [child["level"] for child in children]
            replay = client.post(f"/api/games/{game}/fuse", json=body)
            assert replay.status_code == 200 and replay.json() == node["recipe"]
            if result["mode"] == "progression":
                assert all(child["origin"] == "owned" or entities[child["persona"]]["level"] < row["level"]
                           for child in children)
            allowed = set(client.get(f"/api/games/{game}/allowed-skills", params={"target": node["persona"]}).json())
            occupied = sum(len(child["skills"]) for child in children)
            union = {skill for child in children for skill in child["skills"]}
            eligible = union & allowed - row["skills"].keys()
            proof = node["capacity_evidence"]
            assert proof["input_occupied_count"] == occupied and proof["result_innate_count"] == len(initial)
            counted = occupied if game in {"p5r", "p5"} else len(eligible)
            assert proof["counted_skills"] == counted
            assert proof["basis"] == ("occupied_known" if game in {"p5", "p5r"} else "distinct_eligible_known")
            assert proof["conservative"] == (game in {"p3r", "p4g", "p4"})
            thresholds = REFERENCE["editions"][game]["thresholds"]
            capacity = max(cap for count, cap in thresholds if count <= counted)
            capacity = min(capacity, len(eligible), 8 - len(initial))
            assert node["capacity"] == capacity
            inherited = {item["skill"] for item in node["transfers"]}
            assert len(inherited) == len(node["transfers"]) <= capacity
            assert len(initial | inherited) <= 8 and held <= native | inherited
            for transfer in node["transfers"]:
                assert transfer["from_id"] in node["ingredients"]
                skill = transfer["skill"]
                assert skill in nodes[transfer["from_id"]]["skills"] and skill in eligible
                assert skill_rows[skill]["transferable"] and not skill_rows[skill]["unique"]
        nodes[identifier] = node
    final = result["final_id"]
    assert final == len(nodes) and result["target"] == nodes[final]["persona"]
    assert set(result["wanted"]) <= set(nodes[final]["skills"])
    assert consumed == set(nodes) - {final}
    assert operations == result["operations"] and missing == result["missing"]
    return nodes[final]


def test_five_actual_depth_two_routes(database):
    fixtures = (
        ("p5r", "Incubus", "Eiha"),
        ("p5", "Kelpie", "Agi"),
        ("p3r", "Silky", "Rakunda"),
        ("p4g", "Sandman", "Rakukaja"),
        ("p4", "Sandman", "Rakukaja"),
    )
    timings = {}
    with browser() as client:
        for game, target, skill in fixtures:
            started = perf_counter()
            result = route(client, game, target, [skill])
            timings[game] = round(perf_counter() - started, 3)
            assert result["operations"] >= 2, result
            independently_replay(client, game, result)
    print("Five-edition skill route timings:", json.dumps(timings, sort_keys=True))


def test_native_training_owned_and_model_capacity(database):
    with browser() as client:
        for game, target, skill, level in (
            ("p5r", "Alice", "Die For Me!", 85),
            ("p5", "Alice", "Die For Me!", 81),
            ("p3r", "Satan", "Black Viper", 89),
            ("p4g", "Izanagi-no-Okami", "Fire Amp", 96),
            ("p4", "Izanagi-no-Okami", "Fire Amp", 96),
        ):
            result = route(client, game, target, [skill], owned=[target])
            final = independently_replay(client, game, result, owned=[target])
            assert final["origin"] == "owned" and final["level"] == level
            assert result["operations"] == 0 and result["missing"] == []

        # Species ownership cannot invent an inherited skill on that target.
        result = route(client, "p5r", "Incubus", ["Eiha"], owned=["Incubus"])
        final = independently_replay(client, "p5r", result, owned=["Incubus"])
        assert final["origin"] == "fusion" and result["operations"] > 0

        # No proven ordinary dyad can transfer more than four non-native skills.
        game, target = "p5r", "Arsène"
        data = client.get(f"/api/games/{game}/catalog").json()
        native = next(row["skills"] for row in data["entities"] if row["name"] == target)
        natural = {skill for row in data["entities"] for skill in row["skills"]}
        allowed = set(client.get(f"/api/games/{game}/allowed-skills", params={"target": target}).json())
        wanted = sorted((allowed & natural) - native.keys())[:5]
        assert len(wanted) == 5
        blocked = route(client, game, target, wanted)
        assert blocked["status"] == "not_found" and blocked["reason"] == "native_capacity"
        assert not blocked["nodes"] and blocked["final_id"] is None and not blocked["achieved"]

        # Golden's conservative five-transfer search cap is NOT a global game impossibility.
        game, target = "p4g", "Slime"
        data = client.get(f"/api/games/{game}/catalog").json()
        native = next(row["skills"] for row in data["entities"] if row["name"] == target)
        allowed = set(client.get(f"/api/games/{game}/allowed-skills", params={"target": target}).json())
        wanted = sorted(allowed - native.keys())[:6]
        assert len(wanted) == 6 and len([n for n in native.values() if n == 0]) == 2
        limited = route(client, game, target, wanted)
        assert limited["status"] == "incomplete" and limited["reason"] in {"search_limit", "scope_limited", "native_capacity"}


def test_unknown_and_source_only_skills_and_origin_guard(database):
    with browser() as client:
        endpoint = "/api/games/p5r/optimize-build"
        good = {"target": "Incubus", "wanted": ["Eiha"], "owned": []}
        for payload in (
            {**good, "wanted": []}, {**good, "wanted": ["Eiha"] * 9},
            {**good, "wanted": ["Eiha", "Eiha"]}, {**good, "owned": ["Pixie", "Pixie"]},
            {**good, "owned_skills": {"Incubus": ["Eiha"]}}, {**good, "mode": "bad"},
        ):
            response = client.post(endpoint, json=payload)
            assert response.status_code == 422 and response.json() == {"detail": "Invalid request data."}
            assert response.headers["cache-control"] == "no-store"
        for payload, detail in (
            ({**good, "target": "not-a-persona"}, "Unknown Persona in this edition."),
            ({**good, "owned": ["not-a-persona"]}, "Unknown Persona in this edition."),
            ({**good, "wanted": ["not-a-skill"]}, "Unknown skill in this edition."),
        ):
            response = client.post(endpoint, json=payload)
            assert response.status_code == 422 and response.json() == {"detail": detail}
        assert client.post("/api/games/p4/optimize-build", json={"target": "Gurr", "wanted": ["Agi"]}).status_code == 422

        for game, target, wanted, reason in (
            ("p5r", "Arsène", ["Ailment Hunter"], "no_native_donor"),
            ("p5", "Arsène", ["Almighty Amp"], "no_native_donor"),
            ("p5r", "Arsène", ["Die For Me!"], "skill_unavailable"),
            ("p4", "Izanagi-no-Okami", ["Salvation"], "skill_unavailable"),
        ):
            blocked = route(client, game, target, wanted, owned=[target])
            assert blocked["status"] == "unsupported" and blocked["reason"] == reason
            assert blocked["unmet"] == [{"skill": wanted[0], "reason": reason}]
            assert blocked["nodes"] == [] and blocked["final_id"] is None and blocked["operations"] == 0
        mixed = route(client, "p5r", "Arsène", ["Eiha", "Ailment Hunter"])
        assert mixed["unmet"] == [
            {"skill": "Eiha", "reason": "not_searched"}, {"skill": "Ailment Hunter", "reason": "no_native_donor"},
        ]

    with TestClient(app, base_url=ORIGIN) as outsider:
        denied = outsider.post(endpoint, json=good)
        assert denied.status_code == 403 and denied.json() == {"detail": "Request origin rejected."}
        assert denied.headers["cache-control"] == "no-store"


def test_busy_and_tampered_certificate_never_claim_success(database, monkeypatch):
    with browser() as client:
        endpoint = "/api/games/p5r/optimize-build"
        payload = {"target": "Incubus", "wanted": ["Eiha"], "owned": []}
        assert build_routes._slots.acquire(blocking=False)
        try:
            busy = client.post(endpoint, json=payload)
            assert busy.status_code == 503 and busy.json() == {"detail": "Build planner is busy. Try again shortly."}
            assert busy.headers["retry-after"] == "2" and busy.headers["cache-control"] == "no-store"
        finally:
            build_routes._slots.release()

        data = catalog._published(database, "p5r")
        valid = plan_build(data.fusion, "p5r", payload["target"], payload["wanted"], set(), mode="progression")
        assert valid.status == "found" and valid.nodes[-1].transfers

        def bad_donor(plan):
            # Replace frozen transfer record with a forward/self occurrence.
            item = plan.nodes[-1].transfers[0]
            plan.nodes[-1].transfers[0] = type(item)(item.skill, plan.final_id)

        def bad_capacity(plan):
            plan.nodes[-1].capacity += 1

        def bad_training(plan):
            plan.nodes[0].level = 99

        def bad_reuse(plan):
            plan.nodes[-1].ingredients[1] = plan.nodes[-1].ingredients[0]

        def bad_final(plan):
            plan.nodes[-1].skills = [skill for skill in plan.nodes[-1].skills if skill != "Eiha"]

        for mutate in (bad_donor, bad_capacity, bad_training, bad_reuse, bad_final):
            broken = deepcopy(valid)
            mutate(broken)
            monkeypatch.setattr(build_routes, "plan_build", lambda *_args, **_kw: broken)
            rejected = client.post(endpoint, json=payload)
            assert rejected.status_code == 500 and rejected.json() == {"detail": "Build route could not be verified."}
            assert rejected.headers["cache-control"] == "no-store"

        def raise_internal(*_args, **_kwargs):
            raise ValueError("private internal diagnostic must not leak")

        monkeypatch.setattr(build_routes, "plan_build", raise_internal)
        rejected = client.post(endpoint, json=payload)
        assert rejected.status_code == 500 and rejected.json() == {"detail": "Build route could not be verified."}
        assert "private internal" not in rejected.text


def test_existing_saved_build_and_persona_only_optimizer(database):
    with browser() as alice:
        registration = alice.post("/api/auth/register", json={
            "email": "skill-route-alice@example.com", "password": "test-password-123", "display_name": "Alice",
        })
        assert registration.status_code == 201
        headers = {OWNER: registration.json()["id"]}
        old_goal = {"target": "Incubus", "owned": [], "mode": "progression"}
        old_plan = alice.post("/api/games/p5r/optimize", json=old_goal)
        assert old_plan.status_code == 200 and set(old_plan.json()) == {"missing", "operations", "steps"}
        proposed = route(alice, "p5r", "Incubus", ["Eiha"])
        assert proposed["status"] == "found"
        assert alice.post("/api/games/p5r/optimize", json=old_goal).json() == old_plan.json()
        build = {"game": "p5r", "kind": "build", "entity": "Incubus", "title": "Skill route", "payload": {"skills": ["Eiha"]}}
        created = alice.post("/api/records", headers=headers, json=build)
        assert created.status_code == 201 and created.json()["payload"] == {"skills": ["Eiha"]}
        assert alice.post("/api/records", headers=headers, json={**build, "title": "Bad", "payload": {"skills": ["Eiha"], "route": proposed}}).status_code == 422
        record_id = created.json()["id"]
        with browser() as bob:
            registration = bob.post("/api/auth/register", json={
                "email": "skill-route-bob@example.com", "password": "test-password-123", "display_name": "Bob",
            })
            assert registration.status_code == 201
            bob_headers = {OWNER: registration.json()["id"]}
            assert bob.get("/api/records", headers=bob_headers).json() == []
            assert bob.patch(f"/api/records/{record_id}", headers=bob_headers, json={"pinned": True}).status_code == 404
            assert bob.patch(f"/api/records/{record_id}", headers=headers, json={"pinned": True}).status_code == 412
