"""Original PS2 Persona 3 profile; no Reload/FES/Portable fallback."""
import json
from copy import deepcopy
from itertools import combinations, islice
from pathlib import Path
from unittest.mock import Mock

import pytest
from app import catalog
from app.catalog_models import Edition, Rules
from app.edition_metadata import (
    P3_ARCANA_ORDER, P3_AFFINITY_CODES, P3_AFFINITY_ELEMENTS, P3_FEATURES,
    P3_INHERITANCE_IDS, P3_INHERITANCE_MASKS, P3_INHERITANCE_SCOPE, P3_MAX_INGREDIENTS, P3_SKILL_ELEMENTS,
    P3_SOURCE_ONLY, P3_UNVERIFIED_BOUNDARIES, has_edition_profile,
)
from app.fusion_p3 import Persona3Fusion
from app.seed import check_snapshot, seed
from sqlalchemy.orm import Session

SOURCE = "synthetic-p3-profile"
NAMES = ["Orpheus", *(f"Fixture Persona {index:02}" for index in range(1, 21))]
BACKEND = Path(__file__).resolve().parents[1]


def fixture_snapshot():
    prohibited = {frozenset(pair) for pair in islice(combinations(P3_ARCANA_ORDER, 2), 42)}

    def chart(restricted):
        selected = {
            a: {b: a if a == b else "Fool" for b in P3_ARCANA_ORDER
                if not restricted or frozenset((a, b)) not in prohibited}
            for a in P3_ARCANA_ORDER
        }
        if not restricted:
            selected["Tower"]["Sun"] = selected["Sun"]["Tower"] = "Moon"
        return selected

    return {
        "edition": "p3",
        "entities": [
            {
                "name": name, "name_ja": name, "name_ja_source_id": SOURCE,
                "arcana": P3_ARCANA_ORDER[index], "level": index + 1,
                "stats": [2] * 5, "elems": ["-"] * 10,
                "skills": {"Fixture Skill": 0, **({"Trafuri": 0} if index == 1 else {})},
                "trait": "", "bonus_traits": [],
                "inherits": P3_INHERITANCE_IDS[index % len(P3_INHERITANCE_IDS)],
                "area": "", "floor": "", "dlc": False, "special": name in {NAMES[2], NAMES[3]},
                "treasure": False, "condition": "", "condition_source_ids": [], "source_id": SOURCE,
            }
            for index, name in enumerate(NAMES)
        ],
        "skills": [
            {"name": "Fixture Skill", "element": "slash", "effect": "", "cost": "",
             "unique": "", "source_id": SOURCE, "transferable": True},
            {"name": "Trafuri", "element": "special", "effect": "", "cost": "25 SP",
             "unique": "", "source_id": SOURCE, "transferable": False},
        ],
        "specials": [
            {"result": NAMES[2], "ingredients": NAMES[4:10], "source_id": SOURCE},
            {"result": NAMES[3], "ingredients": NAMES[10:12], "source_id": SOURCE},
        ],
        "sources": [{
            "id": SOURCE, "url": "https://example.invalid", "imported": "2000-01-01",
            "status": "Unverified", "notes": "Synthetic profile test, not game evidence", "conflicts": "",
        }],
        "rules": {
            "source_id": SOURCE, "arcana": chart(True), "triangle": chart(False),
            "arcana_order": list(P3_ARCANA_ORDER), "treasure": {},
            "unverified_boundaries": list(P3_UNVERIFIED_BOUNDARIES),
            "inheritance": deepcopy(P3_INHERITANCE_MASKS),
            "metadata": {
                "default_persona": "Orpheus", "affinity_elements": list(P3_AFFINITY_ELEMENTS),
                "affinity_codes": dict(P3_AFFINITY_CODES), "skill_elements": list(P3_SKILL_ELEMENTS),
                "features": dict(P3_FEATURES), "source_only": list(P3_SOURCE_ONLY),
                "inheritance_scope": P3_INHERITANCE_SCOPE, "source_id": SOURCE,
                "max_ingredients": P3_MAX_INGREDIENTS,
            },
        },
    }


