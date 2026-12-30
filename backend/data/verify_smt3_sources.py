"""Private SMT III factual source reconciliation; no network or SQL."""
from pathlib import Path
import hashlib
import json
from collections import Counter

DATA=Path(__file__).resolve().parent
RAW=DATA/"raw_smt3"
def read(path):
    return json.loads(path.read_text(encoding="utf-8"))
def verify():
    hashes=read(DATA/"checksums_smt3.json")
    assert set(hashes)=={f.name for f in RAW.iterdir() if f.is_file()}
    for name,value in hashes.items():
        assert hashlib.sha256((RAW/name).read_bytes()).hexdigest()==value
    data=read(DATA/"smt3.json"); raw=read(RAW/"demon-data.json")
    expected={n for n,d in raw.items() if d["race"] not in {"Broker","D-Fiend","Summoner"}}
    assert {e["name"] for e in data["entities"]}==expected
    code=dict(zip("-wsnrd",["-","wk","rs","nu","rp","ab"]))
    for e in data["entities"]:
        d=raw[e["name"]]
        assert (e["arcana"],e["level"],e["stats"],e["smt3"])==(d["race"],d["lvl"],d["stats"][2:],{"hp":d["stats"][0],"mp":d["stats"][1]})
        assert e["skills"]=={k:int(v) for k,v in d["skills"].items()}
        assert e["elems"]==[code[c] for c in d["resists"]]
    roster=read(DATA/"smt3_reference_roster.json")
    by_name={e["name"]:e for e in data["entities"]}
    assert {e["name"]:e["name_ja"] for e in data["entities"]}==roster["name_ja"]
    assert len(set(row["name"] for row in roster["ja_core_rows"]))==168
    for row in roster["ja_core_rows"]:
        e=by_name[row["name"]]
        assert (e["level"],e["stats"],e["smt3"]["hp"],e["smt3"]["mp"])==(row["level"],row["stats"],row["hp"],row["mp"])
    chart=read(RAW/"fusion-chart.json"); ref=read(DATA/"smt3_reference_chart.json")
    assert chart["races"]==ref["races"]
    conflicts=[]; count=0
    for i,r in enumerate(chart["races"]):
        for j,c in enumerate(chart["races"][:i+1]):
            a,b=chart["table"][i][j], ref["upper_triangle"][j][i-j]
            model=data["rules"]["arcana"][r].get(c)
            if a==b:
                count+=1
                assert model==(None if a=="-" else a)
            else:
                conflicts.append((r,c,a,b)); assert model is None
            assert data["rules"]["arcana"][c].get(r)==model
    assert count==459 and len(conflicts)==6
    print(f"{len(expected)} distinct demons, {count}/465 agreeing race cells; {len(conflicts)} excluded")
    for x in conflicts: print(*x)
if __name__=="__main__": verify()
