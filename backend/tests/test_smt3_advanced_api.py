"""End-to-end Nocturne advanced API checks on isolated SQLite memory data."""
import json
from pathlib import Path
import pytest
from app import catalog, security
from app.db import Base, get_db, make_engine
from app.main import app
from app.seed import seed
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

DATA = Path(__file__).resolve().parents[1] / "data"
ORIGIN = "https://compendium.example"
PATH = "/api/games/smt3/advanced"

@pytest.fixture()
def client(monkeypatch):
    snapshot = DATA / "smt3.json"
    if not snapshot.is_file() or "smt3_advanced" not in snapshot.read_text(encoding="utf-8"):
        pytest.skip("Authorized advanced SMT III data not mounted.")
    engine = make_engine("sqlite://")
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine,expire_on_commit=False)
    def test_db():
        with sessions() as db: yield db
    monkeypatch.setitem(app.dependency_overrides,get_db,test_db)
    monkeypatch.setattr(security,"ALLOWED_ORIGINS",{ORIGIN})
    monkeypatch.setattr(security,"limiter",security.RateLimiter())
    catalog._published.cache_clear()
    with sessions.begin() as db: seed(db,edition="smt3")
    try:
        with TestClient(app,base_url=ORIGIN,headers={"X-Velvet":"1","Origin":ORIGIN}) as c:
            yield c
    finally:
        catalog._published.cache_clear()
        engine.dispose()

def call(c, route, body):
    r=c.post(PATH+route,json=body)
    assert r.status_code==200,(route,r.status_code,r.text)
    assert "no-store" in r.headers["cache-control"]
    return r.json()

def test_stateful_fusion_and_phase(client):
    c=client
    assert c.get("/api/games/smt3/catalog").json()["metadata"]["smt3_advanced"]=="stateful_v1"
    r=call(c,"/fuse",{"ingredients":["Pixie","Kodama"],"cursed":True,"protagonist_level":99})
    assert r["result"]=="Zhen"
    r=call(c,"/fuse",{"ingredients":["Pixie","Kodama"],"phase":1,"deathstones":1,"defeated":["Matador"],"protagonist_level":30})
    assert r["result"]=="Matador" and r["deathstones_used"]==1 and r["status"]=="found"
    assert call(c,"/fuse",{"ingredients":["Pixie","Kodama"],"phase":1,"deathstones":1,"defeated":["Matador"],"protagonist_level":29})["status"]=="blocked"
    assert call(c,"/fuse",{"ingredients":["Pixie","Kodama"],"phase":1,"deathstones":0,"defeated":["Matador"]})["result"]=="Apsaras"
    r=call(c,"/fuse",{"ingredients":["Yatagarasu","Take-Mikazuchi"],"sacrifice":"Ame-no-Uzume","phase":8,"sacrifice_unlocked":True,"material_levels":[46,45,18],"sacrifice_xp":11,"protagonist_level":99})
    assert r["result"]=="Amaterasu" and r["xp_gain"]["numerator"]==33 and r["result_level"] is None
    assert call(c,"/fuse",{"ingredients":["Yatagarasu","Take-Mikazuchi"],"sacrifice":"Ame-no-Uzume","phase":7,"sacrifice_unlocked":True})["status"]=="blocked"
    for body in [{"ingredients":["Pixie","Kodama"],"phase":9},{"ingredients":["Pixie","Pixie"]},{"ingredients":["Pixie","Kodama"],"defeated":["Pixie"]},{"ingredients":["Pixie","Kodama"],"extra":1},{"ingredients":["Pixie","Kodama"],"sacrifice":"Sudama","material_levels":[2,3]}]:
        assert c.post(PATH+"/fuse",json=body).status_code==422
    assert c.get("/api/games/smt4/catalog").status_code==404

