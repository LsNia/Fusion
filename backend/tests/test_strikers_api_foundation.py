"""Fixed-target Strikers API boundaries and independent cascade witnesses."""
from copy import deepcopy
from unittest.mock import Mock

import pytest
from app import catalog
from app.strikers_routes import strikers_fuse, strikers_plan, strikers_recipes
from app.strikers_schemas import StrikersMatchGoal, StrikersPlanGoal
from fastapi import HTTPException
from pydantic import ValidationError


class FixtureStrikers:
    by_name = {
        "A": {"level": 5, "condition": ""},
        "B": {"level": 6, "condition": ""},
        "C": {"level": 12, "condition": ""},
        "D": {"level": 13, "condition": "Request"},
        "T": {"level": 25, "condition": ""},
        "H": {"level": 18, "condition": ""},
    }
    acquisitions = {"A": {"area": "Jail A", "source_id": "p5s-acquire"},
                    "B": {"area": "Jail B", "source_id": "p5s-acquire"},
                    "H": {"area": "Jail H", "source_id": "p5s-acquire"}}

    def __init__(self):
        self.rows = {target: [] for target in self.by_name}
        for target, parts in (
            ("C", (("A", 7), ("B", 8))),
            ("D", (("A", 10), ("B", 9))),
            ("T", (("C", 15), ("D", 14))),
            ("C", (("A", 7), ("H", 19))),
        ):
            self.rows[target].append({"result": target,
                                      "ingredients": [{"name": name, "min_level": level} for name, level in parts],
                                      "condition": self.by_name[target]["condition"] or None,
                                      "source_id": "p5s-recipes"})

    def requirements(self, target):
        return {"target": target, "recipes": deepcopy(self.rows[target]), "basis": "verified_fixed_recipes"}

    def match(self, ingredients, current_levels=None, target=None):
        levels = dict(zip(ingredients, current_levels or [None] * len(ingredients)))
        matches = []
        for result, rows in self.rows.items():
            if target is not None and target != result:
                continue
            for row in rows:
                if set(levels) != {i["name"] for i in row["ingredients"]}:
                    continue
                checks = [{"name": i["name"], "min_level": i["min_level"], "current_level": levels[i["name"]],
                           "missing_levels": None if levels[i["name"]] is None else max(0, i["min_level"] - levels[i["name"]])}
                          for i in row["ingredients"]]
                status = ("missing" if any((check["missing_levels"] or 0) > 0 for check in checks)
                          else "unknown" if any(check["current_level"] is None for check in checks) else "met")
                matches.append({"recipe": deepcopy(row), "level_status": status, "checks": checks})
        return {"status": "matches" if matches else "no_verified_recipe", "recipes": matches,
                "basis": "verified_fixed_recipes"}

    def plan(self, target, owned, *, mode):
        result = {"target": target, "mode": mode, "status": "no_verified_route", "reason": "source_limited",
                  "nodes": [], "root_id": None, "missing": [], "operations": 0, "basis": "verified_fixed_recipes"}
        if target != "C":
            return result
        def node(id_, name, origin, required, current=None, recipe=None, children=(), area=None):
            base = self.by_name[name]["level"]
            return {"id": id_, "persona": name, "origin": origin, "base_level": base,
                    "required_level": required, "current_level": current,
                    "training_from_base": max(0, required-base),
                    "training_levels": None if current is None else max(0, required-current),
                    "ingredients": list(children), "recipe": recipe, "area": area}
        if target in owned:
            result.update(status="already_owned", reason=None, root_id=1,
                          nodes=[node(1, target, "owned", self.by_name[target]["level"], owned[target])])
            return result
        result.update(status="found", reason=None, root_id=3, missing=[2], operations=1,
                      nodes=[node(1, "A", "owned", 7, owned.get("A")),
                             node(2, "B", "acquire", 8, area="Jail B"),
                             node(3, "C", "fusion", 12, recipe=deepcopy(self.rows["C"][0]), children=(1, 2))])
        return result


def snapshot(engine=None):
    return catalog.Snapshot({"sources": [{"id": "p5s-acquire"}, {"id": "p5s-recipes"}]},
                            engine or FixtureStrikers(), "strikers_fusion")


