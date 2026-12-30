"""Strict stateful SMT IV Apocalypse HTTP entrypoints. No generic Persona routes."""
from threading import BoundedSemaphore
from typing import Annotated,Literal
from fastapi import APIRouter,Depends,HTTPException,Query,Response
from pydantic import Field,StrictBool,field_validator,model_validator
from sqlalchemy.orm import Session
from .catalog import snapshot
from .db import get_db
from .fusion_smt4a import SMT4AFusion, BOOSTERS
from .schemas import Input,Label
from .security import require_same_origin

router=APIRouter(prefix='/games/smt4a/advanced',tags=['games'],dependencies=[Depends(require_same_origin)])
Db=Annotated[Session,Depends(get_db)]
Level=Annotated[int,Field(ge=1,le=999,strict=True)]
Slots=Annotated[int,Field(ge=4,le=8,strict=True)]
Names=Annotated[list[Label],Field(max_length=413)]
SkillNames=Annotated[list[Label],Field(max_length=8)]
Ingredients=Annotated[list[Label],Field(min_length=2,max_length=4)]
Mode=Literal['ordinary','special']
Policy=Literal['classic','progression']
_slots=BoundedSemaphore(2)

class State(Input):
    protagonist_level:Level|None=None
    fusion_booster:Annotated[int,Field(ge=0,le=15,strict=True)]|None=None
    unlimited_fusion:StrictBool=False
    new_game_plus:StrictBool=False
    unlocked:Names|None=None
    dlc_enabled:Annotated[list[Label],Field(max_length=2)]|None=None
    skill_slots:Slots|None=None

    @field_validator('fusion_booster')
    @classmethod
    def known_booster(cls,value):
        if value is not None and value not in BOOSTERS:raise ValueError('Unsupported Fusion Booster allowance.')
        return value

    @model_validator(mode='after')
    def distinct_names(self):
        for names in (self.unlocked,self.dlc_enabled):
            if names is not None and len(names)!=len(set(names)):raise ValueError('Duplicate game state labels.')
        return self

class Stateful(Input):
    state:State=Field(default_factory=State)

class FusionGoal(Stateful):
    ingredients:Ingredients
    mode:Mode='ordinary'
    @model_validator(mode='after')
    def distinct(self):
        if len(set(self.ingredients))!=len(self.ingredients):raise ValueError('Choose distinct material species.')
        return self

class ReverseGoal(Stateful):
    target:Label
    offset:Annotated[int,Field(ge=0,le=1000000,strict=True)]=0
    limit:Annotated[int,Field(ge=1,le=100,strict=True)]=50
    owned:Names=Field(default_factory=list)
    lineage:Names|None=None
    mode:Policy|None=None
    include_blocked:StrictBool=False
    @model_validator(mode='after')
    def distinct(self):
        for values in (self.owned,self.lineage):
            if values is not None and len(values)!=len(set(values)):raise ValueError('Duplicate tree labels.')
        return self

class PlanGoal(Stateful):
    target:Label
    owned:Names=Field(default_factory=list)
    mode:Policy='progression'
    @field_validator('owned')
    @classmethod
    def distinct(cls,value):
        if len(set(value))!=len(value):raise ValueError('Duplicate owned species.')
        return value

class Demon(Input):
    name:Label
    level:Level|None=None
    skills:SkillNames|None=None
    @field_validator('skills')
    @classmethod
    def distinct(cls,value):
        if value is not None and len(set(value))!=len(value):raise ValueError('Duplicate skills.')
        return value

class InheritanceGoal(Stateful):
    ingredients:Annotated[list[Demon],Field(min_length=2,max_length=4)]
    mode:Mode='ordinary'
    desired_skills:SkillNames=Field(default_factory=list)
    @model_validator(mode='after')
    def distinct(self):
        if len(set(d.name for d in self.ingredients))!=len(self.ingredients) or len(set(self.desired_skills))!=len(self.desired_skills):raise ValueError('Duplicate material or skill labels.')
        return self

class BuildGoal(Stateful):
    target:Label
    skills:Annotated[list[Label],Field(min_length=1,max_length=8)]
    owned:Annotated[list[Demon],Field(max_length=100)]=Field(default_factory=list)
    mode:Policy='progression'
    @field_validator('skills')
    @classmethod
    def distinct(cls,value):
        if len(set(value))!=len(value):raise ValueError('Duplicate build skills.')
        return value

