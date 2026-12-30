"""Stateful original SMT IV HTTP contract. No generic Persona fusion fallback."""
from threading import BoundedSemaphore
from typing import Annotated,Literal
from fastapi import APIRouter,Depends,HTTPException,Query,Response
from pydantic import Field,StrictBool,model_validator
from sqlalchemy.orm import Session

from .catalog import snapshot
from .db import get_db
from .fusion_smt4 import SMT4Fusion
from .schemas import Input,Label
from .security import require_same_origin

router=APIRouter(prefix="/games/smt4/advanced",tags=["games"],dependencies=[Depends(require_same_origin)])
Db=Annotated[Session,Depends(get_db)]
Level=Annotated[int,Field(ge=1,le=99,strict=True)]
Slots=Annotated[int,Field(ge=4,le=8,strict=True)]
Booster=Annotated[int,Field(ge=0,le=15,strict=True)]
Names=Annotated[list[Label],Field(max_length=426)]
Skills=Annotated[list[Label],Field(max_length=8)]
Mode=Literal["ordinary","special"]
RouteMode=Literal["classic","progression"]
_slots=BoundedSemaphore(2)

class FusionState(Input):
    protagonist_level:Level|None=None
    fusion_booster:Booster|None=0
    new_game_plus:StrictBool=False
    unlimited_fusion:StrictBool=False
    skill_slots:Slots=4
    unlocked:Names|None=None
    dlc_enabled:Names|None=None

    @model_validator(mode="after")
    def check_state(self):
        for names in (self.unlocked,self.dlc_enabled):
            if names is not None and len(set(names))!=len(names):raise ValueError("Duplicate demon status")
        if self.fusion_booster not in {None,0,1,2,4,6,9,12,15}:raise ValueError("Invalid Fusion Booster")
        if self.unlimited_fusion and not self.new_game_plus:raise ValueError("Unlimited Fusion Booster requires New Game+")
        return self

class FuseGoal(Input):
    ingredients:Annotated[list[Label],Field(min_length=2,max_length=4)]
    state:FusionState=Field(default_factory=FusionState)
    mode:Mode="ordinary"
    @model_validator(mode="after")
    def check_arity(self):
        if len(set(self.ingredients))!=len(self.ingredients)or self.mode=="ordinary"and len(self.ingredients)!=2:raise ValueError("Invalid fusion ingredients")
        return self

class ReverseGoal(Input):
    target:Label
    state:FusionState=Field(default_factory=FusionState)
    offset:Annotated[int,Field(ge=0,le=1_000_000,strict=True)]=0
    limit:Annotated[int,Field(ge=1,le=100,strict=True)]=50
    mode:RouteMode|None=None
    route_mode:RouteMode|None=None
    lineage:Names|None=None
    owned:Names=Field(default_factory=list)
    include_blocked:StrictBool=False

class PlanGoal(Input):
    target:Label
    state:FusionState=Field(default_factory=FusionState)
    owned:Names=Field(default_factory=list)
    mode:RouteMode="progression"

class Donor(Input):
    name:Label
    level:Level|None=None
    skills:Skills|None=None
    @model_validator(mode="after")
    def distinct_skills(self):
        if self.skills is not None and len(set(self.skills))!=len(self.skills):raise ValueError("Duplicate skills")
        return self

class InheritanceGoal(Input):
    ingredients:Annotated[list[Donor],Field(min_length=2,max_length=4)]
    target:Label
    state:FusionState=Field(default_factory=FusionState)
    mode:Mode="ordinary"
    selected:Skills=Field(default_factory=list)

class BuildGoal(Input):
    target:Label
    skills:Annotated[list[Label],Field(min_length=1,max_length=8)]
    state:FusionState=Field(default_factory=FusionState)
    owned:Annotated[list[Donor],Field(max_length=426)]=Field(default_factory=list)
    mode:RouteMode="progression"

class EvolutionGoal(Input):
    name:Label
    level:Level
    state:FusionState=Field(default_factory=FusionState)
    skills:Skills|None=None
    level_up_confirmed:StrictBool|None=None
    already_owned:StrictBool|None=None

class WhisperGoal(Input):
    name:Label
    level:Level
    skills:Skills|None=None
    whispered:StrictBool=False
    flynn_skills:Skills=Field(default_factory=list)
    event_ready:StrictBool|None=None
    state:FusionState|None=None

def _engine(db):
    data=snapshot("smt4",db)
    if not isinstance(data.fusion,SMT4Fusion) or data.public.get("metadata",{}).get("smt4_advanced")!="stateful_v1":
        raise HTTPException(404,"This edition has no published original SMT IV dataset yet.")
    return data.fusion

