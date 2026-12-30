"""SMT III candidate tests; normalized snapshot stays private, separate from source."""
import json
from pathlib import Path
from copy import deepcopy
from itertools import combinations
import pytest
from app import catalog, security
from app.db import Base, get_db, make_engine
from app.seed import seed, check_snapshot
from app.main import app
from app.fusion_smt3 import NocturneFusion
from app.snapshot_manifest import read_verified_snapshot
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

DATA = Path(__file__).resolve().parents[1] / "data"
pytestmark = pytest.mark.skipif(not (DATA / "smt3.json").is_file(), reason="Authorized SMT III snapshot not bundled.")
ORIGIN = "https://compendium.example"

@pytest.fixture(scope="module")
def data():
    return read_verified_snapshot("smt3", DATA)

@pytest.fixture(scope="module")
def engine(data):
    check_snapshot(data, "smt3")
    return NocturneFusion(data["entities"], data["skills"], data["specials"], {k:v for k,v in data["rules"].items() if k != "source_id"})

def test_source_profile_exact(data, engine):
    assert len(engine.by_name) == 183
    assert len(data["skills"]) == 252
    assert len({r["name_ja"] for r in data["entities"]})==183
    assert sum(len(row["skills"]) for row in engine.by_name.values()) == 1204
    assert sum(map(len, engine.recipes.values())) == 12181
    assert sum(bool(x) for x in engine.recipes.values()) == 140
    assert engine.fuse(("Pixie", "Sudama")).result == "Isora"  # US publisher manual
    assert engine.fuse(("Lilim", "Jack-o'-Lantern")) is None  # conflicting worked example withheld
    assert engine.fuse(("Rangda","Barong")).result == "Shiva"
    assert engine.fuse(("Dominion","Uriel")).result == "Raphael"
    assert engine.fuse(("Throne","Raphael")).result == "Gabriel"
    assert engine.fuse(("Pixie","Jack Frost")).result == "Aeros"
    assert engine.fuse(("Erthys","Aeros")).result == "Nigi Mitama"
    assert engine.fuse(("Pixie","Aquans")).result == "Jack Frost"
    assert engine.fuse(("Pixie","Nigi Mitama")) is None
    assert engine.fuse(("Pixie","Pixie")) is None
    assert engine.fuse(("Pixie","Sudama"),level=30) is None
    assert engine.fuse(("Pixie","Sudama","Lilim")) is None
    assert engine.fuse(("Barong","Rangda")).result == "Shiva"
    assert engine.fuse(("Matador","Apsaras")).result == "Incubus"  # never the pseudo-self recipe
    assert not engine.recipes["Matador"]
    assert not engine.recipes["High Pixie"]
    assert not engine.recipes["Amaterasu"]
    assert not engine.recipes["Michael"]
    assert all(not x["transferable"] for x in data["skills"])

def test_forward_reverse_and_strict_progression(engine):
    for target, recipes in engine.recipes.items():
        for recipe in recipes:
            assert recipe.result == target and target not in recipe.ingredients
            assert engine.fuse(recipe.ingredients) == recipe
            assert engine.fuse(tuple(reversed(recipe.ingredients))).result == target
        try:
            plan=engine.optimize(target,set(),mode="progression")
        except ValueError:
            continue
        for step in plan.steps:
            assert all(engine.by_name[n]["level"]<engine.by_name[step.result]["level"] for n in step.ingredients)
        assert plan.operations==len(plan.steps)
    with pytest.raises(ValueError):
        engine.optimize("Matador", set(),mode="progression")
    assert engine.optimize("Matador", {"Matador"},mode="progression").operations==0

@pytest.mark.parametrize("section",["entities","skills","rules","specials"])
def test_unreviewed_content_rejected(data,section):
    bad=deepcopy(data)
    if section=="entities": bad[section][0]["stats"][0]+=1
    elif section=="skills": bad[section][0]["transferable"]=True
    elif section=="rules": bad[section]["arcana"]["Dragon"]["Holy"]="Snake"
    else: bad[section][0]["ingredients"].reverse()
    with pytest.raises(ValueError):
        check_snapshot(bad, "smt3")

def test_api_seed_disposable(monkeypatch):
    eng=make_engine("sqlite://")
    Base.metadata.create_all(eng)
    sessions=sessionmaker(bind=eng)
    def test_db():
        with sessions() as db:
            yield db
    monkeypatch.setitem(app.dependency_overrides,get_db,test_db)
    monkeypatch.setattr(security,"ALLOWED_ORIGINS",{ORIGIN})
    catalog._published.cache_clear()
    try:
        with sessions.begin() as db:
            seed(db,edition="smt3")
        with TestClient(app,base_url=ORIGIN,headers={"X-Velvet":"1","Origin":ORIGIN}) as client:
            rows=client.get("/api/games").json()
            assert [r["id"] for r in rows if r["available"]]==["smt3"]
            response=client.get("/api/games/smt3/catalog")
            assert response.status_code==200
            assert len(response.json()["entities"])==183
            assert client.post("/api/games/smt3/fuse",json={"ingredients":["Pixie","Sudama"]}).json()["result"]=="Isora"
            assert client.post("/api/games/smt3/fuse",json={"ingredients":["Pixie","Sudama"],"level":20}).status_code==422
            assert client.post("/api/games/smt3/fuse",json={"ingredients":["Pixie","Sudama","Lilim"]}).status_code==422
            assert client.get("/api/games/smt3/recipes?target=Matador").json()==[]
            assert client.post("/api/games/smt3/optimize",json={"target":"Shiva","owned":[],"mode":"progression"}).status_code==200
            assert client.get("/api/games/smt4/catalog").status_code==404
    finally:
        catalog._published.cache_clear()
        eng.dispose()
