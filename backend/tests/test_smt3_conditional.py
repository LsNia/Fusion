import json
from pathlib import Path
import pytest
from app.fusion_smt3 import NocturneFusion
from app.smt3_conditional import ConditionalFusion

@pytest.fixture(scope="module")
def model():
    data=Path(__file__).resolve().parents[1]/"data"
    snapshot=data/"smt3.json"
    if not snapshot.exists(): pytest.skip("authorized private SMT III snapshot not mounted")
    s=json.loads(snapshot.read_text(encoding="utf-8"))
    rules={k:v for k,v in s["rules"].items() if k!="source_id"}
    advanced=rules.get("conditional")
    if advanced is None:
        candidate=data/"smt3_conditional_candidate.json"
        if not candidate.exists(): pytest.skip("conditional data not mounted")
        advanced=json.loads(candidate.read_text(encoding="utf-8"))["rules"]
    return ConditionalFusion(NocturneFusion(s["entities"],s["skills"],s["specials"],rules),advanced)

def test_curse_and_rank_direction(model):
    assert model.calculate(("Pixie","Kodama"))["result"]=="Apsaras"
    assert model.calculate(("Pixie","Kodama"),cursed=True)["result"]=="Zhen"
    assert model.calculate(("Jack Frost","Aeros"))["result"]=="Pixie"
    assert model.calculate(("Jack Frost","Aeros"),cursed=True)["result"]=="Jack-o'-Lantern"
    assert model.calculate(("Kin-Ki","Sui-Ki"),cursed=True)["status"]=="no_recipe"
    assert model.calculate(("Pixie","Kodama"),cursed=True,phase=1,deathstones=1)["result"]=="Zhen"

def test_fiend_deathstone_phase_and_level(model):
    pair=("Pixie","Kodama")
    assert model.calculate(pair,phase=1,deathstones=1,defeated=set())["result"]=="Apsaras"
    assert model.calculate(pair,phase=1,deathstones=0,defeated={"Matador"})["result"]=="Apsaras"
    result=model.calculate(pair,phase=1,deathstones=1,defeated={"Matador"},protagonist_level=30)
    assert result["result"]=="Matador" and result["status"]=="found" and result["deathstones_used"]==1
    assert model.calculate(pair,phase=1,deathstones=1,defeated={"Matador"},protagonist_level=29)["status"]=="blocked"
    assert model.calculate(pair,phase=3,deathstones=1,defeated={"Matador"},protagonist_level=1,new_game_plus=True)["status"]=="found"
    assert model.calculate(pair,phase=0,deathstones=1,defeated={"White Rider"})["result"]=="White Rider"

def test_explicit_sacrifice_xp_and_gate(model):
    pair=("Yatagarasu","Take-Mikazuchi")
    args=dict(sacrifice="Ame-no-Uzume",sacrifice_unlocked=True)
    assert model.calculate(pair,phase=7,**args)["status"]=="blocked"
    r=model.calculate(pair,phase=8,sacrifice_xp=11,**args)
    assert r["status"]=="found" and r["result"]=="Amaterasu"
    assert r["xp_gain"]=={"numerator":33,"denominator":2,"floor":16,"ceil":17}
    assert r["result_level"] is None
    r=model.calculate(pair,phase=8,sacrifice_xp=0,**args)
    assert r["result_level"]==r["result_base_level"]
    assert model.calculate(pair,phase=8,sacrifice="Ame-no-Uzume",sacrifice_unlocked=False)["status"]=="blocked"
    with pytest.raises(ValueError): model.calculate(pair,phase=8,sacrifice=pair[0])
    with pytest.raises(ValueError): model.calculate(pair,phase=9)

def test_sacrifice_specials_and_unlock(model):
    for p,sac,target in [(("Kin-Ki","Sui-Ki"),"Fuu-Ki","Ongyo-Ki"),(("Uriel","Raphael"),"Gabriel","Michael"),(("Michael","Angel"),"Loki","Metatron")]:
        result=model.calculate(p,phase=8,sacrifice=sac,unlocked={target})
        assert result["result"]==target and result["status"]=="found"
        assert model.calculate(p,phase=8,sacrifice=sac,unlocked=set())["status"]=="blocked"
    assert model.calculate(("Shadow","Erthys"),unlocked={"Sakahagi"})["result"]=="Sakahagi"

def test_reverse_paging_replay_and_progression(model):
    args=dict(phase=1,deathstones=1,defeated={"Matador"},unlocked=set(),mode="progression",lineage=("Kodama",))
    a=model.recipes_for("Matador",limit=7,**args)
    b=model.recipes_for("Matador",limit=7,offset=7,**args)
    assert a["total"]==b["total"] and a["total"]>=14
    assert a["truncated"] and len(a["recipes"])==len(b["recipes"])==7
    assert a["recipes"]!=b["recipes"]
    for row in a["recipes"]+b["recipes"]:
        assert "Kodama" not in row["ingredients"]
        assert all(model.names[n]["level"]<30 for n in row["ingredients"])
        direct=model.calculate(row["ingredients"],sacrifice=row["sacrifice"],**row["state"])
        assert direct["result"]==row["result"]=="Matador" and direct["status"]==row["status"]
    with pytest.raises(ValueError): model.recipes_for("Matador",limit=201)

def test_all_nine_fiend_phase_mapping(model):
    for row in model.rules["fiends"]:
        target=row["name"]
        phase=row["phases"][0]
        r=model.recipes_for(target,phase=phase,deathstones=1,defeated={target},include_sacrifice=False,limit=1)
        assert r["total"]>0
        assert r["recipes"][0]["deathstones_used"]==1
        assert model.recipes_for(target,phase=phase,deathstones=0,defeated={target},include_sacrifice=False,limit=1)["total"]==0

def test_curse_fiend_and_full_element_sacrifice(model):
    # Curse pair race is Night, normal pair is not assumed to be Night.
    found=model.recipes_for("Daisoujou",cursed=True,phase=8,deathstones=1,defeated={"Daisoujou"},include_sacrifice=False,limit=1)
    assert found["total"]>0
    assert found["recipes"][0]["kind"]=="fiend"
    p=next(p for p,r,race,k,_ in model._pair_index(False,None) if k=="element_rank" and race=="Night" and r not in p)
    ordinary=model.calculate(p,phase=8,deathstones=1,defeated={"Daisoujou"})
    assert ordinary["kind"]=="element_rank"
    third=next(n for n in model.ordered if n not in p and n!="Daisoujou" and model.names[n]["arcana"]!="Fiend")
    result=model.calculate(p,phase=8,deathstones=1,defeated={"Daisoujou"},sacrifice=third)
    assert result["result"]=="Daisoujou" and result["deathstones_used"]==1

def test_full_sacrifice_element_and_mitama_creation(model):
    p=next(p for p,r,race,k,_ in model._pair_index(False,None) if k=="same_race_element")
    q=next(p for p,r,race,k,_ in model._pair_index(False,None) if k=="mitama_pair")
    for pair in (p,q):
        third=next(n for n in model.ordered if n not in pair and n!=model.calculate(pair)["result"])
        res=model.calculate(pair,phase=8,sacrifice=third,sacrifice_xp=0)
        assert res["status"]=="found" and res["result"]==model.calculate(pair)["result"]
