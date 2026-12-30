"""Original-IV edition-specific regression and HTTP entry point on disposable DB."""
from pathlib import Path
import copy
import json

import pytest

from app.fusion_smt4 import SMT4Fusion
from app.smt4_metadata import validate_smt4_content, validate_smt4_metadata, EXPECTED_METADATA
from app import catalog, security
from app.db import Base, get_db, make_engine
from app.main import app
from app.seed import seed
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

DATA=Path(__file__).resolve().parents[1]/"data"/"smt4.json"
ORIGIN="https://compendium.example"
PATH="/api/games/smt4/advanced"

@pytest.fixture(scope="module")
def data():
    if not DATA.is_file():pytest.skip("Authorized original IV dataset not mounted.")
    return json.loads(DATA.read_text(encoding="utf-8"))

@pytest.fixture(scope="module")
def engine(data):
    validate_smt4_content(data,{x["name"]for x in data["skills"]})
    return SMT4Fusion(data["entities"],data["skills"],data["specials"],{
        k:v for k,v in data["rules"].items()if k!="source_id"})

@pytest.fixture(scope="module")
def unlocked(engine):
    return dict(protagonist_level=99,new_game_plus=True,unlocked=sorted(engine.unlocks),
                dlc_enabled=sorted(engine.dlc),skill_slots=8)

def test_profile_marker_without_data():
    assert validate_smt4_metadata(EXPECTED_METADATA)["max_ingredients"]==4
    with pytest.raises(ValueError):validate_smt4_metadata({**EXPECTED_METADATA,"smt4_advanced":"not-matching"})

def test_exact_snapshot_and_all_source_fixtures(data,engine,unlocked):
    assert len(engine.by_name)==426 and len(engine.skills)==258 and len(engine.specials)==68
    assert len(engine.unlocks)==66 and len(engine.dlc)==11
    assert sum(len(x["skills"])for x in data["entities"])==1498
    assert len(engine.rules["observed_recipes"])==1378
    for fixture in engine.rules["observed_recipes"]:
        out=engine.calculate(fixture["ingredients"],unlocked)
        assert out["status"]=="available" and out["result"]==fixture["result"],(fixture,out)
    for recipe in data["specials"]:
        out=engine.calculate(recipe["ingredients"],unlocked,"special")
        assert out["status"]=="available"and out["result"]==recipe["result"]
    with pytest.raises(ValueError):
        altered=copy.deepcopy(data);altered["entities"][0]["stats"][0]+=1
        validate_smt4_content(altered,{x["name"]for x in altered["skills"]})

def test_special_priority_and_corrections(engine,unlocked):
    materials=["Napaea","Kabuso"]
    assert engine.calculate(materials,unlocked)["status"]=="not_found"
    assert engine.calculate(materials,unlocked,"special")["result"]=="Ame no Uzume"
    assert engine.calculate(["Dominion","Orias","Inferno"],unlocked,"special")["result"]=="Belial"
    assert engine.calculate(["Amaterasu","Hachiman","Oumitsunu","Masakado"],unlocked,"special")["result"]=="Masakado's Shadow"
    assert engine.calculate(["Amaterasu","Hachiman","Oumitsunu"],unlocked,"special")["status"]=="not_found"
    with pytest.raises(ValueError):engine.calculate(["Michael","Michael"],unlocked,"special")

def test_threshold_and_saturation(engine,unlocked):
    assert engine.calculate(["Metatron","Scathach"],unlocked)["result"]=="Hanuman"
    high=engine.calculate(["Metatron","Lakshmi"],unlocked)
    assert high["result"]=="Heimdall"and "highest_rank_saturation"in high["conditions"]
    odd=engine.calculate(["Metatron","Archangel"],unlocked)
    assert odd["threshold"]=={"numerator":103,"denominator":2}and odd["result"]=="Taotie"
    assert engine.calculate(["Metatron","Prometheus"],unlocked)["result"]=="Anat"

def test_element_rank_slide_wrap_and_gates(engine,unlocked):
    assert engine.calculate(["Napaea","Pixie"],unlocked)["result"]=="Aeros"
    a=engine.calculate(["Goblin","Aeros"],unlocked)
    assert a["result"]=="Setanta"and a["skipped"]==["High Pixie"]
    b=engine.calculate(["Setanta","Erthys"],unlocked)
    assert b["result"]=="Goblin"and b["skipped"]==["High Pixie"]
    assert engine.calculate(["Angel","Aeros"],unlocked)["status"]=="not_found"
    assert engine.calculate(["Cherub","Erthys"],unlocked)["wrap"] is True
    assert engine.calculate(["Cherub","Erthys"],unlocked)["result"]=="Angel"
    assert engine.calculate(["Shiva","Sylph"],unlocked)["result"]=="Ares"
    locked={**unlocked,"unlocked":[]}
    shifted=engine.calculate(["Shiva","Sylph"],locked)
    assert shifted["result"]=="Tonatiuh"and shifted["skipped"]==["Ares"]
    fixture=next(f["ingredients"]for f in engine.rules["observed_recipes"]if f["result"]=="Ares")
    blocked=engine.calculate(fixture,locked)
    assert blocked["result"]is None and blocked["status"] in {"blocked","unverified"}
    assert engine.calculate(fixture,unlocked)["result"]=="Ares"
    assert engine.reverse("Ares",locked)["total"]==0

