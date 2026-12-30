"""Typed Strikers fixed recipe/cascade routes with independent witness checks."""
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from .catalog import Dataset, Snapshot, StrikersAdapter, require_strikers
from .security import require_same_origin
from .strikers_schemas import (
    StrikersMatch, StrikersMatchGoal, StrikersPlan, StrikersPlanGoal,
    StrikersRecipe, StrikersRequirements,
)

router = APIRouter(prefix="/games", tags=["games"], dependencies=[Depends(require_same_origin)])
_UNKNOWN_PERSONA = "Unknown Persona in this edition."
_VERIFY_RECIPE = "Strikers recipe could not be verified."
_VERIFY_PLAN = "Strikers route could not be verified."
_BAD_LEVEL = "Current levels cannot be lower than base levels."
_WITNESS_ERRORS = (ValueError, KeyError, TypeError, AttributeError, IndexError, RuntimeError)


def _require(condition: bool) -> None:
    if not condition:
        raise ValueError("Invalid Strikers witness.")


def _row_key(recipe: StrikersRecipe) -> tuple:
    return (recipe.result, tuple((i.name, i.min_level) for i in recipe.ingredients),
            recipe.condition, recipe.source_id)


def _source_ids(data: Snapshot) -> set[str]:
    return {row["id"] for row in data.public["sources"]}


def _requirements(data: Snapshot, engine: StrikersAdapter, target: str) -> StrikersRequirements:
    value = StrikersRequirements.model_validate(engine.requirements(target))
    _require(value.target == target and target in engine.by_name)
    sources = _source_ids(data)
    condition = engine.by_name[target].get("condition") or None
    seen = set()
    for recipe in value.recipes:
        names = {i.name for i in recipe.ingredients}
        _require(recipe.result == target and recipe.condition == condition and recipe.source_id in sources)
        _require(len(names) == len(recipe.ingredients)
                 and target not in names and names <= engine.by_name.keys())
        _require(all(i.min_level >= engine.by_name[i.name]["level"] for i in recipe.ingredients))
        key = frozenset(names)
        _require(key not in seen)
        seen.add(key)
    return value


def _validate_reported(engine: StrikersAdapter, levels: dict[str, int | None]) -> None:
    if not levels.keys() <= engine.by_name.keys():
        raise HTTPException(422, _UNKNOWN_PERSONA)
    if any(level is not None and level < engine.by_name[name]["level"] for name, level in levels.items()):
        raise HTTPException(422, _BAD_LEVEL)


@router.get("/{game}/strikers-recipes", response_model=StrikersRequirements)
def strikers_recipes(data: Dataset, target: Annotated[str, Query(min_length=1, max_length=120)]) -> StrikersRequirements:
    engine = require_strikers(data)
    if target not in engine.by_name:
        raise HTTPException(404, "Persona not found in this edition.")
    try:
        return _requirements(data, engine, target)
    except _WITNESS_ERRORS:
        raise HTTPException(500, _VERIFY_RECIPE) from None


def verify_matches(data: Snapshot, engine: StrikersAdapter, goal: StrikersMatchGoal,
                   raw: dict) -> StrikersMatch:
    """Compare every matched target and exact level deficit, not first-match."""
    value = StrikersMatch.model_validate(raw)
    actual = dict(zip(goal.ingredients, goal.current_levels or [None] * len(goal.ingredients), strict=True))
    names = set(actual)
    targets = (goal.target,) if goal.target is not None else sorted(engine.by_name)
    expected = {
        _row_key(recipe)
        for target in targets
        for recipe in _requirements(data, engine, target).recipes
        if {i.name for i in recipe.ingredients} == names
    }
    received = set()
    for match in value.recipes:
        key = _row_key(match.recipe)
        _require(key in expected and key not in received)
        received.add(key)
        _require(len(match.checks) == len(match.recipe.ingredients))
        for requirement, check in zip(match.recipe.ingredients, match.checks, strict=True):
            current = actual[requirement.name]
            _require(check.name == requirement.name and check.min_level == requirement.min_level
                     and check.current_level == current
                     and check.missing_levels == (None if current is None else max(0, requirement.min_level - current)))
        status = ("missing" if any((check.missing_levels or 0) > 0 for check in match.checks)
                  else "unknown" if any(check.current_level is None for check in match.checks)
                  else "met")
        _require(match.level_status == status)
    _require(received == expected and value.status == ("matches" if expected else "no_verified_recipe"))
    return value


@router.post("/{game}/strikers-fuse", response_model=StrikersMatch)
def strikers_fuse(data: Dataset, goal: StrikersMatchGoal) -> StrikersMatch:
    engine = require_strikers(data)
    actual = dict(zip(goal.ingredients, goal.current_levels or [None] * len(goal.ingredients), strict=True))
    _validate_reported(engine, actual)
    if goal.target is not None and goal.target not in engine.by_name:
        raise HTTPException(422, _UNKNOWN_PERSONA)
    try:
        raw = engine.match(tuple(goal.ingredients),
                           tuple(goal.current_levels) if goal.current_levels is not None else None,
                           goal.target)
        return verify_matches(data, engine, goal, raw)
    except _WITNESS_ERRORS:
        raise HTTPException(500, _VERIFY_RECIPE) from None


