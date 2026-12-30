"""P4 Golden profile/API boundaries; synthetic adapter only, never production data."""

import json
from copy import deepcopy
from itertools import combinations, islice
from pathlib import Path
from unittest.mock import Mock

import pytest
from alembic import command
from alembic.config import Config
from app import catalog, db as database_module, security
from app.catalog_models import Edition, Entity, Rules, Source
from app.db import get_db, make_engine
from app.edition_metadata import (
    GOLDEN_AFFINITY_CODES, GOLDEN_AFFINITY_ELEMENTS, GOLDEN_ARCANA, GOLDEN_ARCANA_ORDER,
    GOLDEN_FEATURES, GOLDEN_INHERITANCE_IDS, GOLDEN_INHERITANCE_SCOPE, GOLDEN_MAX_INGREDIENTS,
    GOLDEN_SKILL_ELEMENTS, GOLDEN_SOURCE_ONLY,
)
from app.fusion import Recipe
from app.fusion_golden import GoldenFusion
from app.main import app
from app.seed import seed
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

ORIGIN = "https://compendium.example"
OWNER = "X-Velvet-Expected-User"
SOURCE = "synthetic-golden-fixture"
TARGET = "Fixture Persona 22"
WORLD = "Izanagi-no-Okami"
BACKEND = Path(__file__).resolve().parents[1]
NAMES = ["Izanagi", *(f"Fixture Persona {index:02}" for index in range(1, 23)), WORLD]
WORLD_INGREDIENTS = tuple(NAMES[:12])
FIXED_TRIPLE = tuple(NAMES[4:7])


class FixtureGoldenAdapter:
    """API test double, not a Persona 4 Golden mechanics implementation."""

    def __init__(self, entities, skills, specials, rules):
        self.by_name = {row["name"]: row for row in entities}
        self.allowed = {row["name"]: list(row["skills"]) for row in entities}
        self.specials = {frozenset(row["ingredients"]): row["result"] for row in specials}
        self.recipes = {row["name"]: [] for row in entities}
        self.recipes[TARGET] = [
            Recipe(TARGET, items, "normal", "")
            for items in islice(combinations(NAMES[:22], 3), 250)
        ]
        for row in specials:
            self.recipes[row["result"]].append(
                Recipe(row["result"], tuple(row["ingredients"]), "special", ""),
            )

    def fuse(self, ingredients, level=None, *, current_levels=None):
        target = self.specials.get(frozenset(ingredients))
        if target:
            if current_levels is not None:
                raise ValueError("Current levels apply only to ordinary three-Persona fusion.")
            return Recipe(target, ingredients, "special", "")
        if len(ingredients) != 3 or not set(ingredients) <= self.by_name.keys():
            return None
        if current_levels is not None and any(
            level < self.by_name[name]["level"] for name, level in zip(ingredients, current_levels, strict=True)
        ):
            raise ValueError("Current levels cannot be lower than base levels.")
        condition = "fixture levels:" + ",".join(map(str, current_levels or ()))
        return Recipe(TARGET, ingredients, "normal", condition)

    def recipe_page(self, target, offset, limit):
        rows = self.recipes[target]
        return rows[offset:offset + limit], len(rows)

    def preferred_recipe(self, target, owned, lineage, mode):
        if len(lineage) > 1 and target in owned:
            return None, 0
        eligible = [
            recipe for recipe in self.recipes[target]
            if all(name in owned or name not in lineage and (
                mode == "classic" or self.by_name[name]["level"] < self.by_name[target]["level"]
            ) for name in recipe.ingredients)
        ]
        if not eligible:
            return None, 0
        if mode == "classic":
            return eligible[0], len(eligible)

        def score(recipe):
            missing = [self.by_name[name] for name in recipe.ingredients if name not in owned]
            return (max((row["level"] for row in missing), default=0),
                    sum(row["level"] for row in missing),
                    sum(sum(row["stats"]) for row in missing), len(missing))

        return min(eligible, key=score), len(eligible)


