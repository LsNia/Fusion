"""Separate Spell Card API boundaries; no Persona fusion or Tarot fallback."""
from copy import deepcopy
from unittest.mock import Mock

import pytest
from app import catalog
from app.spell_card_schemas import SpellCardCatalog, SpellCardGoal
from fastapi import HTTPException
from pydantic import ValidationError


class FixtureSpellCards:
    by_name = {"Persona": {}, "Other": {}}
    card_names = frozenset({"Demon A", "Demon B"})
    totem_items = frozenset({"Totem"})

    def card_catalog(self):
        return {
            "cards": [
                {"name": name, "name_ja": name, "order": "Demon Order", "level": 1,
                 "transfers": [], "areas": [], "source_id": "ref"}
                for name in sorted(self.card_names)
            ],
            "totems": [{"result": "Persona", "item": "Totem", "ingredients": ["Demon A", "Demon B"], "source_id": "ref"}],
        }

    def spell_fuse(self, cards, totem=None):
        found = len(set(cards)) == 2
        return {"status": "found" if found else "not_applicable", "cards": sorted(cards),
                "totem": totem, "result": "Persona" if found else None,
                "condition": "Source-limited model", "source_id": "ref", "basis": "base_spell_cards"}

    def recipe_page(self, target, offset, limit):
        rows = [self.spell_fuse(("Demon A", "Demon B"))] if target == "Persona" else []
        return {"recipes": rows[offset:offset+limit], "total": len(rows), "offset": offset, "limit": limit,
                "next_offset": offset+limit if offset+limit < len(rows) else None, "basis": "base_spell_cards"}


def test_spell_card_wire_and_reverse_replay():
    engine = FixtureSpellCards()
    data = catalog.Snapshot({"sources": [{"id": "ref"}]}, engine, "spell_card_fusion")
    catalog_response = catalog.spell_cards(data)
    assert SpellCardCatalog.model_validate(catalog_response).model_dump() == engine.card_catalog()
    direct = catalog.spell_fuse(data, SpellCardGoal(cards=["Demon B", "Demon A"]))
    assert direct.status == "found" and direct.result == "Persona"
    page = catalog.spell_recipes(data, "Persona", offset=0, limit=1)
    assert page.total == 1 and page.next_offset is None and page.recipes == [direct]
    empty = catalog.spell_recipes(data, "Persona", offset=100, limit=200)
    assert not empty.recipes and empty.total == 1 and empty.next_offset is None
    no_recipe = catalog.spell_recipes(data, "Other", offset=0, limit=100)
    assert not no_recipe.recipes and no_recipe.total == 0
    same = catalog.spell_fuse(data, SpellCardGoal(cards=["Demon A", "Demon A"]))
    assert same.status == "not_applicable" and same.result is None
    for goal, error in (
        (SpellCardGoal(cards=["Persona", "Demon A"]), "Unknown Spell Card in this edition."),
        (SpellCardGoal(cards=["Demon A", "Demon B"], totem="wrong"), "Unknown Totem item in this edition."),
    ):
        with pytest.raises(HTTPException) as denied:
            catalog.spell_fuse(data, goal)
        assert denied.value.status_code == 422 and denied.value.detail == error
    with pytest.raises(HTTPException) as denied:
        catalog.spell_recipes(data, "Demon A")
    assert denied.value.status_code == 404


def test_wrong_mechanics_never_calls_an_incompatible_adapter(monkeypatch):
    data = catalog.Snapshot({"sources": []}, FixtureSpellCards(), "spell_card_fusion")
    for call in (
        lambda: catalog.fuse("p1-ps1", data, catalog.Combination(ingredients=["Persona", "Other"])),
        lambda: catalog.recipes("p1-ps1", data, "Persona"),
        lambda: catalog.preferred_recipe("p1-ps1", data, catalog.PreferredGoal(target="Persona", owned=[], lineage=["Persona"])),
        lambda: catalog.optimize(data, catalog.Goal(target="Persona", owned=[])),
        lambda: catalog.allowed_skills(data, "Persona"),
    ):
        with pytest.raises(HTTPException) as denied:
            call()
        assert denied.value.status_code == 422 and denied.value.detail == catalog.SPELL_CARD_ONLY
    for call in (lambda: catalog.summoning(data, "Persona"),
                 lambda: catalog.summoning_plan(data, Mock())):
        with pytest.raises(HTTPException) as denied:
            call()
        assert denied.value.status_code == 422 and denied.value.detail == catalog.SPELL_CARD_NOT_SUMMONING
    for mechanics, message in (("fusion", catalog.FUSION_NOT_SPELL_CARD),
                               ("tarot_summoning", catalog.SUMMONING_NOT_SPELL_CARD)):
        incompatible = catalog.Snapshot({}, Mock(), mechanics)
        for call in (lambda: catalog.spell_cards(incompatible),
                     lambda: catalog.spell_fuse(incompatible, SpellCardGoal(cards=["Demon A", "Demon B"])),
                     lambda: catalog.spell_recipes(incompatible, "Persona")):
            with pytest.raises(HTTPException) as denied:
                call()
            assert denied.value.status_code == 422 and denied.value.detail == message
        assert incompatible.fusion.mock_calls == []
    monkeypatch.setattr(catalog, "snapshot", lambda *_: data)
    for kind in ("owned", "favorite", "pin", "goal"):
        catalog.validate_record(Mock(), "p1-ps1", kind, "Persona", {})
    for kind, body in (("plan", {"owned": []}), ("build", {"skills": ["A"]})):
        with pytest.raises(HTTPException) as denied:
            catalog.validate_record(Mock(), "p1-ps1", kind, "Persona", body)
        assert denied.value.detail == catalog.SPELL_CARD_ONLY
    with pytest.raises(HTTPException) as denied:
        catalog.validate_record(Mock(), "p1-ps1", "owned", "Demon A", {})
    assert denied.value.detail == "Unknown Persona in this edition."


def test_invalid_or_inconsistent_recipe_certificate_is_not_exposed(monkeypatch):
    engine = FixtureSpellCards()
    data = catalog.Snapshot({"sources": [{"id": "ref"}]}, engine, "spell_card_fusion")
    good = engine.recipe_page("Persona", 0, 100)
    wrong = deepcopy(good)
    wrong["recipes"][0].update(condition="Not the real forward result")
    monkeypatch.setattr(engine, "recipe_page", lambda *_: wrong)
    with pytest.raises(HTTPException) as denied:
        catalog.spell_recipes(data, "Persona", offset=0, limit=100)
    assert denied.value.status_code == 500 and denied.value.detail == "Spell Card fusion could not be verified."
    bad = engine.spell_fuse(("Demon A", "Demon B"))
    bad["status"] = "unverified"
    monkeypatch.setattr(engine, "spell_fuse", lambda *_: bad)
    with pytest.raises(HTTPException) as denied:
        catalog.spell_fuse(data, SpellCardGoal(cards=["Demon A", "Demon B"]))
    assert denied.value.status_code == 500 and denied.value.detail == "Spell Card fusion could not be verified."


@pytest.mark.parametrize("changes", [
    {"cards": ["A"]}, {"cards": ["A", "B", "C"]}, {"cards": [1, "B"]},
    {"cards": ["", "B"]}, {"totem": 3}, {"totem": ""}, {"gem": "No"},
    {"level": 99}, {"owned": ["Demon A"]},
])
def test_spell_pair_input_is_exact(changes):
    fields = {"cards": ["A", "B"], "totem": None}
    fields.update(changes)
    with pytest.raises(ValidationError):
        SpellCardGoal.model_validate(fields)
