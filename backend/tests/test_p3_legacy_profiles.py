"""Exact FES Journey and Portable snapshot/runtime guards; no edition fallback."""
import json
from copy import deepcopy
from pathlib import Path
from unittest.mock import Mock

import pytest
from app import catalog
from app.catalog_models import Edition, Rules
from app.edition_metadata import has_edition_profile
from app.fusion_p3_legacy import Persona3FesFusion, Persona3PortableFusion
from app.seed import check_snapshot, seed
from sqlalchemy.orm import Session

BACKEND = Path(__file__).resolve().parents[1]
CANDIDATES = ("p3-fes", "p3p")
ADAPTERS = {"p3-fes": Persona3FesFusion, "p3p": Persona3PortableFusion}
LABELS = {"p3-fes": "P3 FES Journey", "p3p": "P3 Portable"}


def snapshot(edition):
    return json.loads((BACKEND / "data" / f"{edition}.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("edition", CANDIDATES)
def test_candidate_profile_and_seed_rejects_foreign_or_invalid_before_sql(edition, tmp_path, monkeypatch):
    label = LABELS[edition]
    other = "p3p" if edition == "p3-fes" else "p3-fes"
    assert has_edition_profile(edition) and catalog.ENGINES[edition] is ADAPTERS[edition]
    monkeypatch.delitem(catalog.ENGINES, edition)
    assert not has_edition_profile("p3-answer")
    initial = snapshot(edition)
    check_snapshot(initial, edition)
    path = tmp_path / "candidate.json"
    path.write_text(json.dumps(initial, ensure_ascii=False), encoding="utf-8")
    db = Mock(spec=Session)
    with pytest.raises(ValueError, match=f"No registered adapter for edition {edition}"):
        seed(db, path, edition=edition)
    assert db.mock_calls == []

    adapter = Mock()
    monkeypatch.setitem(catalog.ENGINES, edition, adapter)

    def skill(data, name):
        return next(row for row in data["skills"] if row["name"] == name)

    def telos(data):
        return next(row for row in data["entities"] if row["name"] == "Orpheus Telos")

    def fixed(data):
        return next(row for row in data["specials"] if row["result"] == "Orpheus Telos")

    variants = [
        (lambda x: x.update(edition=other), f"Expected {edition} snapshot edition"),
        (lambda x: x["rules"].update(metadata=snapshot("p3r")["rules"]["metadata"]), f"Invalid {label} metadata fields"),
        (lambda x: x["rules"]["metadata"].update(source_only=snapshot(other)["rules"]["metadata"]["source_only"]),
         f"Invalid {label} source-only scope"),
        (lambda x: x["rules"]["metadata"].update(source_id=snapshot(other)["rules"]["metadata"]["source_id"]),
         f"Missing {label} metadata source"),
        (lambda x: x["rules"]["metadata"].update(affinity_elements=list(reversed(x["rules"]["metadata"]["affinity_elements"]))),
         f"Invalid {label} affinity order"),
        (lambda x: x["rules"]["metadata"]["affinity_codes"].update(s50="neutral_50"), f"Invalid {label} affinity codes"),
        (lambda x: x["rules"]["metadata"].update(max_ingredients=12), f"Invalid {label} ingredient capacity"),
        (lambda x: x["rules"]["metadata"]["features"].update(weapon_fusion=True), f"Invalid {label} modeled features"),
        (lambda x: x["rules"]["metadata"]["features"].update(randomized_inheritance=True), f"Invalid {label} modeled features"),
        (lambda x: x["rules"]["metadata"]["features"].pop("fusion_spells"), f"Invalid {label} modeled features"),
        (lambda x: x["rules"].pop("ordinary_specials"), f"Invalid {label} rule fields"),
        (lambda x: x["rules"].update(ordinary_specials=[]), f"Invalid {label} ordinary special marker"),
        (lambda x: x["rules"]["ordinary_specials"].append("Messiah"), f"Invalid {label} ordinary special marker"),
        (lambda x: x["rules"].update(unverified_boundaries=[]), f"Invalid {label} unverified boundaries"),
        (lambda x: x["rules"].update(unverified_triangle=[]), f"Invalid {label} unverified triangle cells"),
        (lambda x: x["rules"]["unverified_triangle"].append(["Fool", "Emperor"]), f"Invalid {label} unverified triangle cells"),
        (lambda x: x["rules"]["unverified_triangle"].reverse(), f"Invalid {label} unverified triangle cells"),
        (lambda x: x["rules"]["inheritance"]["recovery"].append("dark"), f"Invalid {label} selected inheritance masks"),
        (lambda x: x["rules"]["inheritance"]["all"].append("special"), f"Invalid {label} selected inheritance masks"),
        (lambda x: x["rules"]["triangle"]["Chariot"].update(Hierophant="Temperance"), f"Invalid {label} selected triangle cells"),
        (lambda x: x["rules"]["triangle"]["Emperor"].update(Fool="Lovers"), f"Invalid {label} selected triangle cells"),
        (lambda x: x["rules"]["arcana_order"].remove("Aeon"), f"Invalid {label} arcana priority"),
        (lambda x: x["rules"]["arcana"]["Fool"].pop("Fool"), f"Invalid {label} fusion chart"),
        (lambda x: x["entities"][0].update(dlc=True), f"Unsupported {label} Persona feature"),
        (lambda x: x["entities"][0].update(inherits="fireA"), f"Invalid {label} Persona profile"),
        (lambda x: skill(x, "Trafuri").update(transferable=True), f"Invalid {label} ordinary skill"),
        (lambda x: skill(x, "Maralagidyne").update(unique=""), f"Invalid {label} ordinary skill"),
        (lambda x: skill(x, "Maralagidyne").update(transferable=True), f"Invalid {label} ordinary skill"),
        (lambda x: telos(x)["skills"].update({"Victory Cry": 96}), f"Invalid {label} Orpheus Telos profile"),
        (lambda x: telos(x).update(special=False), f"Invalid {label} Orpheus Telos profile"),
        (lambda x: fixed(x)["ingredients"].__setitem__(0, "Orpheus"), f"Invalid {label} Orpheus Telos fixed ingredients"),
    ]
    for mutate, detail in variants:
        data = deepcopy(initial)
        mutate(data)
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        with pytest.raises(ValueError, match=detail):
            seed(db, path, edition=edition)
        assert not db.mock_calls and not adapter.mock_calls


@pytest.mark.parametrize("edition", CANDIDATES)
def test_runtime_marker_masks_and_selected_cells_without_catalog_loading(edition, monkeypatch):
    initial = snapshot(edition)
    row = Edition(id=edition, game_id="p3", title=LABELS[edition], engine=edition)
    rules = Rules(version=edition, source_id=initial["rules"]["source_id"], data=deepcopy(initial["rules"]))
    db = Mock(spec=Session)
    monkeypatch.setitem(catalog.ENGINES, edition, Mock())
    assert catalog.edition_available(row, rules, db)
    db.reset_mock()
    for mutate in (
        lambda x: x.update(ordinary_specials=[]),
        lambda x: x.update(unverified_boundaries=[]),
        lambda x: x.update(unverified_triangle=[]),
        lambda x: x["inheritance"]["recovery"].append("dark"),
        lambda x: x["triangle"]["Chariot"].update(Hierophant="Temperance"),
        lambda x: x["metadata"].update(source_id="p3-metadata"),
    ):
        rules.data = deepcopy(initial["rules"])
        mutate(rules.data)
        assert not catalog.edition_available(row, rules, db)
        assert db.mock_calls == []
    rules.data = deepcopy(initial["rules"])
    row.engine = "p3" if edition == "p3-fes" else "p3-fes"
    assert not catalog.edition_available(row, rules, db)
    assert db.mock_calls == []