class EvolutionGoal(Stateful):
    demon:Demon
    event_ready:StrictBool|None=None
    result_owned:StrictBool|None=None

class WhisperGoal(Stateful):
    demon:Demon
    protagonist_skills:SkillNames=Field(default_factory=list)
    protagonist_skill_slots:Slots=4
    awakening:StrictBool=False
    desired_skills:SkillNames=Field(default_factory=list)
    event_ready:StrictBool|None=None
    @model_validator(mode='after')
    def distinct(self):
        if len(set(self.protagonist_skills))!=len(self.protagonist_skills) or len(set(self.desired_skills))!=len(self.desired_skills):raise ValueError('Duplicate protagonist skill labels.')
        return self

def _engine(db):
    data=snapshot('smt4a',db)
    if not isinstance(data.fusion,SMT4AFusion):raise HTTPException(404,'Apocalypse dataset unavailable.')
    return data.fusion

def _run(response,fn):
    response.headers['Cache-Control']='no-store'
    if not _slots.acquire(blocking=False):raise HTTPException(429,'Calculator is busy; retry shortly.')
    try:
        return fn()
    except (ValueError,TypeError,KeyError) as e:
        raise HTTPException(422,'Invalid Apocalypse calculation input.') from e
    finally:_slots.release()

@router.post('/fuse')
def fuse(goal:FusionGoal,db:Db,response:Response):
    e=_engine(db);return _run(response,lambda:e.match(goal.ingredients,goal.state.model_dump(),goal.mode))

@router.post('/recipes')
def recipes(goal:ReverseGoal,db:Db,response:Response):
    e=_engine(db);return _run(response,lambda:e.recipe_page_state(goal.target,goal.state.model_dump(),goal.offset,goal.limit,owned=goal.owned,lineage=goal.lineage or (),route_mode=goal.mode,include_blocked=goal.include_blocked))

@router.post('/plan')
def plan(goal:PlanGoal,db:Db,response:Response):
    e=_engine(db);return _run(response,lambda:e.plan(goal.target,goal.state.model_dump(),goal.owned,goal.mode))

@router.get('/requirements')
def requirements(target:Annotated[Label,Query()],db:Db,response:Response):
    e=_engine(db);return _run(response,lambda:e.requirements(target))

@router.get('/skill-options')
def skill_options(target:Annotated[Label,Query()],db:Db,response:Response):
    e=_engine(db)
    def get():
        row=e.by_name[target];native=[dict(skill=s,level=l) for s,l in row['skills'].items()]
        possible=[dict(skill=s,donors=[dict(name=n,level=v['skills'][s]) for n,v in sorted(e.by_name.items()) if s in v['skills']]) for s in sorted(e.transferable-set(row['skills']))]
        return dict(target=target,native=native,possible=possible,source_ids=['smt4a-inheritance'])
    return _run(response,get)

@router.post('/inheritance')
def inheritance(goal:InheritanceGoal,db:Db,response:Response):
    e=_engine(db);return _run(response,lambda:e.inheritance([d.model_dump() for d in goal.ingredients],goal.state.model_dump(),goal.mode,goal.desired_skills))

@router.post('/plan-build')
def build(goal:BuildGoal,db:Db,response:Response):
    e=_engine(db);return _run(response,lambda:e.plan_build(goal.target,goal.skills,goal.state.model_dump(),[d.model_dump() for d in goal.owned],goal.mode))

@router.post('/evolution')
def evolution(goal:EvolutionGoal,db:Db,response:Response):
    e=_engine(db);return _run(response,lambda:e.evolution(goal.demon.model_dump(),goal.state.model_dump(),goal.event_ready,goal.result_owned))

@router.post('/whisper')
def whisper(goal:WhisperGoal,db:Db,response:Response):
    e=_engine(db);return _run(response,lambda:e.whisper(goal.demon.model_dump(),goal.state.model_dump(),goal.protagonist_skills,goal.protagonist_skill_slots,goal.awakening,goal.desired_skills,goal.event_ready))
