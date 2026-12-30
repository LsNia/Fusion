"""SMT III inheritance regressions against the private reviewed candidate.

The candidate is intentionally private. Public source-only clones skip this
dataset-dependent suite unless the reviewed advanced snapshot is supplied.
"""
import json
from pathlib import Path
import pytest

from app.fusion_smt3 import NocturneFusion
from app.smt3_inheritance import NocturneInheritance

DATA=Path(__file__).parents[1]/"data"

@pytest.fixture(scope="module")
def inherit():
    if not (DATA/"smt3.json").is_file():
        pytest.skip("Authorized SMT III dataset missing")
    snapshot=json.loads((DATA/"smt3.json").read_text(encoding="utf-8"))
    rules={k:v for k,v in snapshot["rules"].items() if k!="source_id"}
    advanced=rules.get("inheritance_advanced")
    if advanced is None:
        path=DATA/"smt3_inheritance_candidate.json"
        if not path.is_file():
            pytest.skip("Authorized advanced SMT III inheritance data missing")
        advanced=json.loads(path.read_text(encoding="utf-8"))["rules"]
    base=NocturneFusion(snapshot["entities"],snapshot["skills"],snapshot["specials"],rules)
    return NocturneInheritance(base,snapshot["skills"],advanced)

def test_all_masks_and_skills(inherit):
    assert len(inherit.masks)==183
    assert len(inherit.skill_names)==253
    assert all({"need","general"}<=set(m) for m in inherit.masks.values())
    assert inherit._can("Pixie","Charisma")
    assert inherit._can("Pixie","Needle Rush")
    assert not inherit._can("Pixie","Hassohappa")
    assert not inherit._can("Pixie","Death Flies")
    assert {"tal"} <= set(inherit.masks["Amaterasu"])
    assert {"tal"} <= set(inherit.masks["Ame-no-Uzume"])
    for name in inherit.masks:
        options=inherit.options(name)
        assert options["native"]
        assert all(inherit._can(name,x["skill"]) for x in options["possible"])
        assert options["source_ids"]

@pytest.mark.parametrize("start,end,n",[(0,0,0),(1,4,1),(5,8,2),(9,12,3),(13,15,4),(16,19,5),(20,23,6),(24,24,7)])
def test_formula_count(start,end,n):
    assert all(NocturneInheritance._slots(i)==n for i in range(start,end+1))

def test_base_source_manual_example(inherit):
    result=inherit.analyze("Isora",["Pixie","Sudama"],["Dia"])
    assert result["capacity"]["source_slots"]==4
    assert result["capacity"]["effective_slots"]==1
    assert result["status"]=="conditional"
    assert result["wanted"][0]["status"]=="eligible"
    assert result["selection"]=="manual_select"
    assert inherit.analyze("Isora",["Pixie","Sudama"],["Dia","Zio"])["status"]=="blocked"
    assert inherit.analyze("Isora",["Pixie","Sudama"],["Dia"],version="ps2")["selection"]=="random_eligibility"
    assert inherit.analyze("Isora",["Pixie","Sudama"],["Media"])["wanted"][0]["status"]=="native_training"

def test_reported_and_duplicate_skills(inherit):
    a={"name":"Pixie","skills":["Dia","Zio"]}
    b={"name":"Sudama","skills":["Dia","Zan"]}
    result=inherit.analyze("Isora",[a,b],["Dia"])
    assert result["capacity"]["source_slots"]==4
    assert next(x for x in result["eligible"] if x["skill"]=="Dia")["donors"]==["Pixie","Sudama"]
    assert result["status"]=="possible"
    with pytest.raises(ValueError):
        inherit.analyze("Isora",["Pixie","Pixie"],[])
    with pytest.raises(ValueError):
        inherit.analyze("Isora",[{"name":"Pixie","skills":["Dia","Dia"]},"Sudama"],[])
    with pytest.raises(ValueError):
        inherit.analyze("Isora",[{"name":"Pixie","level":1},"Sudama"],[])
    with pytest.raises(ValueError):
        inherit.analyze("Isora",[{"name":"Pixie","skills":["Death Flies"]},"Sudama"],[])
    with pytest.raises(ValueError):
        inherit.analyze("Pixie",["Pixie","Sudama"],[])

