"""Stateful Nocturne calculations. The historical base fusion API remains distinct."""
from threading import BoundedSemaphore
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import Field, StrictBool, model_validator
from sqlalchemy.orm import Session

from .catalog import snapshot
from .db import get_db
from .fusion_smt3 import NocturneFusion
from .schemas import Input, Label
from .security import require_same_origin

router = APIRouter(prefix="/games/smt3/advanced", tags=["games"], dependencies=[Depends(require_same_origin)])
Db = Annotated[Session, Depends(get_db)]
Level = Annotated[int, Field(ge=1, le=255, strict=True)]
SkillLevel = Annotated[int, Field(ge=1, le=99, strict=True)]
Phase = Annotated[int, Field(ge=0, le=8, strict=True)]
Count = Annotated[int, Field(ge=0, le=999, strict=True)]
XP = Annotated[int, Field(ge=0, le=2_147_483_647, strict=True)]
Stat = Annotated[int, Field(ge=1, le=40, strict=True)]
StatDelta = Annotated[int, Field(ge=0, le=40, strict=True)]
StatVector = Annotated[list[Stat], Field(min_length=5, max_length=5)]
DeltaVector = Annotated[list[StatDelta], Field(min_length=5, max_length=5)]
Names = Annotated[list[Label], Field(max_length=183)]
_slots = BoundedSemaphore(2)


class NocturneState(Input):
    cursed: StrictBool = False
    phase: Phase = 0
    deathstones: Count = 0
    defeated: Names | None = None
    unlocked: Names | None = None
    protagonist_level: Level | None = None
    sacrifice_unlocked: StrictBool | None = None
    new_game_plus: StrictBool = False

    @model_validator(mode="after")
    def distinct_names(self):
        for names in (self.defeated, self.unlocked):
            if names is not None and len(set(names)) != len(names):
                raise ValueError("Duplicate demon status.")
        return self

    def params(self):
        return dict(cursed=self.cursed, phase=self.phase, deathstones=self.deathstones,
                    defeated=None if self.defeated is None else set(self.defeated),
                    unlocked=None if self.unlocked is None else set(self.unlocked),
                    protagonist_level=self.protagonist_level, sacrifice_unlocked=self.sacrifice_unlocked, new_game_plus=self.new_game_plus)


class FusionGoal(NocturneState):
    ingredients: Annotated[list[Label], Field(min_length=2, max_length=2)]
    sacrifice: Label | None = None
    material_levels: Annotated[list[Level | None], Field(min_length=2, max_length=3)] | None = None
    sacrifice_xp: XP | None = None

    @model_validator(mode="after")
    def distinct_materials(self):
        if len(set(self.ingredients)) != 2 or self.sacrifice in self.ingredients:
            raise ValueError("Choose distinct demons.")
        if self.sacrifice is None and self.sacrifice_xp is not None:
            raise ValueError("Sacrifice experience requires a sacrifice.")
        if self.material_levels is not None and len(self.material_levels) != (3 if self.sacrifice else 2):
            raise ValueError("Material levels must match all inputs.")
        return self


class ReverseGoal(NocturneState):
    target: Label
    include_sacrifice: StrictBool = True
    preferred: StrictBool = False
    offset: Annotated[int, Field(ge=0, le=1_000_000, strict=True)] = 0
    limit: Annotated[int, Field(ge=1, le=100, strict=True)] = 50
    # A branch policy applied server-side to every unowned ingredient.
    mode: Literal["classic", "progression"] = "classic"
    owned: Names = Field(default_factory=list)
    lineage: Names = Field(default_factory=list)

    @model_validator(mode="after")
    def valid_lineage(self):
        if len(set(self.owned)) != len(self.owned) or len(set(self.lineage)) != len(self.lineage):
            raise ValueError("Duplicate route labels.")
        if self.lineage and self.lineage[-1] != self.target:
            raise ValueError("Invalid route lineage.")
        return self


class EvolutionGoal(Input):
    origin: Label
    current_level: Level
    protagonist_level: Level | None = None
    unlocked: Names | None = None
    level_up_confirmed: StrictBool | None = None
    already_owned: StrictBool | None = None


class MitamaGoal(Input):
    target: Label
    mitama: Label
    current_stats: StatVector
    accumulated_growth: DeltaVector | None = None
    incense: DeltaVector | None = None
    natural_stats: StatVector | None = None
    initial_stats: StatVector | None = None
    current_level: Level | None = None
    protagonist_level: Level | None = None


class Donor(Input):
    name: Label
    level: SkillLevel | None = None
    skills: Annotated[list[Label], Field(max_length=8)] | None = None
    variant: Label | None = None
    variant_available: StrictBool | None = None

    @model_validator(mode="after")
    def distinct(self):
        if self.skills is not None and len(set(self.skills)) != len(self.skills):
            raise ValueError("Duplicate skill.")
        return self


