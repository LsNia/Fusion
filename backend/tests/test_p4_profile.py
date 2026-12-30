"""Original PS2 edition's exact snapshot profile, never a Golden fallback."""
import json
from copy import deepcopy
from itertools import combinations, islice
from pathlib import Path
from unittest.mock import Mock

import pytest
from app import catalog
from app.edition_metadata import (
    GOLDEN_FEATURES, GOLDEN_SOURCE_ONLY, P4_ARCANA, P4_ARCANA_ORDER,
    P4_AFFINITY_CODES, P4_AFFINITY_ELEMENTS, P4_FEATURES, P4_INHERITANCE_IDS,
    P4_INHERITANCE_SCOPE, P4_MAX_INGREDIENTS, P4_SKILL_ELEMENTS, P4_SOURCE_ONLY, P4_UNVERIFIED_TRIANGLE,
    has_edition_profile,
)
from app.fusion_p4 import Persona4Fusion
from app.seed import check_snapshot, seed
from sqlalchemy.orm import Session

SOURCE = "synthetic-p4-profile"
WORLD = "Izanagi-no-Okami"
NAMES = ["Izanagi", *(f"Fixture Persona {index:02}" for index in range(1, 21)), WORLD]


def fixture_snapshot():
    prohibited = {frozenset(pair) for pair in islice(combinations(P4_ARCANA_ORDER, 2), 9)}

    def chart(restricted):
        result = {
            a: {b: a if a == b else "Fool" for b in P4_ARCANA_ORDER
                if not restricted or frozenset((a, b)) not in prohibited}
            for a in P4_ARCANA_ORDER
        }
        if not restricted:
            result["Hermit"]["Hanged"] = result["Hanged"]["Hermit"] = "Strength"
        return result

    return {
        "edition": "p4",
        "entities": [
            {
                "name": name, "name_ja": name, "name_ja_source_id": SOURCE,
                "arcana": P4_ARCANA[index], "level": (91 if name == WORLD else index + 1),
                "stats": [2] * 5, "elems": ["-", "-", "-", "-", "-", "s50", "-", "-"],
                "skills": {"Fixture Skill": 0}, "trait": "", "bonus_traits": [],
                "inherits": P4_INHERITANCE_IDS[index % len(P4_INHERITANCE_IDS)],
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
            {"result": WORLD, "ingredients": NAMES[:12], "source_id": SOURCE},
            {"result": NAMES[2], "ingredients": NAMES[4:7], "source_id": SOURCE},
        ],
        "sources": [{
            "id": SOURCE, "url": "https://example.invalid", "imported": "2000-01-01",
            "status": "Unverified", "notes": "Synthetic profile test, not game evidence", "conflicts": "",
        }],
        "rules": {
            "source_id": SOURCE, "arcana": chart(True), "triangle": chart(False),
            "arcana_order": list(P4_ARCANA_ORDER), "treasure": {},
            "unverified_triangle": [list(pair) for pair in P4_UNVERIFIED_TRIANGLE],
            "inheritance": {profile: ["phys", "passive"] for profile in P4_INHERITANCE_IDS},
            "metadata": {
                "default_persona": "Izanagi", "affinity_elements": list(P4_AFFINITY_ELEMENTS),
                "affinity_codes": dict(P4_AFFINITY_CODES), "skill_elements": list(P4_SKILL_ELEMENTS),
                "features": dict(P4_FEATURES), "source_only": list(P4_SOURCE_ONLY),
                "inheritance_scope": P4_INHERITANCE_SCOPE, "source_id": SOURCE,
                "max_ingredients": P4_MAX_INGREDIENTS,
            },
        },
    }


def test_p4_profile_and_registry_are_independent(tmp_path, monkeypatch):
    assert has_edition_profile("p4")
    assert catalog.ENGINES["p4"] is Persona4Fusion
    monkeypatch.delitem(catalog.ENGINES, "p4")
    initial = fixture_snapshot()
    check_snapshot(initial, "p4")
    path = tmp_path / "p4_profile.json"
    path.write_text(json.dumps(initial, ensure_ascii=False), encoding="utf-8")
    db = Mock(spec=Session)
    with pytest.raises(ValueError, match="No registered adapter for edition p4"):
        seed(db, path, edition="p4")
    assert db.mock_calls == []

    # Invalid PS2 snapshots must be rejected before adapter construction or SQL.
    adapter = Mock()
    monkeypatch.setitem(catalog.ENGINES, "p4", adapter)
    variants = [
        (lambda x: x.update(edition="p4g"), "Expected p4 snapshot edition"),
        (lambda x: x["rules"].pop("metadata"), "Invalid P4 original metadata fields"),
        (lambda x: x["rules"]["metadata"].update(affinity_elements=list(reversed(P4_AFFINITY_ELEMENTS))),
         "Invalid P4 original affinity order"),
        (lambda x: x["rules"]["metadata"]["affinity_codes"].update(s50="resist"), "Invalid P4 original affinity codes"),
        (lambda x: x["rules"]["metadata"].update(default_persona="Arsène"), "Invalid P4 original default Persona"),
        (lambda x: x["rules"]["metadata"].update(max_ingredients=6), "Invalid P4 original ingredient capacity"),
        (lambda x: x["rules"]["metadata"].update(features=dict(GOLDEN_FEATURES)), "Invalid P4 original modeled features"),
        (lambda x: x["rules"]["metadata"]["features"].update(randomized_inheritance=True),
         "Invalid P4 original modeled features"),
        (lambda x: x["rules"]["metadata"].update(source_only=list(GOLDEN_SOURCE_ONLY)), "Invalid P4 original source-only scope"),
        (lambda x: x["rules"]["metadata"].update(inheritance_scope="manual"), "Invalid P4 original inheritance scope"),
        (lambda x: x["rules"]["metadata"].update(source_id="foreign"), "Missing P4 original metadata source"),
        (lambda x: x["entities"][0]["elems"].__setitem__(0, "s50"), "Invalid P4 original neutral coefficient position"),
        (lambda x: x["entities"][0].update(dlc=True), "Unsupported P4 original Persona feature"),
        (lambda x: x["entities"][0].update(inherits="fireA"), "Invalid P4 original Persona profile"),
        (lambda x: x["entities"][0].update(arcana="Aeon"), "Invalid P4 original Persona profile"),
        (lambda x: x["skills"][0].update(element="gun"), "Invalid P4 original ordinary skill"),
        (lambda x: x["skills"][0].update(rank=1), "Unexpected P4 original skills fields"),
        (lambda x: x["rules"]["inheritance"].update(phys=["nuclear"]), "Invalid P4 original inheritance mask"),
        (lambda x: x["rules"]["arcana_order"].append("Jester"), "Invalid P4 original arcana priority"),
        (lambda x: x["rules"].pop("unverified_triangle"), "Invalid P4 original rule fields"),
        (lambda x: x["rules"].update(unverified_triangle=[]), "Invalid P4 original unverified triangle cells"),
        (lambda x: x["rules"]["unverified_triangle"].append(["Hanged", "Hermit"]), "Invalid P4 original unverified triangle cells"),
        (lambda x: x["rules"]["unverified_triangle"][0].reverse(), "Invalid P4 original unverified triangle cells"),
        (lambda x: x["rules"]["unverified_triangle"].append(["Emperor", "Tower"]), "Invalid P4 original unverified triangle cells"),
        (lambda x: x["rules"]["unverified_triangle"].__setitem__(0, ["Aeon", "Tower"]), "Invalid P4 original unverified triangle cells"),
        (lambda x: x["rules"]["arcana"]["Fool"].pop("Fool"), "Invalid P4 original fusion chart"),
        (lambda x: x["rules"]["triangle"]["Moon"].pop("Sun"), "Invalid P4 original fusion chart"),
        (lambda x: x["rules"]["triangle"]["Moon"].update(Sun="World"), "Invalid P4 original fusion chart"),
        (lambda x: x["rules"]["triangle"].update(Aeon={}), "Invalid P4 original fusion chart"),
        (lambda x: (x["rules"]["triangle"]["Hermit"].update(Hanged="Death"),
                    x["rules"]["triangle"]["Hanged"].update(Hermit="Death")),
         "Invalid P4 original adjudicated triangle cell"),
        (lambda x: x["specials"][0].update(ingredients=NAMES[:11]), "Invalid P4 original World special ingredient count"),
        (lambda x: x["specials"][1].update(ingredients=[NAMES[4], WORLD]), "P4 original World Persona cannot be a fusion ingredient"),
        (lambda x: x["entities"][-1].update(special=False), "Invalid P4 original World Persona"),
    ]
    for mutate, message in variants:
        data = deepcopy(initial)
        mutate(data)
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        with pytest.raises(ValueError, match=message):
            seed(db, path, edition="p4")
        assert db.mock_calls == []
        assert adapter.mock_calls == []


def test_original_uncertainty_marker_cannot_leak_into_golden():
    golden = json.loads((Path(__file__).resolve().parents[1] / "data" / "p4g.json").read_text(encoding="utf-8"))
    check_snapshot(golden, "p4g")
    golden["rules"]["unverified_triangle"] = [list(pair) for pair in P4_UNVERIFIED_TRIANGLE]
    with pytest.raises(ValueError, match="Invalid P4 Golden rule fields"):
        check_snapshot(golden, "p4g")