def test_complete_target_selected_matches_and_level_status():
    data = snapshot()
    reverse = strikers_recipes(data, "C")
    assert len(reverse.recipes) == 2 and reverse.recipes[0].ingredients[0].min_level == 7
    match = strikers_fuse(data, StrikersMatchGoal(ingredients=["B", "A"], current_levels=[8, 7]))
    assert match.status == "matches" and len(match.recipes) == 2
    assert {row.recipe.result: row.level_status for row in match.recipes} == {"C": "met", "D": "missing"}
    by_name = {row.recipe.result: row for row in match.recipes}
    assert [row.missing_levels for row in by_name["D"].checks] == [3, 1]
    unknown = strikers_fuse(data, StrikersMatchGoal(ingredients=["A", "B"], target="C"))
    assert unknown.recipes[0].level_status == "unknown" and all(c.missing_levels is None for c in unknown.recipes[0].checks)
    mixed = strikers_fuse(data, StrikersMatchGoal(ingredients=["A", "B"], current_levels=[None, 6], target="C"))
    assert mixed.recipes[0].level_status == "missing"
    assert strikers_fuse(data, StrikersMatchGoal(ingredients=["C", "H"])).status == "no_verified_recipe"
    for goal, detail in (
        (StrikersMatchGoal(ingredients=["A", "unknown"]), "Unknown Persona in this edition."),
        (StrikersMatchGoal(ingredients=["A", "B"], target="unknown"), "Unknown Persona in this edition."),
        (StrikersMatchGoal(ingredients=["A", "B"], current_levels=[4, 6]), "Current levels cannot be lower than base levels."),
    ):
        with pytest.raises(HTTPException) as denied:
            strikers_fuse(data, goal)
        assert denied.value.status_code == 422 and denied.value.detail == detail


def test_incomplete_or_false_direct_witness_is_sanitized(monkeypatch):
    engine = FixtureStrikers()
    data = snapshot(engine)
    goal = StrikersMatchGoal(ingredients=["A", "B"], current_levels=[7, 8])
    good = engine.match(tuple(goal.ingredients), tuple(goal.current_levels))
    for mutation in (
        lambda value: value["recipes"].pop(),
        lambda value: value["recipes"][0].update(level_status="unknown"),
        lambda value: value["recipes"][0]["checks"][0].update(missing_levels=1),
        lambda value: value["recipes"][0]["recipe"]["ingredients"][0].update(min_level=6),
    ):
        wrong = deepcopy(good)
        mutation(wrong)
        monkeypatch.setattr(engine, "match", lambda *_: wrong)
        with pytest.raises(HTTPException) as denied:
            strikers_fuse(data, goal)
        assert denied.value.status_code == 500 and denied.value.detail == "Strikers recipe could not be verified."


def test_cascade_training_unknown_and_actual_source_proof(monkeypatch):
    engine = FixtureStrikers()
    data = snapshot(engine)
    goal = StrikersPlanGoal(target="C", owned=[{"name": "A", "current_level": 5}])
    value = strikers_plan(data, goal)
    assert value.status == "found" and value.root_id == 3 and value.missing == [2]
    assert value.nodes[0].training_from_base == value.nodes[0].training_levels == 2
    assert value.nodes[1].training_from_base == 2 and value.nodes[1].training_levels is None
    assert value.nodes[1].area == "Jail B"
    unknown = strikers_plan(data, StrikersPlanGoal(target="C", owned=[{"name": "A"}]))
    assert unknown.nodes[0].current_level is None and unknown.nodes[0].training_levels is None
    assert strikers_plan(data, StrikersPlanGoal(target="C", owned=[{"name": "C"}])).status == "already_owned"
    assert strikers_plan(data, StrikersPlanGoal(target="T")).status == "no_verified_route"
    good = engine.plan(goal.target, {"A": 5}, mode=goal.mode)
    for mutation in (
        lambda value: value["nodes"][0].update(training_levels=0),
        lambda value: value["nodes"][1].update(area="Fake Jail"),
        lambda value: value["nodes"][2].update(ingredients=[1, 1]),
        lambda value: value["nodes"][1].update(required_level=9, training_from_base=3),
        lambda value: value["nodes"][0].update(current_level=7, training_levels=0),
        lambda value: value.update(missing=[]),
        lambda value: value["nodes"][1].update(origin="owned", area=None),
    ):
        wrong = deepcopy(good)
        mutation(wrong)
        monkeypatch.setattr(engine, "plan", lambda *_args, **_kwargs: wrong)
        with pytest.raises(HTTPException) as denied:
            strikers_plan(data, goal)
        assert denied.value.status_code == 500 and denied.value.detail == "Strikers route could not be verified."
    # This is a legitimate classic input, but progression cannot disguise
    # a missing required high-level material as lower-level crafting.
    high = deepcopy(good)
    high["nodes"][1].update(persona="H", base_level=18, required_level=19, training_from_base=1, area="Jail H")
    high["nodes"][2]["recipe"] = deepcopy(engine.rows["C"][1])
    monkeypatch.setattr(engine, "plan", lambda *_args, **_kwargs: high)
    with pytest.raises(HTTPException) as denied:
        strikers_plan(data, goal)
    assert denied.value.status_code == 500
    high["mode"] = "classic"
    classic = strikers_plan(data, StrikersPlanGoal(target="C", owned=[{"name":"A","current_level":5}], mode="classic"))
    assert classic.nodes[1].required_level == 19


