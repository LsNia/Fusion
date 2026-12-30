"""Independent SMT V/Vengeance cross-edition HTTP, provenance, and account checks."""
from pathlib import Path
import pytest
from app import catalog,security
from app.db import Base,get_db,make_engine
from app.main import app
from app.seed import seed
from app.snapshot_manifest import read_verified_snapshot
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

DATA=Path(__file__).resolve().parents[1]/"data"
ORIGIN="https://compendium.example"
GAMES=("smt5","smt5v")

@pytest.fixture
def client(monkeypatch):
    if any(not (DATA/f"{g}.json").is_file() for g in GAMES):
        pytest.skip("Authorized SMT V and Vengeance snapshots not mounted.")
    engine=make_engine("sqlite://")
    Base.metadata.create_all(engine)
    sessions=sessionmaker(bind=engine,expire_on_commit=False)
    def get_test_db():
        with sessions() as db: yield db
    monkeypatch.setitem(app.dependency_overrides,get_db,get_test_db)
    monkeypatch.setattr(security,"ALLOWED_ORIGINS",{ORIGIN})
    monkeypatch.setattr(security,"limiter",security.RateLimiter())
    catalog._published.cache_clear()
    with sessions.begin() as db:
        for game in GAMES:seed(db,edition=game)
    try:
        with TestClient(app,base_url=ORIGIN,headers={"X-Velvet":"1","Origin":ORIGIN}) as c:yield c
    finally:
        catalog._published.cache_clear()
        engine.dispose()

def call(c,game,route,body=None):
    url=f"/api/games/{game}/advanced/{route}"
    r=c.get(url) if body is None else c.post(url,json=body)
    assert r.status_code==200,(game,route,r.status_code,r.text)
    assert "no-store" in r.headers["cache-control"]
    return r.json()

def state(game,**updates):
    s=dict(protagonist_level=30,rank_violation=False,inheritance_violation=False,new_game_plus=False,unlocked=[],dlc_enabled=[],skill_slots=4,essence_arts=0,divine_amalgamation=False,warrior_conception=False)
    if game=="smt5v":s.update(canon="creation",godborn=False,level_cap_150=False)
    s.update(updates)
    return s

def test_exact_profiles_and_private_hashes(client):
    c=client
    games={e["id"]:e["available"] for e in c.get("/api/games").json()}
    assert len(games)==18 and all(games[e] for e in GAMES)
    for game,count in zip(GAMES,(229,275)):
        data=c.get(f"/api/games/{game}/catalog").json()
        source=read_verified_snapshot(game,DATA)
        assert len(data["entities"])==count==len(source["entities"])
        assert data["metadata"][game+"_advanced"]=="stateful_v1"
        assert data["metadata"]["source_id"]==game+"-metadata"
        assert len(data["metadata"]["affinity_elements"])==7
        assert all(game in e for e in data["entities"])
        assert not any(("smt5" if game=="smt5v" else "smt5v") in e for e in data["entities"])
        assert not any(e["arcana"] in {"Proto","Human","Panagia","King"} for e in data["entities"])
        assert c.post(f"/api/games/{game}/fuse",json={"ingredients":["Pixie","Mandrake"]}).status_code==422
        assert c.get(f"/api/games/{game}/recipes",params={"target":"Pixie"}).status_code==422
        assert c.post(f"/api/games/{game}/advanced/fuse",json={"ingredients":["Pixie","Mandrake"],"state":state(game)},headers={"Origin":"https://other.invalid"}).status_code==403
        assert c.post(f"/api/games/{game}/advanced/fuse",json={"ingredients":["Pixie","Pixie"],"state":state(game),"extra":True}).status_code==422
        assert call(c,game,"essences")["essences"]
        assert call(c,game,"miracles")["miracles"]
    v=c.get("/api/games/smt5v/catalog").json()
    assert any(e["name"]=="Marici" for e in v["entities"])
    assert any(e["smt5v"].get("innate") for e in v["entities"])
    assert all(not skill["transferable"] for skill in v["skills"] if skill["element"] in {"innate","magatsuhi"})

def test_original_v_fusion_special_and_inheritance(client):
    g="smt5";s=state(g)
    ordinary=call(client,g,"fuse",dict(ingredients=["Pixie","Mandrake"],state=s,mode="ordinary"))
    assert ordinary["status"]=="available" and ordinary["result"]=="Angel"
    r=call(client,g,"fuse",dict(ingredients=["Pixie","Angel"],state=s,mode="special"))
    assert r["result"]=="High Pixie" and r["status"]=="available"
    donor=call(client,g,"inheritance",dict(ingredients=[dict(name="Pixie",level=2,skills=["Dia","Patra"]),dict(name="Angel",level=10,skills=["Hama","Humble Blessing"])],state=s,mode="special",desired_skills=["Zio","Dia","Sukunda","Patra"]))
    assert donor["status"]=="available" and donor["result"]=="High Pixie"
    assert "Humble Blessing" in donor["excluded"]

