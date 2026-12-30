"""Cross-edition state-aware SMT IV/API boundary tests. Private datasets optional."""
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
GAMES = ("smt4", "smt4a")

@pytest.fixture
def client(monkeypatch):
    if any(not (DATA / f"{edition}.json").is_file() for edition in GAMES):
        pytest.skip("Authorized SMT IV and Apocalypse snapshots not mounted.")
    engine = make_engine("sqlite://")
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, expire_on_commit=False)
    def test_db():
        with sessions() as db:
            yield db
    monkeypatch.setitem(app.dependency_overrides, get_db, test_db)
    monkeypatch.setattr(security, "ALLOWED_ORIGINS", {ORIGIN})
    monkeypatch.setattr(security, "limiter", security.RateLimiter())
    catalog._published.cache_clear()
    with sessions.begin() as db:
        for edition in GAMES:
            seed(db, edition=edition)
    try:
        with TestClient(app, base_url=ORIGIN, headers={"X-Velvet":"1", "Origin":ORIGIN}) as c:
            yield c
    finally:
        catalog._published.cache_clear()
        engine.dispose()

def call(c, game, route, body):
    r = c.post(f"/api/games/{game}/advanced/{route}", json=body)
    assert r.status_code == 200, (game, route, r.status_code, r.text)
    assert "no-store" in r.headers["cache-control"]
    return r.json()

def state(rows, game):
    return {"protagonist_level":120 if game=="smt4a" else 99,
            "new_game_plus":True, "unlimited_fusion":False, "fusion_booster":0,
            "unlocked":[e["name"] for e in rows],
            "dlc_enabled":[e["name"] for e in rows if e["dlc"]], "skill_slots":4}

def test_profiles_are_distinct_and_generic_fusion_cannot_bypass_state(client):
    c=client
    games={e["id"]:e["available"] for e in c.get("/api/games").json()}
    assert len(games)==18 and all(games[e] for e in GAMES) and not games["smt5"]
    catalogs={edition:c.get(f"/api/games/{edition}/catalog").json() for edition in GAMES}
    assert [len(catalogs[e]["entities"]) for e in GAMES]==[426,413]
    for game,data in catalogs.items():
        assert data["metadata"]["source_id"]==game+"-metadata"
        assert data["metadata"][game+"_advanced"]=="stateful_v1"
        assert all(game in e for e in data["entities"])
        assert all(("smt4a" if game=="smt4" else "smt4") not in e for e in data["entities"])
        path=f"/api/games/{game}"
        assert c.post(path+"/fuse",json={"ingredients":["Pixie","Kodama"]}).status_code==422
        assert c.get(path+"/recipes",params={"target":"Pixie"}).status_code==422
        assert c.post(path+"/optimize",json={"target":"Pixie","owned":[]}).status_code==422
        assert c.post(path+"/advanced/fuse",json={"ingredients":["Pixie","Kodama"],"state":state(data["entities"],game),"mode":"ordinary"},headers={"Origin":"https://other.invalid"}).status_code==403
        assert c.post(path+"/advanced/fuse",json={"ingredients":["Pixie","Pixie"],"state":state(data["entities"],game),"mode":"ordinary","invalid_extra":True}).status_code==422
    assert any(e["name"]=="Satan" and e["level"]==120 for e in catalogs["smt4a"]["entities"])
    assert not any(e["level"]>99 for e in catalogs["smt4"]["entities"])

@pytest.mark.parametrize("game", GAMES)
def test_reverse_recipes_replay_in_same_game(client,game):
    data=client.get(f"/api/games/{game}/catalog").json()
    s=state(data["entities"],game)
    # Choose a well-documented low to mid ordinary target; no assumption
    # that another title's recipe gives the same answer.
    checked=0
    for target in ("Pixie","Angel","Jack Frost","High Pixie"):
        if target not in {e["name"] for e in data["entities"]}:
            continue
        page=call(client,game,"recipes",{"target":target,"state":s,"offset":0,"limit":5})
        assert page["offset"]==0 and page["limit"]==5
        assert 0<=len(page["recipes"])<=min(5,page["total"])
        for recipe in page["recipes"]:
            mode="special" if "special" in recipe["kind"] else "ordinary"
            result=call(client,game,"fuse",{"ingredients":recipe["ingredients"],"state":s,"mode":mode})
            assert result["result"]==target, (game,recipe,result)
            checked+=1
    assert checked>0

def test_iv_pinned_level_boundary(client):
    data=client.get("/api/games/smt4/catalog").json()
    s=state(data["entities"],"smt4")
    r=call(client,"smt4","fuse",{"ingredients":["Metatron","Scathach"],"state":s,"mode":"ordinary"})
    assert r["result"]=="Hanuman"


def test_apocalypse_independent_low_level_fusion_and_special(client):
    data=client.get("/api/games/smt4a/catalog").json()
    s=state(data["entities"],"smt4a")
    s.update(protagonist_level=30, new_game_plus=False, unlocked=[], dlc_enabled=[])
    assert call(client,"smt4a","fuse",{"ingredients":["Centaur","Sudama"],"state":s,"mode":"ordinary"})["result"]=="Pele"
    assert call(client,"smt4a","fuse",{"ingredients":["Napaea","Kabuso"],"state":s,"mode":"special"})["result"]=="Ame no Uzume"
    s.update(protagonist_level=120)
    r=call(client,"smt4a","fuse",{"ingredients":["Sphinx","Phoenix","Sarasvati"],"state":s,"mode":"special"})
    assert r["status"]=="blocked"
    s.update(unlocked=["Cleopatra"],dlc_enabled=["Cleopatra"])
    r=call(client,"smt4a","fuse",{"ingredients":["Sphinx","Phoenix","Sarasvati"],"state":s,"mode":"special"})
    assert r["result"]=="Cleopatra" and r["status"]=="available"

def test_stateful_saved_specs_and_account_boundaries(client):
    c=client
    created=c.post("/api/auth/register",json={"email":"smt-dual-fixture@example.com","display_name":"Fixture","password":"synthetic-test-password"})
    assert created.status_code==201
    owner=created.json()["id"]
    headers={"X-Velvet-Expected-User":owner}
    for game in GAMES:
        data=c.get(f"/api/games/{game}/catalog").json()
        entity=next(e for e in data["entities"] if e["name"]=="Pixie")
        native=next(iter(entity["skills"]))
        r=c.post("/api/records",json={"game":game,"kind":"build","entity":"Pixie","title":"Fixture goal","payload":{"skills":[native]}},headers=headers)
        assert r.status_code==201
        r=c.post("/api/records",json={"game":game,"kind":"plan","entity":"Pixie","title":"Fixture plan","payload":{"owned":["Pixie"],"mode":"progression"}},headers=headers)
        assert r.status_code==201
        assert c.post("/api/records",json={"game":game,"kind":"build","entity":"Pixie","payload":{"skills":["not-a-real-skill"]}},headers=headers).status_code==422
        assert c.post("/api/records",json={"game":game,"kind":"plan","entity":"Pixie","payload":{"owned":["not-a-real-demon"]}},headers=headers).status_code==422
    records=c.get("/api/records",headers=headers).json()
    assert len(records)==4 and {r["game"] for r in records}==set(GAMES)
    assert c.get("/api/records",headers={"X-Velvet-Expected-User":"wrong-account"}).status_code==412