def fixture_snapshot():
    prohibited = {frozenset(pair) for pair in islice(combinations(GOLDEN_ARCANA_ORDER, 2), 9)}

    def chart(restricted):
        return {
            a: {b: a if a == b else "Fool" for b in GOLDEN_ARCANA_ORDER
                if not restricted or frozenset((a, b)) not in prohibited}
            for a in GOLDEN_ARCANA_ORDER
        }

    return {
        "edition": "p4g",
        "entities": [
            {
                "name": name, "name_ja": name, "name_ja_source_id": SOURCE,
                "arcana": GOLDEN_ARCANA[index], "level": (91 if name == WORLD else index + 1),
                "stats": [2] * 5, "elems": ["-", "-", "-", "-", "-", "s50", "-", "-"],
                "skills": {"Fixture Skill": 0}, "trait": "", "bonus_traits": [],
                "inherits": GOLDEN_INHERITANCE_IDS[index % len(GOLDEN_INHERITANCE_IDS)],
                "area": "", "floor": "", "dlc": False, "special": name in {WORLD, NAMES[2]},
                "treasure": False, "condition": "", "condition_source_ids": [], "source_id": SOURCE,
            }
            for index, name in enumerate(NAMES)
        ],
        "skills": [{
            "name": "Fixture Skill", "element": "phys", "effect": "", "cost": "",
            "unique": "", "source_id": SOURCE, "transferable": True,
        }],
        "specials": [
            {"result": WORLD, "ingredients": list(WORLD_INGREDIENTS), "source_id": SOURCE},
            {"result": NAMES[2], "ingredients": list(FIXED_TRIPLE), "source_id": SOURCE},
        ],
        "sources": [{
            "id": SOURCE, "url": "https://example.invalid", "imported": "2000-01-01",
            "status": "Unverified", "notes": "Synthetic API test data, not game evidence", "conflicts": "",
        }],
        "rules": {
            "source_id": SOURCE, "arcana": chart(True), "triangle": chart(False),
            "arcana_order": list(GOLDEN_ARCANA_ORDER), "treasure": {},
            "inheritance": {profile: ["phys", "passive"] for profile in GOLDEN_INHERITANCE_IDS},
            "metadata": {
                "default_persona": "Izanagi", "affinity_elements": list(GOLDEN_AFFINITY_ELEMENTS),
                "affinity_codes": dict(GOLDEN_AFFINITY_CODES), "skill_elements": list(GOLDEN_SKILL_ELEMENTS),
                "features": dict(GOLDEN_FEATURES), "source_only": list(GOLDEN_SOURCE_ONLY),
                "inheritance_scope": GOLDEN_INHERITANCE_SCOPE, "source_id": SOURCE,
                "max_ingredients": GOLDEN_MAX_INGREDIENTS,
            },
        },
    }


def write_snapshot(path, snapshot):
    path.write_text(json.dumps(snapshot, ensure_ascii=False), encoding="utf-8")
    return path