def test_old_mechanics_and_record_boundaries(monkeypatch):
    data = snapshot()
    for call in (
        lambda: catalog.fuse("p5s", data, catalog.Combination(ingredients=["A", "B"])),
        lambda: catalog.recipes("p5s", data, "C"),
        lambda: catalog.allowed_skills(data, "C"),
        lambda: catalog.preferred_recipe("p5s", data, catalog.PreferredGoal(target="C", owned=[], lineage=["C"])),
        lambda: catalog.optimize(data, catalog.Goal(target="C", owned=[])),
    ):
        with pytest.raises(HTTPException) as denied:
            call()
        assert denied.value.status_code == 422 and denied.value.detail == catalog.STRIKERS_ONLY
    for call, detail in (
        (lambda: catalog.summoning(data, "C"), catalog.STRIKERS_NOT_SUMMONING),
        (lambda: catalog.spell_cards(data), catalog.STRIKERS_NOT_SPELL_CARD),
    ):
        with pytest.raises(HTTPException) as denied:
            call()
        assert denied.value.status_code == 422 and denied.value.detail == detail
    for mechanics in ("fusion", "tarot_summoning", "spell_card_fusion"):
        other = catalog.Snapshot({}, Mock(), mechanics)
        for call in (
            lambda: strikers_recipes(other, "C"),
            lambda: strikers_fuse(other, StrikersMatchGoal(ingredients=["A", "B"])),
            lambda: strikers_plan(other, StrikersPlanGoal(target="C")),
        ):
            with pytest.raises(HTTPException) as denied:
                call()
            assert denied.value.status_code == 422 and denied.value.detail == catalog.NOT_STRIKERS
        assert other.fusion.mock_calls == []
    monkeypatch.setattr(catalog, "snapshot", lambda *_: data)
    for kind in ("owned", "favorite", "pin", "goal"):
        catalog.validate_record(Mock(), "p5s", kind, "C", {})
    for kind, body in (("plan", {"owned": []}), ("build", {"skills": ["A"]})):
        with pytest.raises(HTTPException) as denied:
            catalog.validate_record(Mock(), "p5s", kind, "C", body)
        assert denied.value.status_code == 422 and denied.value.detail == catalog.STRIKERS_ONLY


@pytest.mark.parametrize("changes", [
    {"ingredients":["A"]}, {"ingredients":["A","B","C","D","E","F"]},
    {"ingredients":["A","A"]}, {"current_levels":[1]}, {"current_levels":[1,2,3]},
    {"current_levels":[True,8]}, {"current_levels":[5.5,8]}, {"current_levels":[0,8]},
    {"current_levels":[100,8]}, {"level":99}, {"persona_points":1000},
])
def test_direct_input_strict(changes):
    fields = {"ingredients": ["A", "B"]}
    fields.update(changes)
    with pytest.raises(ValidationError):
        StrikersMatchGoal.model_validate(fields)


@pytest.mark.parametrize("changes", [
    {"owned":[{"name":"A"},{"name":"A"}]}, {"owned":[{"name":"A","current_level":True}]},
    {"owned":[{"name":"A","current_level":100}]}, {"owned":["A"]},
    {"mode":"cheap"}, {"skills":["A"]},
])
def test_cascade_input_strict(changes):
    fields = {"target": "C"}
    fields.update(changes)
    with pytest.raises(ValidationError):
        StrikersPlanGoal.model_validate(fields)