class InheritanceGoal(Input):
    result: Label
    donors: Annotated[list[Donor], Field(min_length=2, max_length=2)]
    wanted: Annotated[list[Label], Field(max_length=8)] = Field(default_factory=list)
    version: Literal["hd", "hd_prepatch", "ps2"] = "hd"
    mode: Literal["fusion", "conditional", "mitama"] = "fusion"
    sacrifice: Donor | None = None
    result_level: SkillLevel | None = None
    state: NocturneState | None = None
    sacrifice_xp: XP | None = None

    @model_validator(mode="after")
    def check_modes(self):
        names = [d.name for d in self.donors]
        if len(set(names)) != 2 or self.sacrifice is not None and self.sacrifice.name in names:
            raise ValueError("Choose distinct demons.")
        if len(set(self.wanted)) != len(self.wanted):
            raise ValueError("Duplicate wanted skill.")
        if self.mode == "conditional" and self.state is None:
            raise ValueError("Conditional calculation requires explicit state.")
        if self.mode != "conditional" and (self.sacrifice is not None or self.state is not None or self.sacrifice_xp is not None):
            raise ValueError("Only conditional fusion accepts additional state.")
        if self.sacrifice is None and self.sacrifice_xp is not None:
            raise ValueError("Experience requires a sacrifice.")
        return self


class ConditionalBuildGoal(InheritanceGoal):
    policy: Literal["classic","progression"] = "classic"
    max_steps: Annotated[int, Field(ge=0, le=6, strict=True)] = 4

    @model_validator(mode="after")
    def check_conditional_plan(self):
        if self.mode != "conditional" or not self.wanted:
            raise ValueError("Select an explicit conditional recipe and desired skills.")
        return self


class BuildGoal(Input):
    result: Label
    wanted: Annotated[list[Label], Field(min_length=1, max_length=8)]
    owned: Annotated[list[Donor], Field(max_length=183)] = Field(default_factory=list)
    version: Literal["hd", "hd_prepatch", "ps2"] = "hd"
    max_steps: Annotated[int, Field(ge=0, le=8, strict=True)] = 4
    policy: Literal["classic","progression"] = "classic"

    @model_validator(mode="after")
    def check_wanted(self):
        if len(set(self.wanted)) != len(self.wanted) or len({d.name for d in self.owned}) != len(self.owned):
            raise ValueError("Duplicate skills or donors.")
        return self


def _context(db):
    data = snapshot("smt3", db)
    engine = data.fusion
    if not isinstance(engine, NocturneFusion) or data.public.get("metadata", {}).get("smt3_advanced") != "stateful_v1":
        raise HTTPException(404, "This edition has no published advanced dataset yet.")
    return data, engine


def _known(engine, names):
    if any(n not in engine.by_name for n in names if n is not None):
        raise HTTPException(422, "Unknown demon in this edition.")


def _known_state(engine, goal):
    _known(engine, [*(goal.unlocked or []), *(goal.defeated or [])])
    if any(engine.by_name[name]["arcana"] != "Fiend" for name in goal.defeated or []):
        raise HTTPException(422, "Invalid request data.")


def _conditional(engine):
    return engine.conditional


def _evolution(engine):
    return engine.evolution_mitama


def _inheritance(data, engine):
    return engine.inheritance_advanced


def _bounded(callback, response):
    response.headers["Cache-Control"] = "no-store"
    if not _slots.acquire(blocking=False):
        raise HTTPException(503, "Build planner is busy. Try again shortly.", headers={"Retry-After":"2"})
    try:
        try:
            result = callback()
            if not isinstance(result, dict):
                raise ValueError("Invalid result.")
            return result
        except ValueError:
            raise HTTPException(422, "Invalid request data.") from None
    finally:
        _slots.release()


@router.post("/fuse")
def advanced_fuse(goal: FusionGoal, db: Db, response: Response):
    data, engine = _context(db)
    _known(engine, [*goal.ingredients, goal.sacrifice])
    _known_state(engine, goal)
    return _bounded(lambda: _conditional(engine).calculate(
        tuple(goal.ingredients), **goal.params(), sacrifice=goal.sacrifice,
        material_levels=tuple(goal.material_levels) if goal.material_levels is not None else None,
        sacrifice_xp=goal.sacrifice_xp), response)


@router.post("/recipes")
def advanced_recipes(goal: ReverseGoal, db: Db, response: Response):
    data, engine = _context(db)
    _known(engine, [goal.target, *goal.owned, *goal.lineage])
    _known_state(engine, goal)
    return _bounded(lambda: _conditional(engine).recipes_for(
        goal.target, **goal.params(), include_sacrifice=goal.include_sacrifice,
        offset=goal.offset, limit=goal.limit, mode=goal.mode,
        owned=set(goal.owned), lineage=tuple(goal.lineage), preferred=goal.preferred), response)


@router.get("/evolution-requirements")
def evolution_requirements(target: Annotated[Label, Query()], db: Db, response: Response):
    _, engine = _context(db)
    _known(engine, [target])
    response.headers["Cache-Control"] = "no-store"
    return _evolution(engine).requirements(target)