def test_golden_gate_and_exact_validation_before_sql(tmp_path, monkeypatch):
    assert catalog.ENGINES["p4g"] is GoldenFusion
    monkeypatch.delitem(catalog.ENGINES, "p4g")
    db = Mock(spec=Session)
    path = tmp_path / "golden_fixture.json"
    initial = fixture_snapshot()
    with pytest.raises(ValueError, match="No registered adapter for edition p4g"):
        seed(db, write_snapshot(path, initial), edition="p4g")
    assert db.mock_calls == []

    # Even a registered adapter cannot use the legacy positional schema if no
    # exact metadata/content profile is configured for its own edition.
    # All 18 registry profiles now have real metadata. Simulate an absent
    # exact profile instead of relying on an edition remaining unimplemented.
    from app import edition_metadata
    with monkeypatch.context() as no_profile:
        no_profile.setitem(catalog.ENGINES, "smt5", FixtureGoldenAdapter)
        no_profile.delitem(edition_metadata._METADATA_VALIDATORS, "smt5")
        no_profile.delitem(edition_metadata._CONTENT_VALIDATORS, "smt5")
        with pytest.raises(ValueError, match="No metadata profile for edition smt5"):
            seed(db, path, edition="smt5")
    assert db.mock_calls == []

    monkeypatch.setitem(catalog.ENGINES, "p4g", FixtureGoldenAdapter)
    variants = [
        (lambda x: x.update(edition="p3r"), "Expected p4g snapshot edition"),
        (lambda x: x["rules"].pop("metadata"), "Invalid P4 Golden metadata fields"),
        (lambda x: x["rules"]["metadata"].update(affinity_elements=list(reversed(GOLDEN_AFFINITY_ELEMENTS))),
         "Invalid P4 Golden affinity order"),
        (lambda x: x["rules"]["metadata"]["affinity_codes"].update(s50="resist"), "Invalid P4 Golden affinity codes"),
        (lambda x: x["rules"]["metadata"].update(default_persona="Arsène"), "Invalid P4 Golden default Persona"),
        (lambda x: x["rules"]["metadata"].update(max_ingredients=6), "Invalid P4 Golden ingredient capacity"),
        (lambda x: x["rules"]["metadata"]["features"].update(skill_cards=True), "Invalid P4 Golden modeled features"),
        (lambda x: x["rules"]["metadata"].update(source_only=[]), "Invalid P4 Golden source-only scope"),
        (lambda x: x["rules"]["metadata"].update(source_id="foreign"), "Missing P4 Golden metadata source"),
        (lambda x: x["entities"][0]["elems"].__setitem__(0, "s50"), "Invalid P4 Golden neutral coefficient position"),
        (lambda x: x["entities"][0].update(dlc=True), "Unsupported P4 Golden Persona feature"),
        (lambda x: x["entities"][0].update(inherits="fireA"), "Invalid P4 Golden Persona profile"),
        (lambda x: x["skills"][0].update(element="gun"), "Invalid P4 Golden ordinary skill"),
        (lambda x: x["skills"][0].update(rank=1), "Unexpected P4 Golden skills fields"),
        (lambda x: x["rules"]["inheritance"].update(phys=["nuclear"]), "Invalid P4 Golden inheritance mask"),
        (lambda x: x["rules"]["arcana_order"].reverse(), "Invalid P4 Golden arcana priority"),
        (lambda x: x["rules"]["arcana"]["Fool"].pop("Fool"), "Invalid P4 Golden fusion chart"),
        (lambda x: x["rules"]["triangle"]["Moon"].pop("Sun"), "Invalid P4 Golden fusion chart"),
        (lambda x: x["specials"][0].update(ingredients=list(WORLD_INGREDIENTS[:-1])),
         "Invalid P4 Golden World special ingredient count"),
        (lambda x: x["entities"][-1].update(special=False), "Invalid P4 Golden World Persona"),
    ]
    for mutate, message in variants:
        data = deepcopy(initial)
        mutate(data)
        with pytest.raises(ValueError, match=message):
            seed(db, write_snapshot(path, data), edition="p4g")
        assert db.mock_calls == []