def test_level_cap_dlc_and_explicit_unlock_state(engine,unlocked):
    base=["Centaur","Napaea"]
    assert engine.calculate(base)["status"]=="conditional"
    assert engine.calculate(base,{"protagonist_level":1})["status"]=="blocked"
    assert engine.calculate(base,{"protagonist_level":1,"fusion_booster":2})["status"]=="available"
    with pytest.raises(ValueError):engine.calculate(base,{"unlimited_fusion":True})
    assert engine.calculate(base,{"protagonist_level":1,"new_game_plus":True,"unlimited_fusion":True})["status"]=="available"
    mats=["Gabriel","Cherub"]
    no_dlc={**unlocked,"dlc_enabled":[]}
    assert engine.calculate(mats,no_dlc,"special")["status"]=="blocked"
    assert engine.calculate(mats,{**unlocked,"unlocked":[]},"special")["status"]=="blocked"
    assert engine.calculate(mats,{**unlocked,"unlocked":None},"special")["status"]=="conditional"
    assert engine.calculate(mats,unlocked,"special")["status"]=="available"
    assert engine.reverse("Michael",no_dlc)["total"]==0
    assert engine.reverse("Michael",no_dlc,include_blocked=True)["total"]==1

def test_reverse_policy_and_postorder(engine,unlocked):
    target="Mara"
    page=engine.reverse(target,unlocked,mode="progression",lineage=[target],limit=100)
    assert page["total"]>0
    for row in page["recipes"]:
        assert all(engine.by_name[n]["level"]<engine.by_name[target]["level"] for n in row["ingredients"])
        result=engine.calculate(row["ingredients"],unlocked,"special"if row["kind"]=="special"else "ordinary")
        assert result["result"]==target
    ancestor=page["recipes"][0]["ingredients"][0]
    page=engine.reverse(target,unlocked,mode="progression",lineage=[ancestor,target],limit=100)
    assert all(ancestor not in r["ingredients"] for r in page["recipes"])
    plan=engine.plan(target,unlocked,(),"progression")
    assert plan["status"]=="found"and plan["steps"][-1]["result"]==target
    material=list(plan["missing"])
    for step in plan["steps"]:
        for n in step["ingredients"]:
            assert n in material and engine.by_name[n]["level"]<engine.by_name[step["result"]]["level"]
            material.remove(n)
        material.append(step["result"])
    assert material==[target]

def test_manual_inheritance_and_replayed_build(engine,unlocked):
    d=[{"name":"Centaur"},{"name":"Napaea"}]
    res=engine.inheritance(d,"Angel",unlocked,selected=["Dia"])
    assert res["status"]=="available"and "Dia" in res["eligible"]
    assert res["minimum_selection"]==1
    assert engine.inheritance(d,"Angel",unlocked,selected=["Megidolaon"])["status"]=="blocked"
    a=engine.plan_build("Apsaras",["Zan","Dia","Bufu"],unlocked,(),"progression")
    assert a["status"]=="found"and {"Zan","Dia","Bufu"}<=set(a["retained_skills"])
    assert a["steps"][-1]["result"]=="Apsaras"
    for r in a["steps"]:
        if r["action"]=="fusion":
            assert r["selected"]
            assert all(d["level"]>=engine.by_name[d["name"]]["level"]for d in r["donors"])
    b=engine.plan_build("Mara",["Mediarahan","Phys Pleroma","Bufudyne","Tarukaja"],unlocked,(),"classic")
    assert b["status"]=="found"and set(b["skills"])<=set(b["retained_skills"])
    c=engine.plan_build("Angel",["Die For Me!"],unlocked,(),"classic")
    assert c["status"]=="incomplete"and "nontransferable_skill:Die For Me!"in c["missing_conditions"]
    d=engine.plan_build("Angel",["Fire Pierce"],{**unlocked,"dlc_enabled":[]},(),"classic")
    assert d["status"]=="incomplete"and "dlc_skill_requires_explicit_enabled_source:Fire Pierce"in d["missing_conditions"]