@router.post("/evolve")
def evolve(goal: EvolutionGoal, db: Db, response: Response):
    _, engine = _context(db)
    _known(engine, [goal.origin, *(goal.unlocked or [])])
    return _bounded(lambda: _evolution(engine).evolve(
        goal.origin, goal.current_level, goal.protagonist_level,
        unlocked=None if goal.unlocked is None else set(goal.unlocked),
        level_up_confirmed=goal.level_up_confirmed, already_owned=goal.already_owned), response)


@router.post("/enhance")
def enhance(goal: MitamaGoal, db: Db, response: Response):
    _, engine = _context(db)
    _known(engine, [goal.target, goal.mitama])
    return _bounded(lambda: _evolution(engine).enhance(
        goal.target, goal.mitama, goal.current_stats, goal.accumulated_growth, goal.incense,
        natural_stats=goal.natural_stats, initial_stats=goal.initial_stats, current_level=goal.current_level,
        protagonist_level=goal.protagonist_level), response)


@router.get("/skill-options")
def skill_options(target: Annotated[Label, Query()], db: Db, response: Response):
    data, engine = _context(db)
    _known(engine, [target])
    return _bounded(lambda: _inheritance(data, engine).options(target), response)


@router.post("/inheritance")
def inheritance(goal: InheritanceGoal, db: Db, response: Response):
    data, engine = _context(db)
    _known(engine, [goal.result, *(d.name for d in goal.donors),
                    goal.sacrifice.name if goal.sacrifice else None])
    if goal.state is not None:
        _known_state(engine, goal.state)
    known_skills = _inheritance(data, engine).skill_names
    if any(x not in known_skills for x in [*goal.wanted, *(skill for d in goal.donors for skill in d.skills or []),
                                              *((goal.sacrifice.skills or []) if goal.sacrifice else [])]):
        raise HTTPException(422, "Unknown skill in this edition.")

    def run():
        result_level = goal.result_level
        trace = None
        if goal.mode == "conditional":
            trace = _conditional(engine).calculate(tuple(d.name for d in goal.donors), **goal.state.params(),
                sacrifice=goal.sacrifice.name if goal.sacrifice else None,
                material_levels=tuple(d.level for d in goal.donors)+((goal.sacrifice.level,) if goal.sacrifice else ()),
                sacrifice_xp=goal.sacrifice_xp)
            if trace.get("status") != "found" or trace.get("result") != goal.result:
                return {"status":"blocked","result":goal.result,"conditions":["Conditional fusion could not be verified for this target and state."],"fusion":trace}
            if result_level is not None and trace.get("result_level") != result_level:
                return {"status":"blocked","result":goal.result,"conditions":["The declared result level does not match the stateful calculation."],"fusion":trace}
            result_level = trace.get("result_level")
        result = _inheritance(data, engine).analyze(
            goal.result, [d.model_dump() for d in goal.donors], goal.wanted,
            version=goal.version, mode=goal.mode,
            sacrifice=goal.sacrifice.model_dump() if goal.sacrifice else None,
            result_level=result_level)
        if trace is not None:
            result = {**result, "fusion":trace}
            if trace.get("result_level") is None:
                result["result_level"] = None
                result["conditions"] = [*result.get("conditions", []), "Result level after sacrifice is unknown; innate capacity evaluated at the base level."]
        return result

    return _bounded(run, response)


@router.post("/plan-build")
def plan_build(goal: BuildGoal, db: Db, response: Response):
    data, engine = _context(db)
    _known(engine, [goal.result, *(d.name for d in goal.owned)])
    known_skills = _inheritance(data, engine).skill_names
    if any(x not in known_skills for x in [*goal.wanted, *(skill for d in goal.owned for skill in d.skills or [])]):
        raise HTTPException(422, "Unknown skill in this edition.")
    return _bounded(lambda: _inheritance(data, engine).plan(
        goal.result, goal.wanted, owned=[d.model_dump() for d in goal.owned],
        version=goal.version, max_steps=goal.max_steps, policy=goal.policy), response)

@router.post("/plan-conditional-build")
def plan_conditional_build(goal: ConditionalBuildGoal, db: Db, response: Response):
    from .smt3_conditional_build import prepare_selected_fusion
    data, engine = _context(db)
    _known(engine, [goal.result, *(d.name for d in goal.donors), goal.sacrifice.name if goal.sacrifice else None])
    _known_state(engine, goal.state)
    known = _inheritance(data,engine).skill_names
    if any(x not in known for x in [*goal.wanted, *(skill for d in goal.donors for skill in d.skills or []),
                                  *((goal.sacrifice.skills or []) if goal.sacrifice else [])]):
        raise HTTPException(422, "Unknown skill in this edition.")
    return _bounded(lambda: prepare_selected_fusion(engine,goal,max_depth=goal.max_steps),response)