def test_p3_profile_is_independent_and_invalid_before_sql(tmp_path, monkeypatch):
    assert has_edition_profile("p3")
    assert not has_edition_profile("p3-answer")
    assert catalog.ENGINES["p3"] is Persona3Fusion
    monkeypatch.delitem(catalog.ENGINES, "p3")
    initial = fixture_snapshot()
    check_snapshot(initial, "p3")
    path = tmp_path / "p3_profile.json"
    path.write_text(json.dumps(initial, ensure_ascii=False), encoding="utf-8")
    db = Mock(spec=Session)
    with pytest.raises(ValueError, match="No registered adapter for edition p3"):
        seed(db, path, edition="p3")
    assert db.mock_calls == []

    adapter = Mock()
    monkeypatch.setitem(catalog.ENGINES, "p3", adapter)
    reload = json.loads((BACKEND / "data" / "p3r.json").read_text(encoding="utf-8"))
    variants = [
        (lambda x: x.update(edition="p3r"), "Expected p3 snapshot edition"),
        (lambda x: x["rules"].pop("metadata"), "Invalid P3 original metadata fields"),
        (lambda x: x["rules"].update(metadata=reload["rules"]["metadata"]), "Invalid P3 original metadata fields"),
        (lambda x: x["rules"]["metadata"].update(affinity_elements=list(reversed(P3_AFFINITY_ELEMENTS))),
         "Invalid P3 original affinity order"),
        (lambda x: x["rules"]["metadata"]["affinity_codes"].update(s50="neutral_50"), "Invalid P3 original affinity codes"),
        (lambda x: x["rules"]["metadata"].update(default_persona="Arsène"), "Invalid P3 original default Persona"),
        (lambda x: x["rules"]["metadata"].update(max_ingredients=12), "Invalid P3 original ingredient capacity"),
        (lambda x: x["rules"]["metadata"]["features"].update(skill_cards=True), "Invalid P3 original modeled features"),
        (lambda x: x["rules"]["metadata"]["features"].update(randomized_inheritance=True),
         "Invalid P3 original modeled features"),
        (lambda x: x["rules"]["metadata"]["features"].update(fusion_spells=True), "Invalid P3 original modeled features"),
        (lambda x: x["rules"]["metadata"]["source_only"].append("skill_cards"), "Invalid P3 original source-only scope"),
        (lambda x: x["rules"]["metadata"].update(inheritance_scope="manual"), "Invalid P3 original inheritance scope"),
        (lambda x: x["rules"]["metadata"].update(source_id="foreign"), "Missing P3 original metadata source"),
        (lambda x: x["entities"][0]["elems"].__setitem__(0, "s50"), "Invalid data for Orpheus"),
        (lambda x: x["entities"][0].update(dlc=True), "Unsupported P3 original Persona feature"),
        (lambda x: x["entities"][0].update(inherits="fireA"), "Invalid P3 original Persona profile"),
        (lambda x: x["entities"][0].update(arcana="Aeon"), "Invalid P3 original Persona profile"),
        (lambda x: x["skills"][0].update(element="gun"), "Invalid P3 original ordinary skill"),
        (lambda x: x["skills"][0].update(element="special"), "Invalid P3 original ordinary skill"),
        (lambda x: x["skills"][0].update(rank=1), "Unexpected P3 original skills fields"),
        (lambda x: x["rules"]["inheritance"].update(slash=["nuclear"]), "Invalid P3 original selected inheritance masks"),
        (lambda x: x["rules"]["inheritance"]["recovery"].append("dark"), "Invalid P3 original selected inheritance masks"),
        (lambda x: x["rules"]["inheritance"]["all"].append("special"), "Invalid P3 original selected inheritance masks"),
        (lambda x: x["rules"].pop("unverified_boundaries"), "Invalid P3 original rule fields"),
        (lambda x: x["rules"].update(unverified_boundaries=[]), "Invalid P3 original unverified boundaries"),
        (lambda x: x["rules"]["unverified_boundaries"].append("other"), "Invalid P3 original unverified boundaries"),
        (lambda x: x["rules"].update(unverified_boundaries="mixed_triangle_top_operand"), "Invalid P3 original unverified boundaries"),
        (lambda x: x["skills"][1].update(transferable=True), "Invalid P3 original ordinary skill"),
        (lambda x: x["skills"][1].update(element="support"), "Invalid P3 original ordinary skill"),
        (lambda x: x["rules"]["arcana_order"].append("Aeon"), "Invalid P3 original arcana priority"),
        (lambda x: x["rules"]["arcana"]["Fool"].pop("Fool"), "Invalid P3 original fusion chart"),
        (lambda x: x["rules"]["triangle"]["Moon"].pop("Sun"), "Invalid P3 original fusion chart"),
        (lambda x: x["rules"]["triangle"].update(Aeon={}), "Invalid P3 original fusion chart"),
        (lambda x: x["rules"]["triangle"]["Tower"].update(Sun="Star"), "Invalid P3 original adjudicated triangle cell"),
        (lambda x: x["rules"]["triangle"].pop("Sun"), "Invalid P3 original adjudicated triangle cell"),
        (lambda x: x["specials"][0]["ingredients"].append(NAMES[11]), "Invalid P3 original special ingredient count"),
    ]
    for mutate, message in variants:
        data = deepcopy(initial)
        mutate(data)
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        with pytest.raises(ValueError, match=message):
            seed(db, path, edition="p3")
        assert db.mock_calls == [] and adapter.mock_calls == []


def test_p3_exact_runtime_marker_and_masks_fail_closed(monkeypatch):
    snapshot = fixture_snapshot()
    edition = Edition(id="p3", game_id="p3", title="Original", engine="p3")
    rules = Rules(version="p3", source_id=SOURCE, data=deepcopy(snapshot["rules"]))
    db = Mock(spec=Session)
    monkeypatch.setitem(catalog.ENGINES, "p3", Mock())
    assert catalog.edition_available(edition, rules, db)
    db.reset_mock()

    for mutate in (
        lambda data: data.pop("unverified_boundaries"),
        lambda data: data.update(unverified_boundaries=[]),
        lambda data: data["inheritance"]["recovery"].append("dark"),
        lambda data: data["inheritance"]["all"].append("special"),
        lambda data: data["triangle"]["Tower"].update(Sun="Star"),
        lambda data: data["triangle"].pop("Sun"),
    ):
        rules.data = deepcopy(snapshot["rules"])
        mutate(rules.data)
        assert not catalog.edition_available(edition, rules, db)
        # Disputed marker/mask must fail before any entity/source lookup.
        assert db.mock_calls == []
    rules.data = deepcopy(snapshot["rules"])
    edition.engine = "p3r"
    assert not catalog.edition_available(edition, rules, db)
    assert db.mock_calls == []


def test_p3_uncertainty_marker_cannot_leak_into_other_editions():
    for edition, detail in (("p3r", "Invalid P3 Reload rule fields"), ("p4g", "Invalid P4 Golden rule fields")):
        data = json.loads((BACKEND / "data" / f"{edition}.json").read_text(encoding="utf-8"))
        check_snapshot(data, edition)
        data["rules"]["unverified_boundaries"] = list(P3_UNVERIFIED_BOUNDARIES)
        with pytest.raises(ValueError, match=detail):
            check_snapshot(data, edition)
