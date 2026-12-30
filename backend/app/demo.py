"""A small synthetic developer example, explicitly not a game or game dataset.

This stateless API exercises the same pure Recipe and optimization code as
the compendium without registering, seeding or impersonating any edition.
It contains no source snapshots or game-specific names, rules or statistics.
"""
from collections import defaultdict
from copy import deepcopy
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field

from .fusion import Plan, PlanMode, Recipe, optimize_plan
from .schemas import Input, Label
from .security import require_same_origin


router = APIRouter(prefix="/demo", tags=["synthetic developer demo"],
                   dependencies=[Depends(require_same_origin)])

DESCRIPTION = "Synthetic developer example. These invented cards, recipes and values are not data from any game."
DEFAULT_TARGET = "Lumen Bloom"

# Entirely invented fixture. Its topology demonstrates direct, alternative,
# multi-step, higher-level and cyclic recipes. It is never a seed snapshot.
_ENTITIES = {
    "Copper Seed": {"name": "Copper Seed", "level": 1, "stats": [1, 1, 2, 1, 1], "special": False},
    "Glass Reed": {"name": "Glass Reed", "level": 2, "stats": [1, 2, 1, 1, 1], "special": False},
    "Amber Twig": {"name": "Amber Twig", "level": 3, "stats": [2, 2, 1, 2, 1], "special": False},
    "Clock Bud": {"name": "Clock Bud", "level": 5, "stats": [3, 2, 2, 2, 2], "special": True},
    "Lumen Bloom": {"name": "Lumen Bloom", "level": 8, "stats": [4, 4, 3, 3, 2], "special": True},
    "Silver Thorn": {"name": "Silver Thorn", "level": 12, "stats": [6, 4, 5, 3, 3], "special": False},
}
_RECIPES = (
    Recipe("Clock Bud", ("Copper Seed", "Glass Reed"), "normal", "Synthetic combination"),
    Recipe("Lumen Bloom", ("Amber Twig", "Clock Bud"), "normal", "Synthetic combination"),
    Recipe("Lumen Bloom", ("Glass Reed", "Silver Thorn"), "normal", "Synthetic higher-level alternative"),
    Recipe("Glass Reed", ("Copper Seed", "Lumen Bloom"), "normal", "Synthetic cyclic alternative"),
)
_DIRECT = {frozenset(r.ingredients): r for r in _RECIPES}
_REVERSE = {name: [] for name in _ENTITIES}
_CONSUMERS = defaultdict(list)
for _recipe in _RECIPES:
    _REVERSE[_recipe.result].append(_recipe)
    for _name in _recipe.ingredients:
        _CONSUMERS[_name].append(_recipe)


class DemoCombination(Input):
    ingredients: list[Label] = Field(min_length=2, max_length=2)


class DemoGoal(Input):
    target: Label
    owned: list[Label] = Field(default_factory=list, max_length=len(_ENTITIES))
    mode: PlanMode = "progression"


@router.get("")
def demo_catalog() -> dict:
    return {"synthetic": True, "description": DESCRIPTION,
            "default_target": DEFAULT_TARGET, "entities": deepcopy(list(_ENTITIES.values())),
            "recipes": list(_RECIPES)}


@router.post("/fuse")
def demo_fuse(body: DemoCombination) -> Recipe:
    items = frozenset(body.ingredients)
    if len(items) != 2 or not items <= _ENTITIES.keys():
        raise HTTPException(422, "Choose two distinct synthetic entities.")
    result = _DIRECT.get(items)
    if result is None:
        raise HTTPException(422, "No synthetic recipe for these materials.")
    return result


@router.post("/optimize")
def demo_optimize(body: DemoGoal) -> Plan:
    owned = set(body.owned)
    if (body.target not in _ENTITIES or not owned <= _ENTITIES.keys()
            or len(owned) != len(body.owned)):
        raise HTTPException(422, "Unknown or duplicate synthetic entity.")
    try:
        # The same pure optimization routine used by the real engines, with
        # only invented input values. No game-specific adapter is substituted.
        return optimize_plan(_ENTITIES, _REVERSE, _CONSUMERS, body.target, owned, body.mode)
    except ValueError as exc:
        # The pure planner produces a fixed, non-user-derived error string.
        raise HTTPException(422, str(exc)) from None
