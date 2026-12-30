"""Exact per-edition API capability and bounded edition cache contracts."""
from unittest.mock import Mock

import pytest
from app import catalog
from app.catalog_models import Edition, Rules
from app.db import make_engine
from app.edition_api import (
    EditionApiCapabilities, MAX_API_INGREDIENTS, SNAPSHOT_CACHE_CAPACITY,
    _EDITION_API_CAPABILITIES, edition_api_capabilities,
)
from app.fusion import Recipe
from app.fusion_p3 import Persona3Fusion
from app.fusion_p3_legacy import Persona3FesFusion, Persona3PortableFusion
from app.fusion_p4 import Persona4Fusion
from app.seed import seed
from app.summoning_p2 import InnocentSinSummoning, EternalPunishmentSummoning
from app.spell_fusion_p1 import Persona1PS1SpellFusion, Persona1PSPSpellFusion
from app.fusion_strikers import StrikersFusion
from fastapi import HTTPException
from sqlalchemy.orm import Session


def test_exact_api_capabilities_and_registry_failclosed(monkeypatch):
    legacy = EditionApiCapabilities(6, True, False, False)
    dense = EditionApiCapabilities(12, False, True, True)
    assert all(edition_api_capabilities(game) == legacy for game in ("p5r", "p5", "p3r"))
    assert edition_api_capabilities("p4g") == edition_api_capabilities("p4") == dense
    assert edition_api_capabilities("p3") == EditionApiCapabilities(6, False, True, True)
    assert all(edition_api_capabilities(game) == EditionApiCapabilities(6, False, True, True) for game in ("p3-fes", "p3p"))
    assert all(edition_api_capabilities(game) == EditionApiCapabilities(0, False, False, False, "tarot_summoning")
               for game in ("p2-is", "p2-ep"))
    assert all(edition_api_capabilities(game) == EditionApiCapabilities(0, False, False, False, "spell_card_fusion")
               for game in ("p1-ps1", "p1-psp"))
    assert edition_api_capabilities("p5s") == EditionApiCapabilities(0, False, False, False, "strikers_fusion")
    assert edition_api_capabilities("smt3") == EditionApiCapabilities(2, False, False, False)
    assert all(edition_api_capabilities(game) == EditionApiCapabilities(4, False, False, False, "stateful_demon_fusion") for game in ("smt4", "smt4a", "smt5", "smt5v"))
    assert edition_api_capabilities("p3-answer") is None
    assert edition_api_capabilities("p4-future") is None
    assert MAX_API_INGREDIENTS == 12
    assert catalog.ENGINES["p4"] is Persona4Fusion
    monkeypatch.delitem(catalog.ENGINES, "p4")
    db = Mock(spec=Session)
    with pytest.raises(ValueError, match="No registered adapter for edition p4"):
        seed(db, edition="p4")
    assert db.mock_calls == []
    assert catalog.ENGINES["p3"] is Persona3Fusion
    monkeypatch.delitem(catalog.ENGINES, "p3")
    with pytest.raises(ValueError, match="No registered adapter for edition p3"):
        seed(db, edition="p3")
    assert db.mock_calls == []
    for game, adapter in (("p3-fes", Persona3FesFusion), ("p3p", Persona3PortableFusion)):
        assert catalog.ENGINES[game] is adapter
        monkeypatch.delitem(catalog.ENGINES, game)
        with pytest.raises(ValueError, match=f"No registered adapter for edition {game}"):
            seed(db, edition=game)
    assert db.mock_calls == []

    # Tarot titles must be bound to their own nonfusion acquisition adapter.
    for game, adapter in (("p2-is", InnocentSinSummoning), ("p2-ep", EternalPunishmentSummoning)):
        assert catalog.ENGINES[game] is adapter
        monkeypatch.delitem(catalog.ENGINES, game)
        with pytest.raises(ValueError, match=f"No registered adapter for edition {game}"):
            seed(db, edition=game)
    assert db.mock_calls == []

    # Both P1 platforms must bind their own separate Spell Card acquisition adapter.
    for game, adapter in (("p1-ps1", Persona1PS1SpellFusion), ("p1-psp", Persona1PSPSpellFusion)):
        assert catalog.ENGINES[game] is adapter
        monkeypatch.delitem(catalog.ENGINES, game)
        with pytest.raises(ValueError, match=f"No registered adapter for edition {game}"):
            seed(db, edition=game)
    assert db.mock_calls == []

    # Strikers must use the exact fixed-minimum recipe acquisition adapter.
    assert catalog.ENGINES["p5s"] is StrikersFusion
    monkeypatch.delitem(catalog.ENGINES, "p5s")
    with pytest.raises(ValueError, match="No registered adapter for edition p5s"):
        seed(db, edition="p5s")
    assert db.mock_calls == []

    # A registered adapter and recognized data profile cannot use an implicit
    # default when its API profile is missing.
    monkeypatch.delitem(_EDITION_API_CAPABILITIES, "p5r")
    with pytest.raises(ValueError, match="No API capability profile for edition p5r"):
        seed(db)
    edition = Edition(id="p5r", engine="p5r", game_id="p5", title="Royal")
    rules = Rules(version="p5r", source_id="fixture", data={})
    assert not catalog.edition_available(edition, rules, db)
    assert db.mock_calls == []