def test_variants_and_pierce(inherit):
    donor={"name":"Girimekhala","variant":"Girimekhala B","variant_available":True}
    d=inherit._donor(donor)
    assert d["level"]==58 and "Pierce" in d["skills"] and len(d["skills"])==8
    assert inherit._donor({"name":"Arahabaki","variant":"Arahabaki B","variant_available":True})["level"]==50
    assert inherit._donor({"name":"Pixie","variant":"Pixie B","variant_available":True})["level"]==80
    with pytest.raises(ValueError):
        inherit._donor({**donor,"variant_available":False})
    p=next(x for x in inherit.options("Pixie")["possible"] if x["skill"]=="Pierce")
    assert len(p["donors"])==1 and p["donors"][0]["requires_confirmation"]

def test_mitama_preserves_target_and_all_slots(inherit):
    target={"name":"Pixie","skills":["Dia"]}
    mitama={"name":"Ara Mitama","skills":["Zio","Zan","Agi","Bufu","Media","Rakunda","Sukukaja","Makakaja"]}
    d=inherit.analyze("Pixie",[target,mitama],["Dia","Media"],mode="mitama")
    assert d["capacity"]["effective_slots"]==7
    assert d["native"]==["Dia"]
    assert d["wanted"][0]["status"]=="retained"
    target["skills"]=[]
    d=inherit.analyze("Pixie",[target,mitama],[],mode="mitama")
    assert d["capacity"]["effective_slots"]==8
    with pytest.raises(ValueError):
        inherit.analyze("Pixie",[target,mitama],[],mode="fusion")

def test_sacrifice_capacity_counts_three(inherit):
    a={"name":"Pixie","skills":["Dia","Zio","Agi","Bufu","Zan","Media","Rakunda","Sukukaja"]}
    b={**a,"name":"Sudama"}
    c={**a,"name":"Jack Frost"}
    d=inherit.analyze("Isora",[a,b],["Dia"],mode="conditional",sacrifice=c)
    assert d["capacity"]["source_slots"]==24
    assert d["capacity"]["formula_slots"]==7
    assert d["capacity"]["effective_slots"]==6
    assert d["status"]=="conditional"

def test_plan_certificate_replays(inherit):
    p=inherit.plan("Isora",["Dia","Zio"])
    assert p["status"]=="found"
    assert set(p["wanted"])<=set(p["steps"][-1]["skills"])
    index={x["id"]:x for x in p["steps"]}
    for step in p["steps"]:
        assert len(step["skills"])<=8
        if step["kind"]=="fusion":
            materials=[index[i] for i in step["ingredients"]]
            assert all(x["id"]<step["id"] for x in materials)
            a=inherit.analyze(step["name"],materials,step["selected_inherited"])
            assert not a["blocked"]
            assert set(step["selected_inherited"])<= {x["skill"] for x in a["eligible"]}
            assert len(step["selected_inherited"])==a["capacity"]["effective_slots"]
        assert len(step["skills"])==len(set(step["skills"]))
    assert inherit.plan("Pixie",["Death Flies"])["status"]=="blocked"
    p=inherit.plan("Isora",["Dia"],max_steps=0)
    assert p["status"]=="incomplete"

def test_owned_native_mark_not_arbitrary(inherit):
    p=inherit.plan("Pixie",["Dia"],owned=["Pixie"])
    assert p["steps"][-1]["kind"]=="owned"
    assert p["steps"][-1]["assumption"]=="native_retained_assumption"
    actual={"name":"Pixie","skills":["Dia","Pierce"]}
    p=inherit.plan("Pixie",["Pierce"],owned=[actual])
    assert p["steps"][-1]["kind"]=="owned"
    assert p["steps"][-1]["assumption"]=="reported_actual"