def verify_plan(data: Snapshot, engine: StrikersAdapter, goal: StrikersPlanGoal, raw: dict) -> StrikersPlan:
    """Check actual postorder occurrences, each fixed recipe and its training gate."""
    value = StrikersPlan.model_validate(raw)
    owned = {row.name: row.current_level for row in goal.owned}
    _require(value.target == goal.target and value.mode == goal.mode)
    if value.status in {"no_verified_route", "incomplete"}:
        _require(not value.nodes and value.root_id is None and not value.missing and value.operations == 0
                 and value.reason is not None and goal.target not in owned)
        if value.status == "incomplete":
            _require(value.reason == "search_limit")
        else:
            _require(value.reason in {"source_limited", "progression_restricted"}
                     and (value.reason != "progression_restricted" or goal.mode == "progression"))
        return value

    _require(value.reason is None and bool(value.nodes) and value.root_id == len(value.nodes))
    nodes = {}
    consumed = {}
    missing = []
    operations = 0
    sources = _source_ids(data)
    known_recipes = {}
    for position, node in enumerate(value.nodes, start=1):
        _require(node.id == position and node.persona in engine.by_name)
        base = engine.by_name[node.persona]["level"]
        _require(node.base_level == base and node.required_level >= base
                 and node.training_from_base == max(0, node.required_level - base))
        if node.origin == "owned":
            _require(node.persona in owned and node.current_level == owned[node.persona])
        else:
            _require(node.persona not in owned and node.current_level is None)
        _require(node.training_levels == (None if node.current_level is None
                                          else max(0, node.required_level - node.current_level)))

        if node.origin == "fusion":
            _require(node.area is None and node.recipe is not None and len(node.ingredients) >= 2
                     and len(node.ingredients) == len(set(node.ingredients))
                     and all(child in nodes for child in node.ingredients))
            recipe = node.recipe
            if node.persona not in known_recipes:
                known_recipes[node.persona] = {_row_key(row) for row in _requirements(data, engine, node.persona).recipes}
            _require(_row_key(recipe) in known_recipes[node.persona]
                     and len(recipe.ingredients) == len(node.ingredients))
            for requirement, child_id in zip(recipe.ingredients, node.ingredients, strict=True):
                child = nodes[child_id]
                _require(child.persona == requirement.name and child.required_level == requirement.min_level)
                consumed[child_id] += 1
                _require(consumed[child_id] == 1)
                if goal.mode == "progression" and child.origin != "owned":
                    _require(child.required_level < node.base_level)
            operations += 1
        else:
            _require(node.recipe is None and not node.ingredients)
            if node.origin == "acquire":
                acquisition = engine.acquisitions.get(node.persona)
                _require(acquisition is not None and acquisition["source_id"] in sources
                         and node.area == acquisition["area"] and bool(node.area))
                missing.append(node.id)
            else:
                _require(node.area is None)
        nodes[node.id] = node
        consumed[node.id] = 0

    root = nodes[value.root_id]
    _require(root.persona == goal.target and root.required_level == root.base_level
             and value.operations == operations and value.missing == missing
             and all(count == (0 if id_ == value.root_id else 1) for id_, count in consumed.items()))
    if value.status == "already_owned":
        _require(root.origin == "owned" and len(nodes) == 1 and not missing and operations == 0)
    else:
        _require(root.origin == "fusion" and operations > 0 and goal.target not in owned)

    # Repeated species in independent sibling occurrences are legal;
    # repetition within one ancestor path is a circular acquisition plan.
    stack = [(root.id, frozenset())]
    visited = set()
    while stack:
        node_id, lineage = stack.pop()
        node = nodes[node_id]
        _require(node_id not in visited and node.persona not in lineage)
        visited.add(node_id)
        stack.extend((child, lineage | {node.persona}) for child in node.ingredients)
    _require(visited == nodes.keys())
    return value


@router.post("/{game}/strikers-plan", response_model=StrikersPlan)
def strikers_plan(data: Dataset, goal: StrikersPlanGoal) -> StrikersPlan:
    engine = require_strikers(data)
    owned = {row.name: row.current_level for row in goal.owned}
    _validate_reported(engine, owned)
    if goal.target not in engine.by_name:
        raise HTTPException(422, _UNKNOWN_PERSONA)
    try:
        return verify_plan(data, engine, goal, engine.plan(goal.target, owned, mode=goal.mode))
    except _WITNESS_ERRORS:
        raise HTTPException(500, _VERIFY_PLAN) from None