@pytest.fixture
def database(tmp_path, monkeypatch):
    engine = make_engine(f"sqlite:///{(tmp_path / 'golden_api.db').as_posix()}")
    try:
        monkeypatch.setattr(database_module, "engine", engine)
        command.upgrade(Config(str(BACKEND / "alembic.ini")), "head")
        sessions = sessionmaker(bind=engine, expire_on_commit=False)
        monkeypatch.setitem(catalog.ENGINES, "p4g", FixtureGoldenAdapter)
        monkeypatch.setitem(catalog.ENGINES, "smt5", FixtureGoldenAdapter)
        with sessions.begin() as db:
            seed(db)
            seed(db, edition="p5")
            seed(db, edition="p3r")
            assert db.get(Edition, "p4g").engine is None
            before = {game: catalog.read_snapshot(db, game).public for game in ("p5r", "p5", "p3r")}
            seed(db, write_snapshot(tmp_path / "p4g_fixture.json", fixture_snapshot()), edition="p4g")
            # A deliberately malformed nonlegacy registry row must remain
            # unavailable even when its engine key and Rules row both exist.
            db.add(Source(version="smt5", id="fixture", url="https://example.invalid", imported="2000-01-01",
                          status="Unverified", notes="", conflicts=""))
            db.flush()
            db.add(Rules(version="smt5", source_id="fixture", data={}))
            db.get(Edition, "smt5").engine = "smt5"

        def test_db():
            with sessions() as db:
                yield db

        monkeypatch.setitem(app.dependency_overrides, get_db, test_db)
        monkeypatch.setattr(security, "limiter", security.RateLimiter())
        monkeypatch.setattr(security, "COOKIE_SECURE", True)
        monkeypatch.setattr(security, "ALLOWED_ORIGINS", {ORIGIN})
        yield sessions, before
    finally:
        catalog._published.cache_clear()
        engine.dispose()


