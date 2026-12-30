"""Progression API and mode persistence in isolated Royal and original P5 databases."""

import pytest
from app import catalog, security
from app.db import Base, get_db, make_engine
from app.fusion_vanilla import VanillaFusion
from app.main import app
from app.seed import seed
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

ORIGIN = "https://compendium.example"
OWNER = "X-Velvet-Expected-User"


@pytest.fixture(params=("p5r", "p5"))
def api_game(request, tmp_path, monkeypatch):
    game = request.param
    assert catalog.ENGINES["p5"] is VanillaFusion
    engine = make_engine(f"sqlite:///{(tmp_path / 'progression.db').as_posix()}")
    try:
        Base.metadata.create_all(engine)
        sessions = sessionmaker(bind=engine, expire_on_commit=False)
        with sessions.begin() as db:
            seed(db)
            if game == "p5":
                seed(db, edition="p5")

        def test_db():
            with sessions() as db:
                yield db

        monkeypatch.setitem(app.dependency_overrides, get_db, test_db)
        monkeypatch.setattr(security, "limiter", security.RateLimiter())
        monkeypatch.setattr(security, "COOKIE_SECURE", True)
        monkeypatch.setattr(security, "ALLOWED_ORIGINS", {ORIGIN})
        with TestClient(app, base_url=ORIGIN, headers={"X-Velvet": "1", "Origin": ORIGIN}) as client:
            yield client, game
    finally:
        catalog._published.cache_clear()
        engine.dispose()


def test_progression_and_classic_are_distinct_api_modes(api_game):
    client, game = api_game
    base = f"/api/games/{game}"
    response = client.get(base + "/catalog")
    assert response.status_code == 200
    levels = {entry["name"]: entry["level"] for entry in response.json()["entities"]}

    def optimize(target, owned=(), mode=None):
        body = {"target": target, "owned": list(owned)}
        if mode is not None:
            body["mode"] = mode
        return client.post(base + "/optimize", json=body)

    def plan(result):
        assert result.status_code == 200, result.text
        return result.json()

    def assert_progression(result, owned=()):
        value = plan(result)
        for step in value["steps"]:
            assert step["result"] not in owned
            for ingredient in step["ingredients"]:
                assert ingredient in owned or levels[ingredient] < levels[step["result"]]
        return value

    # Legacy clients get the same complete, unrestricted game behavior.
    default = plan(optimize("Bicorn"))
    assert default == plan(optimize("Bicorn", mode="classic"))
    assert set(default["missing"]) == {"Ippon-Datara", "Crystal Skull"}
    assert default["operations"] == 1
    assert levels["Ippon-Datara"] > levels["Bicorn"]
    assert levels["Crystal Skull"] > levels["Bicorn"]

    safe = assert_progression(optimize("Bicorn", mode="progression"))
    assert set(safe["missing"]) == {"Jack-o'-Lantern", "Mandrake"}
    assert safe["operations"] == 1
    assert safe["steps"][0]["result"] == "Bicorn"

    # Existing high-ranked ingredients may be supplied directly, not re-fused.
    owned = ["Ippon-Datara", "Crystal Skull"]
    both_owned = assert_progression(optimize("Bicorn", owned, "progression"), owned)
    assert both_owned["missing"] == [] and both_owned["operations"] == 1
    assert set(both_owned["steps"][0]["ingredients"]) == set(owned)

    equal_level = plan(optimize("Hua Po", mode="classic"))
    assert "Berith" in equal_level["missing"]
    assert levels["Hua Po"] == levels["Berith"]
    assert_progression(optimize("Hua Po", mode="progression"))

    assert optimize("Arsène", mode="classic").status_code == 200
    no_route = optimize("Arsène", mode="progression")
    assert no_route.status_code == 422
    assert no_route.json() == {"detail": "No lower-level fusion route is available."}
    assert plan(optimize("Arsène", ["Arsène"], "progression")) == {
        "missing": [], "operations": 0, "steps": [],
    }

    for mode in ("legacy", "unknown", True, None, ["progression"]):
        invalid = client.post(base + "/optimize", json={
            "target": "Bicorn", "owned": [], "mode": mode,
        })
        assert invalid.status_code == 422

    # All valid direct/reverse recipes remain available in the catalog.
    direct = client.post(base + "/fuse", json={"ingredients": owned})
    assert direct.status_code == 200 and direct.json()["result"] == "Bicorn"
    reverse = client.get(base + "/recipes", params={"target": "Bicorn"})
    assert reverse.status_code == 200
    assert any(set(recipe["ingredients"]) == set(owned) for recipe in reverse.json())

    if game == "p5r":
        # The actual reported unsafe manual recipe is valid game mechanics,
        # but unowned Ardha (84) cannot be an input in a progression route to Alilat (81).
        high = ["Ariadne Picaro", "Ardha"]
        assert levels["Ardha"] == 84 and levels["Alilat"] == 81
        direct = client.post(base + "/fuse", json={"ingredients": high})
        assert direct.status_code == 200 and direct.json()["result"] == "Alilat"
        reverse = client.get(base + "/recipes", params={"target": "Alilat"})
        assert any(set(recipe["ingredients"]) == set(high) for recipe in reverse.json())
        assert_progression(optimize("Alilat", mode="progression"))
        supplied = assert_progression(optimize("Alilat", high, "progression"), high)
        assert supplied["missing"] == [] and supplied["operations"] == 1
        assert set(supplied["steps"][0]["ingredients"]) == set(high)