class FixtureAdapter:
    by_name = {name: {} for name in ("A", "B", "C", "T")}
    result = Recipe("T", ("A", "B", "C"), "normal", "")
    recipes = {"T": [result]}

    def fuse(self, ingredients, level=None):
        return self.result

    def recipe_page(self, target, offset, limit):
        return self.recipes[target][offset:offset+limit], 1

    def preferred_recipe(self, target, owned, lineage, mode):
        return self.result, 1


def test_paging_does_not_imply_vector_levels(monkeypatch):
    # Simulate a future paged adapter whose formula needs no level vector.
    monkeypatch.setitem(_EDITION_API_CAPABILITIES, "p4", EditionApiCapabilities(12, False, False, True))
    data = catalog.Snapshot({}, FixtureAdapter())
    ingredients = ["A", "B", "C"]
    assert catalog.fuse("p4", data, catalog.Combination(ingredients=ingredients)) == data.fusion.result
    with pytest.raises(HTTPException) as denied:
        catalog.fuse("p4", data, catalog.Combination(ingredients=ingredients, current_levels=[1, 2, 3]))
    assert denied.value.status_code == 422 and denied.value.detail == "Invalid request data."
    page = catalog.recipes("p4", data, "T")
    assert page.recipes == [data.fusion.result] and page.total == 1 and page.next_offset is None
    preferred = catalog.preferred_recipe("p4", data, catalog.PreferredGoal(target="T", owned=[], lineage=["T"]))
    assert preferred.recipe == data.fusion.result and preferred.eligible_total == 1

    # Conversely, the original legacy arrays and preferred-route rejection
    # are not affected by another edition's paged capability.
    assert catalog.recipes("p5r", data, "T") == [data.fusion.result]
    with pytest.raises(HTTPException) as denied:
        catalog.preferred_recipe("p5r", data, catalog.PreferredGoal(target="T", owned=[], lineage=["T"]))
    assert denied.value.status_code == 422


def test_eighteen_editions_fit_bounded_cache_without_cross_bind_reuse(monkeypatch):
    editions = ("p5r", "p5", "p3r", "p4g", "p4", "p3", "p3-fes", "p3p", "p2-is", "p2-ep", "p1-ps1", "p1-psp", "p5s", "smt3", "smt4", "smt4a", "smt5", "smt5v")
    assert SNAPSHOT_CACHE_CAPACITY == len(editions)
    one, two = make_engine("sqlite://"), make_engine("sqlite://")
    resolutions = []

    def fixture_snapshot(db, edition):
        resolutions.append((db.get_bind(), edition))
        return object()

    catalog._published.cache_clear()
    monkeypatch.setattr(catalog, "read_snapshot", fixture_snapshot)
    try:
        cached = {edition: catalog._published(one, edition) for edition in editions}
        assert all(catalog._published(one, edition) is cached[edition] for edition in editions)
        info = catalog._published.cache_info()
        assert (info.hits, info.misses, info.currsize, info.maxsize) == (18, 18, 18, 18)
        assert [edition for _, edition in resolutions] == list(editions)
        assert catalog._published(two, "p4g") is not cached["p4g"]
        assert catalog._published.cache_info().currsize == 18
    finally:
        catalog._published.cache_clear()
        one.dispose()
        two.dispose()