def test_reverse_and_resource_witness(client):
    goal={"target":"Matador","phase":1,"deathstones":1,"defeated":["Matador"],"protagonist_level":99,"mode":"progression","lineage":["Matador"],"owned":[],"limit":8}
    page=call(client,"/recipes",goal)
    assert page["total"]>=8 and len(page["recipes"])==8
    for recipe in page["recipes"]:
        state=recipe["state"]
        inputs={k:v for k,v in state.items() if k not in {"material_levels","sacrifice_xp"}}
        replay=call(client,"/fuse",{**inputs,"ingredients":recipe["ingredients"],"sacrifice":recipe["sacrifice"]})
        assert replay["result"]=="Matador" and replay["deathstones_used"]==1
    preferred=call(client,"/recipes",{**goal,"preferred":True,"limit":1})
    assert len(preferred["recipes"])==1 and preferred["total"]==page["total"]
    none=call(client,"/recipes",{**goal,"deathstones":0})
    assert none["total"]==0

def test_evolution_mitama(client):
    c=client
    assert c.get(PATH+"/evolution-requirements?target=High%20Pixie").json()[0]["origin"]=="Pixie"
    assert call(c,"/evolve",{"origin":"Pixie","current_level":6,"protagonist_level":6,"level_up_confirmed":True})["result"]=="High Pixie"
    assert call(c,"/evolve",{"origin":"Pixie","current_level":5,"protagonist_level":6,"level_up_confirmed":True})["status"]=="blocked"
    r=call(c,"/enhance",{"target":"Phantom","mitama":"Ara Mitama","current_stats":[28]*5,"natural_stats":[20]*5})
    assert r["after"]==[32,28,28,32,28]
    assert call(c,"/enhance",{"target":"Phantom","mitama":"Kusi Mitama","current_stats":[14]*5})["status"]=="conditional"

def test_skill_eligibility_build_and_state_replay(client):
    c=client
    result=c.get(PATH+"/skill-options?target=Pixie").json()
    pierce=next(v for v in result["possible"] if v["skill"]=="Pierce")
    assert pierce["donors"][0]["variant"]=="Girimekhala B"
    basic={"result":"Isora","donors":[{"name":"Pixie"},{"name":"Sudama"}],"wanted":["Dia"],"version":"hd"}
    r=call(c,"/inheritance",basic)
    assert r["wanted"][0]["status"]=="eligible" and r["capacity"]["effective_slots"]==1
    assert call(c,"/inheritance",{**basic,"version":"ps2"})["selection"]=="random_eligibility"
    assert call(c,"/inheritance",{**basic,"wanted":["Dia","Zio"]})["status"]=="blocked"
    state={"phase":1,"deathstones":1,"defeated":["Matador"],"protagonist_level":30}
    advanced={"result":"Matador","donors":[{"name":"Pixie"},{"name":"Kodama"}],"wanted":["Dia"],"mode":"conditional","state":state}
    assert call(c,"/inheritance",advanced)["fusion"]["result"]=="Matador"
    assert call(c,"/inheritance",{**advanced,"state":{**state,"deathstones":0}})["status"]=="blocked"
    plan=call(c,"/plan-build",{"result":"Isora","wanted":["Dia"],"max_steps":4,"policy":"progression"})
    assert plan["status"]=="found" and plan["steps"][-1]["name"]=="Isora"
    levels={r["name"]:r["level"] for r in c.get("/api/games/smt3/catalog").json()["entities"]}
    by_id={s["id"]:s for s in plan["steps"]}
    for step in plan["steps"]:
        for ingredient in step["ingredients"]:
            material=by_id[ingredient]
            assert material["kind"] in {"owned","owned_training"} or levels[material["name"]]<levels[step["name"]]
    prep=call(c,"/plan-conditional-build",{**advanced,"max_steps":2})
    assert prep["status"]=="found" and prep["steps"][-1]["name"]=="Matador" and prep["deathstones_used"]==1
    assert prep["steps"][-1]["kind"]=="conditional_fusion"
    r=call(c,"/inheritance",{"result":"Pixie","donors":[{"name":"Pixie","skills":["Dia"]},{"name":"Ara Mitama","skills":["Zio","Zan","Agi","Bufu","Media","Rakunda","Sukukaja","Makakaja"]}],"wanted":["Media"],"mode":"mitama"})
    assert r["capacity"]["effective_slots"]==7
    assert c.post(PATH+"/inheritance",json={**basic,"wanted":["not-a-skill"]}).status_code==422