def test_plan_mode_persistence_and_legacy_payloads(api_game):
    client, game = api_game
    account = {"email": "alice@example.com", "password": "test-password-123"}
    result = client.post("/api/auth/register", json={**account, "display_name": "Alice"})
    assert result.status_code == 201
    headers = {OWNER: result.json()["id"]}
    record = {"game": game, "kind": "plan", "entity": "Alice"}
    stored = {}

    for title, payload in (
        ("Legacy", {"owned": ["Arsène"]}),
        ("Progression", {"owned": ["Arsène"], "mode": "progression"}),
        ("Classic", {"owned": ["Arsène"], "mode": "classic"}),
    ):
        result = client.post("/api/records", headers=headers, json={
            **record, "title": title, "payload": payload,
        })
        assert result.status_code == 201, result.text
        assert result.json()["payload"] == payload
        stored[title] = result.json()

    path = "/api/records/" + stored["Progression"]["id"]
    result = client.patch(path, headers=headers, json={"pinned": True})
    assert result.status_code == 200 and result.json()["payload"]["mode"] == "progression"
    result = client.patch(path, headers=headers, json={
        "payload": {"owned": ["Alice"], "mode": "classic"},
    })
    assert result.status_code == 200
    stored["Progression"] = result.json()
    assert stored["Progression"]["payload"] == {"owned": ["Alice"], "mode": "classic"}

    for payload in (
        {"mode": "classic"},
        {"owned": ["Arsène"], "mode": "legacy"},
        {"owned": ["Arsène"], "mode": True},
        {"owned": ["Arsène"], "mode": None},
        {"owned": ["Arsène"], "mode": ["classic"]},
        {"owned": ["Arsène"], "skills": []},
        {"owned": ["Arsène"], "unknown": "classic"},
        {"owned": ["Arsène", "Arsène"], "mode": "progression"},
        {"owned": ["not a Persona"], "mode": "progression"},
    ):
        rejected = client.post("/api/records", headers=headers, json={
            **record, "title": "Rejected", "payload": payload,
        })
        assert rejected.status_code == 422
        assert client.patch(path, headers=headers, json={"payload": payload}).status_code == 422

    allowed = client.get(f"/api/games/{game}/allowed-skills", params={"target": "Alice"})
    assert allowed.status_code == 200 and allowed.json()
    for kind, payload in (
        ("build", {"skills": [allowed.json()[0]], "mode": "classic"}),
        ("owned", {"mode": "classic"}),
        ("favorite", {"owned": [], "mode": "progression"}),
    ):
        rejected = client.post("/api/records", headers=headers, json={
            **record, "kind": kind, "payload": payload,
        })
        assert rejected.status_code == 422

    # Explicit modes survive sign-out and another sign-in. Existing clients
    # retain exactly their old payload shape, without a synthesized mode.
    assert client.post("/api/auth/logout", headers=headers).status_code == 204
    result = client.post("/api/auth/login", json=account)
    assert result.status_code == 200
    headers = {OWNER: result.json()["id"]}
    result = client.get("/api/records", headers=headers)
    assert result.status_code == 200
    assert {entry["title"]: entry for entry in result.json()} == stored