@pytest.mark.parametrize("game",GAMES)
def test_essence_consumption_and_affinity_gate(client,game):
    s=state(game)
    goal=dict(essence="Pixie",target="Nahobino",current_skills=["Agi"],desired_skills=["Agi","Dia"],mode="skills",state=s,essence_owned=True)
    r=call(client,game,"essence",goal)
    assert r["status"]=="available"
    r=call(client,game,"essence",{**goal,"essence_owned":False})
    assert r["status"]=="blocked"
    r=call(client,game,"essence",{**goal,"mode":"affinity","desired_skills":[]})
    assert r["status"]=="blocked"
    r=call(client,game,"essence",{**goal,"mode":"affinity","desired_skills":[],"state":{**s,"divine_amalgamation":True}})
    assert r["status"]=="available"
    r=call(client,game,"essence",{**goal,"target":"Pixie","mode":"affinity","desired_skills":[],"state":{**s,"divine_amalgamation":True}})
    assert r["status"]=="blocked"

@pytest.mark.parametrize("game",GAMES)
def test_reverse_and_lineage_are_state_replayable(client,game):
    data=client.get(f"/api/games/{game}/catalog").json()
    s=state(game,protagonist_level=99,new_game_plus=True,unlocked=[e["name"] for e in data["entities"]],dlc_enabled=[e["name"] for e in data["entities"] if e["dlc"]])
    for target in ("Angel","Pixie","High Pixie"):
        page=call(client,game,"recipes",dict(target=target,state=s,offset=0,limit=5))
        assert page["offset"]==0 and page["limit"]==5
        for row in page["recipes"]:
            r=call(client,game,"fuse",dict(ingredients=row["ingredients"],state=s,mode="special" if row["kind"]=="special" else "ordinary"))
            assert r["result"]==row["result"]==target
    page=call(client,game,"recipes",dict(target="Angel",state=s,offset=0,limit=20,mode="progression",lineage=["Pixie","Angel"],owned=[]))
    for row in page["recipes"]:
        assert not set(row["ingredients"])&{"Pixie","Angel"}
        levels={e["name"]:e["level"] for e in data["entities"]}
        assert all(levels[n]<levels["Angel"] for n in row["ingredients"])


def test_vengeance_inheritance_innate_and_canon_gate(client):
    game="smt5v";s=state(game,protagonist_level=99,skill_slots=8)
    r=call(client,game,"fuse",dict(ingredients=["Pixie","Slime"],state=s,mode="ordinary"))
    assert r["status"]=="available" and r["result"]=="Neko Shogun"
    r=call(client,game,"inheritance",dict(ingredients=[dict(name="Pixie",level=2,skills=["Dia","Patra"]),dict(name="Slime",level=1,skills=["Lunge"])],state=s,mode="ordinary",desired_skills=["Dia","Rakunda","Lunge","Patra"]))
    assert r["status"]=="available" and r["result"]=="Neko Shogun"
    goal=dict(ingredients=["Dormarth","Anzu","Macabre"],mode="special",state={**s,"unlocked":["Glasya-Labolas"],"canon":"creation"})
    assert call(client,game,"fuse",goal)["status"]=="blocked"
    result=call(client,game,"fuse",{**goal,"state":{**goal["state"],"canon":"vengeance"}})
    assert result["status"]=="available" and result["result"]=="Glasya-Labolas"
    assert client.post(f"/api/games/{game}/advanced/fuse",json={"ingredients":["Pixie","Slime"],"state":state(game,protagonist_level=150)}).status_code==422
    result=call(client,game,"fuse",dict(ingredients=["Pixie","Slime"],state=state(game,protagonist_level=150,new_game_plus=True,godborn=True,level_cap_150=True),mode="ordinary"))
    assert result["status"]=="available"


def test_vengeance_moral_transcendence_before_new_game_plus(client):
    result=call(client,"smt5v","fuse",dict(ingredients=["Pixie","Slime"],mode="ordinary",state=state("smt5v",protagonist_level=150,level_cap_150=True,new_game_plus=False,godborn=False)))
    assert result["status"]=="available"

@pytest.mark.parametrize("game",GAMES)
def test_sutra_caps_and_neutral_base(client,game):
    r=call(client,game,"potential",dict(target="Pixie",element="healing",current=4,sutras=10))
    assert r["status"]=="available" and r["result"]==5 and r["applied"]==1 and r["remaining"]==9
    r=call(client,game,"potential",dict(target="Pixie",element="force",current=8,sutras=10))
    assert r["status"]=="available" and r["result"]==9
    assert call(client,game,"potential",dict(target="Pixie",element="fire",current=0,sutras=1))["status"]=="blocked"