def test_golden_api_profile_and_global_preferred(database):
    sessions, before = database
    with TestClient(app, base_url=ORIGIN, headers={"X-Velvet": "1", "Origin": ORIGIN}) as client:
        def available():
            response = client.get("/api/games")
            return {edition["id"]: edition["available"] for edition in response.json()}

        enabled = available()
        assert all(enabled[game] for game in ("p5r", "p5", "p3r", "p4g"))
        assert enabled["smt5"] is False
        assert client.get("/api/games/smt5/catalog").status_code == 404
        for game, legacy in before.items():
            assert client.get(f"/api/games/{game}/catalog").json() == legacy
            assert isinstance(client.get(f"/api/games/{game}/recipes", params={"target": "Jack Frost"}).json(), list)

        golden = client.get("/api/games/p4g/catalog").json()
        assert golden["metadata"] == fixture_snapshot()["rules"]["metadata"]
        assert golden["entities"][0]["name"] == "Izanagi"

        def page(offset=0, limit=100):
            response = client.get("/api/games/p4g/recipes", params={"target": TARGET, "offset": offset, "limit": limit})
            assert response.status_code == 200
            return response.json()

        first, second, third = page(), page(100), page(200)
        assert [len(p["recipes"]) for p in (first, second, third)] == [100, 100, 50]
        for offset, result in zip((0, 100, 200), (first, second, third), strict=True):
            assert result["total"] == 250 and result["offset"] == offset and result["limit"] == 100
            assert result["basis"] == "base_levels"
        assert [p["next_offset"] for p in (first, second, third)] == [100, 200, None]
        all_recipes = first["recipes"] + second["recipes"] + third["recipes"]
        assert len({tuple(recipe["ingredients"]) for recipe in all_recipes}) == 250
        assert page(999)["recipes"] == [] and page(999)["next_offset"] is None
        assert len(page(0, 200)["recipes"]) == 200
        for params in ({"offset": -1}, {"limit": 0}, {"limit": 201}):
            assert client.get("/api/games/p4g/recipes", params={"target": TARGET, **params}).status_code == 422

        def preferred(owned=(), lineage=(TARGET,), mode="classic"):
            response = client.post("/api/games/p4g/recipes/preferred", json={
                "target": TARGET, "owned": list(owned), "lineage": list(lineage), "mode": mode,
            })
            assert response.status_code == 200
            return response.json()

        assert preferred() == {"recipe": first["recipes"][0], "eligible_total": 250, "basis": "base_levels"}
        late = third["recipes"][-1]
        assert late not in first["recipes"]
        assert preferred(owned=late["ingredients"], mode="progression") == {
            "recipe": late, "eligible_total": 250, "basis": "base_levels",
        }
        ancestor = first["recipes"][0]["ingredients"][0]
        filtered = preferred(lineage=(ancestor, TARGET))
        assert ancestor not in filtered["recipe"]["ingredients"] and filtered["eligible_total"] < 250
        assert preferred(owned=[TARGET], lineage=(ancestor, TARGET)) == {
            "recipe": None, "eligible_total": 0, "basis": "base_levels",
        }
        for lineage in ([], [ancestor], [TARGET, TARGET], ["unknown", TARGET]):
            assert client.post("/api/games/p4g/recipes/preferred", json={
                "target": TARGET, "owned": [], "lineage": lineage, "mode": "progression",
            }).status_code == 422

        direct = client.post("/api/games/p4g/fuse", json={"ingredients": list(WORLD_INGREDIENTS)})
        assert direct.status_code == 200 and direct.json()["result"] == WORLD
        assert direct.json()["kind"] == "special" and len(direct.json()["ingredients"]) == 12
        assert client.post("/api/games/p4g/fuse", json={"ingredients": NAMES[:13]}).status_code == 422

        pair = NAMES[1:4]
        direct = client.post("/api/games/p4g/fuse", json={
            "ingredients": pair, "current_levels": [10, 11, 12],
        })
        assert direct.status_code == 200 and direct.json()["condition"] == "fixture levels:10,11,12"
        below = client.post("/api/games/p4g/fuse", json={"ingredients": pair, "current_levels": [1, 11, 12]})
        assert below.status_code == 422
        assert below.json() == {"detail": "Current levels cannot be lower than base levels."}
        fixed = client.post("/api/games/p4g/fuse", json={
            "ingredients": list(FIXED_TRIPLE), "current_levels": [10, 11, 12],
        })
        assert fixed.status_code == 422
        assert fixed.json() == {"detail": "Current levels apply only to ordinary three-Persona fusion."}
        for payload in (
            {"ingredients": pair, "current_levels": [True, 11, 12]},
            {"ingredients": pair, "current_levels": [10, 11, 100]},
            {"ingredients": pair, "current_levels": [10, 11]},
            {"ingredients": pair, "level": 10, "current_levels": [10, 11, 12]},
            {"ingredients": pair[:2], "current_levels": [10, 11, 12]},
        ):
            assert client.post("/api/games/p4g/fuse", json=payload).status_code == 422
        for game in before:
            denied = client.post(f"/api/games/{game}/fuse", json={"ingredients": list(WORLD_INGREDIENTS)})
            assert denied.status_code == 422 and denied.json() == {"detail": "Invalid request data."}
            denied = client.post(f"/api/games/{game}/fuse", json={"ingredients": pair, "current_levels": [10, 11, 12]})
            assert denied.status_code == 422 and denied.json() == {"detail": "Invalid request data."}

        registration = client.post("/api/auth/register", json={
            "email": "alice@example.com", "password": "test-password-123", "display_name": "Alice",
        })
        headers = {OWNER: registration.json()["id"]}
        assert client.patch("/api/me", headers=headers, json={"preferences": {"game": "p4g", "locale": "ja"}}).status_code == 200
        assert client.patch("/api/me", headers=headers, json={"preferences": {"game": "smt5"}}).status_code == 422

        # A foreign metadata source must not be resolved from another edition.
        with sessions.begin() as db:
            rules = db.get(Rules, "p4g")
            invalid = deepcopy(rules.data)
            invalid["metadata"]["source_id"] = db.scalar(select(Source.id).where(Source.version == "p5r"))
            rules.data = invalid
        catalog._published.cache_clear()
        assert not available()["p4g"]
        assert client.get("/api/games/p4g/catalog").status_code == 404
        assert client.patch("/api/me", headers=headers, json={"preferences": {"game": "p4g"}}).status_code == 422
        assert all(available()[game] for game in before)