def _bounded(callback,response):
    response.headers["Cache-Control"]="no-store"
    if not _slots.acquire(blocking=False):
        raise HTTPException(503,"SMT IV calculator is busy. Try again shortly.",headers={"Retry-After":"2"})
    try:
        try:return callback()
        except ValueError:raise HTTPException(422,"Invalid original SMT IV request data.") from None
    finally:
        _slots.release()

@router.post("/fuse")
def fuse(goal:FuseGoal,db:Db,response:Response):
    engine=_engine(db)
    return _bounded(lambda:engine.calculate(goal.ingredients,goal.state.model_dump(),goal.mode),response)

@router.post("/recipes")
def recipes(goal:ReverseGoal,db:Db,response:Response):
    engine=_engine(db)
    return _bounded(lambda:engine.reverse(goal.target,goal.state.model_dump(),goal.offset,goal.limit,
        mode=goal.mode,route_mode=goal.route_mode,lineage=goal.lineage,owned=goal.owned,include_blocked=goal.include_blocked),response)

@router.post("/plan")
def plan(goal:PlanGoal,db:Db,response:Response):
    engine=_engine(db)
    return _bounded(lambda:engine.plan(goal.target,goal.state.model_dump(),goal.owned,goal.mode),response)

@router.post("/inheritance")
def inheritance(goal:InheritanceGoal,db:Db,response:Response):
    engine=_engine(db)
    return _bounded(lambda:engine.inheritance([d.model_dump()for d in goal.ingredients],goal.target,
        goal.state.model_dump(),goal.mode,goal.selected),response)

@router.post("/plan-build")
def plan_build(goal:BuildGoal,db:Db,response:Response):
    engine=_engine(db)
    return _bounded(lambda:engine.plan_build(goal.target,goal.skills,goal.state.model_dump(),
        [d.model_dump()for d in goal.owned],goal.mode),response)

@router.post("/evolution")
def evolution(goal:EvolutionGoal,db:Db,response:Response):
    engine=_engine(db)
    return _bounded(lambda:engine.evolution(goal.name,goal.level,goal.state.model_dump(),goal.skills,
        goal.level_up_confirmed,goal.already_owned),response)

@router.post("/whisper")
def whisper(goal:WhisperGoal,db:Db,response:Response):
    engine=_engine(db)
    return _bounded(lambda:engine.whisper(goal.name,goal.level,goal.skills,goal.whispered,goal.flynn_skills,
        goal.event_ready,goal.state.model_dump()if goal.state else {"skill_slots":8}),response)

@router.get("/requirements")
def requirements(target:Annotated[Label,Query()],db:Db,response:Response):
    engine=_engine(db)
    response.headers["Cache-Control"]="no-store"
    row=engine.by_name.get(target)
    if row is None:raise HTTPException(422,"Unknown original SMT IV demon.")
    rule=engine.unlocks.get(target)
    return dict(target=target,name=target,acquisition=row["smt4"]["acquisition"],base_level=row["level"],
        dlc=row["dlc"],unlock=rule,unlock_category=row["smt4"]["unlock_category"],
        conditions=list(filter(None,[row["condition"]])),fixed_recipe=list(engine.special_by_target.get(target,())),
        evolution=row["smt4"]["evolution"],
        evolution_origins=[dict(name=n,**r)for n,r in engine.rules["evolutions"].items() if r["result"]==target],
        source_ids=list(dict.fromkeys([row["source_id"],*row["condition_source_ids"],"smt4-evolution"])),
        assumptions=["explicit_fusion_unlock_state_required","random_acquisitions_not_deterministic"])

@router.get("/skill-options")
def skill_options(target:Annotated[Label,Query()],db:Db,response:Response):
    engine=_engine(db)
    response.headers["Cache-Control"]="no-store"
    row=engine.by_name.get(target)
    if row is None:raise HTTPException(422,"Unknown original SMT IV demon.")
    native=[{"skill":n,"level":l} for n,l in row["skills"].items()]
    donors={}
    for n,r in engine.by_name.items():
        for sk,lv in r["skills"].items():
            if engine.skills[sk]["smt4"]["demon_inheritable"]:
                donors.setdefault(sk,[]).append({"name":n,"level":lv or r["level"]})
    return dict(target=target,native=sorted(native,key=lambda x:(x["level"],x["skill"])),
        possible=[dict(skill=k,donors=sorted(v,key=lambda x:(x["level"],x["name"])))for k,v in sorted(donors.items()) if k not in row["skills"]],
        source_ids=["smt4-whisper","smt4-ore-skills","smt4-roster"],
        assumptions=["native_donors_reference_only_state_and_exact_skill_route_require_validation"])
