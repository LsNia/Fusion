"""Nonfusion endpoint and record boundaries independent of publication."""
from copy import deepcopy
from unittest.mock import Mock

import pytest
from app import catalog
from app.edition_api import edition_api_capabilities
from app.summoning_schemas import SummoningGoal, SummoningPlan, SummoningRequirements
from fastapi import HTTPException
from pydantic import ValidationError


class FixtureSummoning:
    by_name = {"T": {}, "M": {}}
    material_cards = frozenset({"Card"})

    def requirements(self, target):
        return {"target": target, "methods": [
            {"kind": "tarot", "arcana": "Fool", "count": 2, "material_card": "Card",
             "condition": None, "source_id": "ref"},
            {"kind": "mutation", "from": "M", "condition": "Random candidate", "source_id": "ref"},
        ]}

    def plan(self, target, tarot_count, free_count, material_cards):
        return {**self.requirements(target), "arcana": "Fool", "required_tarot": 2,
                "direct_tarot_used": 0, "free_tarot_used": 0, "missing_tarot": 2,
                "material_required": "Card", "material_present": False, "status": "missing_cards",
                "basis": "card_requirements_only"}


def test_explicit_nonfusion_apis_and_record_boundary(monkeypatch):
    data = catalog.Snapshot({}, FixtureSummoning(), "tarot_summoning")
    calls = [
        lambda: catalog.fuse("p2-is", data, catalog.Combination(ingredients=["T", "M"])),
        lambda: catalog.recipes("p2-is", data, "T"),
        lambda: catalog.require_target(data, "not-even-known"),
        lambda: catalog.preferred_recipe("p2-is", data, catalog.PreferredGoal(target="T", owned=[], lineage=["T"])),
        lambda: catalog.optimize(data, catalog.Goal(target="T", owned=[])),
        lambda: catalog.allowed_skills(data, "T"),
    ]
    for call in calls:
        with pytest.raises(HTTPException) as denied:
            call()
        assert denied.value.status_code == 422 and denied.value.detail == catalog.SUMMONING_ONLY
    assert not hasattr(data.fusion, "fuse") and not hasattr(data.fusion, "allowed")
    monkeypatch.setattr(catalog, "snapshot", lambda *_: data)
    for record_kind in ("owned", "favorite", "pin", "goal"):
        catalog.validate_record(Mock(), "p2-is", record_kind, "T", {})
    for kind, body in (("plan", {"owned": []}), ("build", {"skills": ["A"]})):
        with pytest.raises(HTTPException) as denied:
            catalog.validate_record(Mock(), "p2-is", kind, "T", body)
        assert denied.value.status_code == 422 and denied.value.detail == catalog.SUMMONING_ONLY
    with pytest.raises(HTTPException) as denied:
        catalog.validate_record(Mock(), "p2-is", "owned", "not-known", {})
    assert denied.value.detail == "Unknown Persona in this edition."


def test_summoning_typed_wire_and_legacy_refusal():
    data = catalog.Snapshot({}, FixtureSummoning(), "tarot_summoning")
    req = catalog.summoning(data, "T")
    assert SummoningRequirements.model_validate(req).model_dump(by_alias=True) == req
    body = SummoningGoal(target="T", tarot_count=0, free_count=999)
    result = catalog.summoning_plan(data, body)
    assert SummoningPlan.model_validate(result).model_dump(by_alias=True) == result
    assert result["methods"][1]["from"] == "M"
    assert result["free_tarot_used"] == 0
    for target, cards, detail in (("unknown", [], "Unknown Persona in this edition."),
                                  ("T", ["wrong"], "Unknown material card in this edition.")):
        with pytest.raises(HTTPException) as denied:
            catalog.summoning_plan(data, SummoningGoal(target=target, tarot_count=0, free_count=0, material_cards=cards))
        assert denied.value.status_code == 422 and denied.value.detail == detail
    normal = catalog.Snapshot({}, Mock())
    for call in (lambda: catalog.summoning(normal, "T"), lambda: catalog.summoning_plan(normal, body)):
        with pytest.raises(HTTPException) as denied:
            call()
        assert denied.value.status_code == 422 and denied.value.detail == catalog.FUSION_ONLY


@pytest.mark.parametrize("changes", [
    {"tarot_count": True}, {"tarot_count": -1}, {"tarot_count": 1000}, {"tarot_count": "3"},
    {"free_count": 1.5}, {"free_count": None}, {"material_cards": ["Card", "Card"]},
    {"material_cards": [" " * 121]}, {"player_level": 99},
])
def test_summoning_plan_rejects_bad_holdings(changes):
    fields = {"target": "T", "tarot_count": 0, "free_count": 0, "material_cards": []}
    fields.update(deepcopy(changes))
    with pytest.raises(ValidationError):
        SummoningGoal.model_validate(fields)