def test_whisper_evolution_distinction(engine,unlocked):
    e=engine.evolution("Angel",12,{"protagonist_level":1},level_up_confirmed=True,already_owned=False)
    assert e["status"]=="available"and e["result"]=="Archangel"and e["result_base_level"]==18
    assert engine.evolution("Angel",12,unlocked,level_up_confirmed=True,already_owned=True)["status"]=="blocked"
    assert engine.evolution("Kelpie",41,unlocked,level_up_confirmed=True,already_owned=False)["status"]=="unverified"
    before=engine.whisper("Napaea",2,["Dia"],False,["Dia"],state=unlocked)
    assert before["next_level"]==5 and before["status"]=="conditional"
    after=engine.whisper("Napaea",5,["Dia","Zan","Resist Ice"],False,["Dia"],True,unlocked)
    assert after["status"]=="available"and after["eligible"]==["Dia","Zan"]and after["boostable"]==["Dia"]
    assert "Resist Ice"in after["blocked"]
    assert engine.whisper("Napaea",5,["Dia","Zan","Resist Ice"],True,["Dia"],False,unlocked)["status"]=="blocked"
    assert sum(not s["smt4"]["demon_inheritable"]for s in engine.skills.values())==18
    assert sum(s["element"]!="passive"and not s["smt4"]["flynn_inheritable"]for s in engine.skills.values())==20

@pytest.fixture()
def client(data,monkeypatch):
    eng=make_engine("sqlite://")
    Base.metadata.create_all(eng)
    sessions=sessionmaker(bind=eng,expire_on_commit=False)
    def test_db():
        with sessions() as db:yield db
    monkeypatch.setitem(app.dependency_overrides,get_db,test_db)
    monkeypatch.setattr(security,"ALLOWED_ORIGINS",{ORIGIN})
    monkeypatch.setattr(security,"limiter",security.RateLimiter())
    catalog._published.cache_clear()
    with sessions.begin()as db:seed(db,edition="smt4")
    try:
        with TestClient(app,base_url=ORIGIN,headers={"X-Velvet":"1","Origin":ORIGIN})as c:yield c
    finally:
        catalog._published.cache_clear();eng.dispose()

def call(c,route,body):
    r=c.post(PATH+route,json=body)
    assert r.status_code==200,(route,r.status_code,r.text)
    assert r.headers["cache-control"]=="no-store"
    return r.json()

def test_full_api(client,unlocked):
    c=client
    assert c.get("/api/games/smt4/catalog").json()["metadata"]["smt4_advanced"]=="stateful_v1"
    assert c.get("/api/games/smt4a/catalog").status_code==404
    assert c.post("/api/games/smt4/fuse",json={"ingredients":["Centaur","Napaea"]}).status_code==422
    r=call(c,"/fuse",dict(ingredients=["Centaur","Napaea"],state=unlocked))
    assert r["result"]=="Angel"
    page=call(c,"/recipes",dict(target="Angel",state=unlocked,mode="progression",lineage=["Angel"],limit=3))
    assert page["recipes"]and page["total"]>=len(page["recipes"])
    assert call(c,"/plan",dict(target="Angel",state=unlocked))["status"]=="found"
    assert call(c,"/inheritance",dict(target="Angel",ingredients=[{"name":"Centaur"},{"name":"Napaea"}],state=unlocked,selected=["Dia"]))["status"]=="available"
    p=call(c,"/plan-build",dict(target="Apsaras",skills=["Bufu","Dia","Zan"],state=unlocked))
    assert p["status"]=="found"
    assert call(c,"/evolution",dict(name="Angel",level=12,state=unlocked,already_owned=False,level_up_confirmed=True))["result"]=="Archangel"
    assert call(c,"/whisper",dict(name="Napaea",level=5,skills=["Dia","Zan","Resist Ice"],event_ready=True,flynn_skills=["Dia"]))["boostable"]==["Dia"]
    req=c.get(PATH+"/requirements?target=Michael")
    assert req.status_code==200 and req.json()["dlc"] and req.headers["cache-control"]=="no-store"
    opt=c.get(PATH+"/skill-options?target=Angel")
    assert opt.status_code==200 and opt.json()["native"]and opt.json()["possible"]

def test_invalid_state_security(client):
    c=client
    base={"ingredients":["Centaur","Napaea"],"state":{"protagonist_level":5}}
    for body in [
        {**base,"state":{"fusion_booster":3}},
        {**base,"state":{"protagonist_level":True}},
        {**base,"state":{"unlimited_fusion":True}},
        {**base,"state":{"dlc_enabled":["Pixie"]}},
        {**base,"state":{"unlocked":["Pixie","Pixie"]}},
        {**base,"state":{"unlocked":["Unknown"]}},
        {**base,"ingredients":["Pixie","Pixie"]},
        {**base,"ingredients":["Pixie","Dwarf","Melchom"]},
        {**base,"unexpected":True},
    ]:
        assert c.post(PATH+"/fuse",json=body).status_code==422,body
    assert c.post(PATH+"/fuse",json=base,headers={"Origin":"https://evil.example","X-Velvet":"1"}).status_code==403
