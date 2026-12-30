import json
from pathlib import Path
from types import SimpleNamespace
import pytest
from app.smt3_evolution import EvolutionMitama

DATA = Path(__file__).resolve().parents[1] / "data"

@pytest.fixture(scope="module")
def engine():
    if not (DATA / "smt3.json").is_file(): pytest.skip("Authorized SMT III dataset missing")
    s = json.loads((DATA / "smt3.json").read_text(encoding="utf-8"))
    rules = s["rules"].get("evolution_mitama")
    if rules is None:
        candidate=DATA / "smt3_evolution_candidate.json"
        if not candidate.is_file(): pytest.skip("Authorized SMT III evolution data missing")
        rules=json.loads(candidate.read_text(encoding="utf-8"))["rules"]
    adapter = SimpleNamespace(by_name={e["name"]:e for e in s["entities"]})
    return EvolutionMitama(adapter, rules)


def test_all_evolutions_boundary(engine):
    assert len(engine.evolutions)==24
    for origin,row in engine.evolutions.items():
        level,mc=row["origin_min_level"],row["protagonist_min_level"]
        unlocked=[row["required_unlock"]] if row["required_unlock"] else []
        r=engine.evolve(origin,level,mc,level_up_confirmed=True,unlocked=unlocked)
        assert r["status"]=="eligible",r
        assert r["result"]==row["result"]
        assert r["result_level"] is None
        assert any(x["origin"]==origin for x in engine.requirements(row["result"]))
        if level-1>=engine.by_name[origin]["level"]:
            r=engine.evolve(origin,level-1,mc,level_up_confirmed=True,unlocked=unlocked)
            assert r["status"]==("conditional" if level-1 in row["disputed_origin_levels"] else "blocked")
        r=engine.evolve(origin,level,mc-1,level_up_confirmed=True,unlocked=unlocked)
        assert r["status"]==("conditional" if mc-1 in row["disputed_protagonist_levels"] else "blocked")
        if unlocked:
            assert engine.evolve(origin,level,mc,level_up_confirmed=True,unlocked=[])["status"]=="blocked"
            assert engine.evolve(origin,level,mc,level_up_confirmed=True)["status"]=="conditional"

def test_missing_event_overlevel(engine):
    assert engine.evolve("Pixie",6,6)["status"]=="conditional"
    assert engine.evolve("Pixie",6,6,level_up_confirmed=False)["status"]=="blocked"
    assert engine.evolve("Pixie",20,15,level_up_confirmed=True)["status"]=="blocked"
    assert engine.evolve("Pixie",20,16,level_up_confirmed=True)["status"]=="conditional"
    assert engine.evolve("Pixie",6,6,level_up_confirmed=True,already_owned=True)["status"]=="conditional"
    assert engine.requirements("Pixie")==[]

def test_mitama_source_examples(engine):
    phantom=engine.by_name["Phantom"]["stats"]
    natural=phantom[:]
    assert natural[2]==14
    r=engine.enhance("Phantom","Kusi Mitama",natural,natural_stats=natural)
    assert r["status"]=="eligible"
    assert r["after"][2]==16
    natural[2]+=1
    r=engine.enhance("Phantom","Kusi Mitama",natural,[0]*5,[0,0,1,0,0])
    assert r["after"][2]==18
    natural=[20]*5
    current=[28]*5
    r=engine.enhance("Phantom","Ara Mitama",current,natural_stats=natural)
    assert r["after"]==[32,28,28,32,28]

def test_stat_cap_and_all_four_pairings(engine):
    for mitama,idx in engine.mitama["affected_stats"].items():
        r=engine.enhance("Phantom",mitama,[39]*5,natural_stats=[20]*5)
        assert r["after"]==[40 if i in idx else 39 for i in range(5)]
        r=engine.enhance("Phantom",mitama,[20]*5,natural_stats=[10]*5)
        assert r["after"]==[20]*5
    assert engine.enhance("Phantom","Ara Mitama",[40]*5,natural_stats=[20]*5)["after"]==[40]*5

def test_missing_history_rounding_and_invalid(engine):
    r=engine.enhance("Phantom","Kusi Mitama",[14]*5)
    assert r["status"]=="conditional" and r["after"] is None
    assert r["after_min"][2]==14 and r["after_max"][2]==16
    r=engine.enhance("Pixie","Ara Mitama",[3,6,4,2,7],natural_stats=[3,6,4,2,7])
    assert r["status"]=="conditional" and r["after_min"][0]==3 and r["after_max"][0]==4
    with pytest.raises(ValueError):
        engine.enhance("Phantom","Ara Mitama",[30]*5,natural_stats=[10]*5)
    with pytest.raises(ValueError):
        engine.enhance("Phantom","Ara Mitama",[14]*4)
    with pytest.raises(ValueError):
        engine.evolve("Pixie",True)
    with pytest.raises(ValueError):
        engine.evolve("Pixie",6,0)
    assert engine.enhance("Ara Mitama","Nigi Mitama",[10]*5)["status"]=="unsupported"
