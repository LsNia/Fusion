"""Offline original Persona 3 PS2 (2006 JP/2007 NA), not FES or Portable."""
import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

DIR = Path(__file__).resolve().parent
RAW = DIR / "raw_p3"
TARGET = DIR / "p3.json"
EDITION = "p3"
IMPORTED = "2026-12-29"
REV = "3f1444fe8760c78ffe58a7c94e60a6a46bf5ef33"
REPO = "https://raw.githubusercontent.com/aqiu384/megaten-fusion-tool/" + REV + "/"
DAIHOUKO = "https://game.daihouko.com/persona/3/"
ATWIKI = "https://w.atwiki.jp/wiki10_persona3/pages/"
ART = "https://gamefaqs.gamespot.com/ps2/932312-shin-megami-tensei-persona-3/faqs/49926"
NEKO = "https://gamefaqs.gamespot.com/ps2/932312-shin-megami-tensei-persona-3/faqs/44370"
CHANGE = "https://gamefaqs.gamespot.com/boards/932312-shin-megami-tensei-persona-3/41548157"
REQUIRED = {"comp-config.json", "van-demon-data.json", "van-skill-data.json", "van-fusion-chart.json",
            "van-special-recipes.json", "pair-special-recipes.json", "van-demon-unlocks.json", "inheritance-types.json",
            "skill-effects.json", "LICENSE.md"}
REFERENCES = {"p3_reference.json": "a2de2d6dd4b9ee9577f447b9fb0381cb5304c47ec4f880967874382a0cb705b7",
              "p3_reference_recipes.json": "2dfec5691688438b685cee430e9df118076cc6f4f6b07b9259d09f7e0c731390"}
AFFINITIES = ("slash", "strike", "pierce", "fire", "ice", "electric", "wind", "light", "dark", "almighty")
SCHOOLS = (*AFFINITIES, "ailment", "healing", "support", "passive", "special")
ELEMENTS = dict(zip(("sla","str","pie","fir","ice","ele","win","lig","dar","alm","ail","rec","sup","pas","spe"), SCHOOLS, strict=True))
AFFINITY = {"-":"-", "w":"wk", "s":"rs", "n":"nu", "r":"rp", "d":"ab"}
AFFINITY_CODES = {"-":"neutral","wk":"weak","rs":"resist","nu":"null","rp":"repel","ab":"drain"}
ARCANA = ("Fool","Magician","Priestess","Empress","Emperor","Hierophant","Lovers","Chariot","Justice","Hermit",
          "Fortune","Strength","Hanged","Death","Temperance","Devil","Tower","Star","Moon","Sun","Judgement")
INHERIT_TYPES = ("slash","strike","pierce","fire","ice","elec","wind","light","dark","lidark","ailment","recovery","all")
FEATURES = dict.fromkeys(("traits","treasures","skill_cards","heart_items","theurgy","fusion_forecast",
                         "accidents","randomized_inheritance","fusion_spells"), False)
SOURCE_ONLY = ["heart_items","accidents","randomized_inheritance","fusion_spells"]
BOUNDARIES = ["mixed_triangle_top_operand"]
FUSION_SPELL_SENTINEL = 3883
# Exact original source spell costs from independent DAIHOUKO 135.html and ATWiki 19.html.
COST_CONTROLS = {"Agi":1003,"Agilao":1006,"Agidyne":1012,"Maragi":1006,"Maragion":1012,"Maragidyne":1024,
                 "Ragnarok":1030,"Bufu":1004,"Bufula":1008,"Bufudyne":1016,"Mabufu":1008,"Mabufula":1016,"Mabufudyne":1032,
                 "Niflheim":1032,"Zio":1004,"Zionga":1008,"Ziodyne":1016,"Mazio":1008,"Mazionga":1016,"Maziodyne":1032,
                 "Thunder Reign":1032,"Garu":1003,"Garula":1006,"Garudyne":1012,"Magaru":1006,"Magarula":1012,"Magarudyne":1024,
                 "Panta Rhei":1030,"Megido":1045,"Megidola":1065,"Megidolaon":1085,"Black Viper":1060,"Morning Star":1080,
                 "Hama":1006,"Mahama":1012,"Hamaon":1012,"Mahamaon":1024,"Samsara":1035,"Mudo":1006,"Mamudo":1012,
                 "Mudo Boost":0,"Mudoon":1012,"Mamudoon":1024,"Die for Me!":1035,"Trafuri":1025}
# Mudo Boost is a passive demonstrated in the source roster; no action cost.

def require(valid, message):
    if not valid:
        raise ValueError(message)

def source_url(path):
    return REPO + ("" if path == "LICENSE.md" else "src/app/compendium/data/" if path == "skill-effects.json" else "src/app/p3/data/") + path

def source(key, file, status, notes, conflicts=""):
    require((status == "Conflicting") == bool(conflicts), f"Invalid conflict status for {key}")
    return {"id":key,"url":file if file.startswith("https://") else source_url(file),
            "imported":IMPORTED,"status":status,"notes":notes,"conflicts":conflicts}

def inputs():
    manifest = json.loads((DIR/"checksums_p3.json").read_text(encoding="utf-8"))
    require(manifest.keys() == REQUIRED, "Unexpected P3 source manifest")
    raw={}
    for path, digest in manifest.items():
        file=RAW/path
        require(file.resolve().is_relative_to(RAW.resolve()), "Invalid P3 raw path")
        b=file.read_bytes()
        require(hashlib.sha256(b).hexdigest()==digest, f"Unexpected P3 source bytes {path}")
        if path.endswith(".json"): raw[file.stem]=json.loads(b)
        else: require(b"public domain" in b, "Unexpected source data license")
    for path,digest in REFERENCES.items():
        b=(DIR/path).read_bytes()
        require(hashlib.sha256(b).hexdigest()==digest, f"Unexpected P3 reference bytes {path}")
        reference=json.loads(b)
        require(reference["edition"]==EDITION, "Foreign reference edition")
        raw[Path(path).stem]=reference
    return raw

def fusion_data(raw):
    chart=raw["van-fusion-chart"]
    ref=raw["p3_reference"]; roster=raw["van-demon-data"]
    require(tuple(chart["races"])==ARCANA and len(chart["table"])==21, "Unexpected P3 chart")
    arc={a:{a:a} for a in ARCANA}; triangle={a:{a:a} for a in ARCANA}
    for i,a in enumerate(ARCANA):
        row=chart["table"][i]
        require(len(row)==21 and row[i]==a, "Invalid P3 chart row")
        for j,b in enumerate(ARCANA):
            if i==j: continue
            cell=row[j]; table=arc if i<j else triangle
            if cell=="-":
                require(i<j,"Unexpected P3 triangle prohibition")
                continue
            require(cell in ARCANA, "Foreign P3 arcana")
            table[a][b]=table[b][a]=cell
    require(sum(map(len,arc.values()))==357 and sum(map(len,triangle.values()))==441,"Changed P3 chart dimensions")
    require(arc==ref["normal_chart"],"Independent P3 normal chart mismatch")
    differences=[(a,b,ref["triangle_chart"][a].get(b),triangle[a].get(b)) for a in ARCANA for b in ARCANA if ref["triangle_chart"][a].get(b)!=triangle[a].get(b)]
    require(differences==[("Sun","Tower","Sun","Moon")] and ref["chart_conflicts"]==[["triangle","Sun","Tower","Sun","Moon"]], "Unreviewed P3 triple disagreement")
    config=raw["comp-config"]
    require(tuple(config["races"])==(*ARCANA,"Aeon") and tuple(ELEMENTS[e] for e in config["resistElems"])==AFFINITIES and config["skillElems"]==["ail","rec","sup","spe","pas"],"Unexpected shared P3 config")
    masks=raw["inheritance-types"]
    require(tuple(masks["inherits"])==INHERIT_TYPES and masks["elems"]==["sla","str","pie","fir","ice","ele","win","lig","dar","alm","ail","rec","sup","spa","spb"],"P3 inheritance identity changed")
    inheritance={}
    for kind, ratios in zip(INHERIT_TYPES,masks["ratios"],strict=True):
        require(len(ratios)==15 and all(type(v) is int and v>=0 for v in ratios),f"Malformed P3 ratio row {kind}")
        allowed={ELEMENTS[e] for e,v in zip(masks["elems"][:13],ratios[:13],strict=True) if v}
        if kind=="recovery": allowed.discard("dark") # one genuine unresolved source conflict, conservative exclusion
        inheritance[kind]=[e for e in SCHOOLS if e in allowed|{"passive"}]
    require({p["inherits"] for p in roster.values()}==set(INHERIT_TYPES),"P3 used class set changed")
    require(not set(raw["van-special-recipes"])&set(raw["pair-special-recipes"]),"Duplicate special result")
    combined={**raw["van-special-recipes"],**raw["pair-special-recipes"]}; specials=[]; seen=set()
    require(len(combined)==18 and set(combined)==set(ref["specials"]),"P3 special set count changed")
    for n, ingredients in combined.items():
        key=frozenset(ingredients)
        require(n in roster and n not in key and key<=roster.keys() and 2<=len(key)==len(ingredients)<=6 and key not in seen and key==frozenset(ref["specials"][n]["ingredients"]),f"P3 special mismatch {n}")
        seen.add(key); specials.append(dict(result=n,ingredients=ingredients,source_id="p3-special"))
    require(set(combined["Beelzebub"])=={"Lilim","Vetala","Incubus","Succubus","Lilith","Abaddon"},"Original Beelzebub must not use FES ingredients")
    require(Counter(len(s["ingredients"]) for s in specials)=={2:2,3:1,4:8,5:4,6:3},"P3 special sizes changed")
    metadata={"default_persona":"Orpheus","affinity_elements":list(AFFINITIES),"affinity_codes":AFFINITY_CODES,
              "skill_elements":list(SCHOOLS),"features":FEATURES,"max_ingredients":6,
              "inheritance_scope":"ordinary_native_donor","source_only":SOURCE_ONLY,"source_id":"p3-metadata"}
    return {"source_id":"p3-rules","arcana":arc,"triangle":triangle,"arcana_order":list(ARCANA),
            "unverified_boundaries":BOUNDARIES,"treasure":{},"inheritance":inheritance,"metadata":metadata}, specials

def entities(raw,specials,sources):
    roster=raw["van-demon-data"]; ref=raw["p3_reference"]; jp=ref["roster"]; second=ref["atwiki_numeric_partial"]
    require(len(roster)==145 and roster.keys()==jp.keys() and len({(p["race"],p["lvl"]) for p in roster.values()})==145, "P3 roster mismatch")
    blocks={b["category"]:b for b in raw["van-demon-unlocks"]}
    require({k:len(v["conditions"]) for k,v in blocks.items()}=={"Story Progression":6,"Maxed Social Link":21} and all(b["unlocked"] is True for b in blocks.values()),"P3 unlocks changed")
    unlocks={n:c for b in blocks.values() for n,c in b["conditions"].items()}
    require(set(unlocks)<=roster.keys(),"Invalid P3 unlock name")
    fixed={s["result"] for s in specials}; result=[]; counts=Counter(); spell_counts=Counter(); flags=defaultdict(set)
    for n,p in roster.items():
        j=jp[n]; a=second.get(n)
        require(j["arcana"]==p["race"] in ARCANA and j["level"]==p["lvl"] and j["name_ja"],f"P3 identity mismatch {n}")
        require(len(p["stats"])==5 and all(type(v) is int and 1<=v<=99 for v in p["stats"]) and
                1<=p["lvl"]<=90 and len(p["resists"])==10 and p["resists"][-1]=="-" and set(p["resists"])<=AFFINITY.keys() and p["inherits"] in INHERIT_TYPES,f"Invalid P3 entity {n}")
        counts.update(p["resists"])
        learned={}
        for k,lv in p["skills"].items():
            if lv==FUSION_SPELL_SENTINEL:
                spell_counts[k]+=1; continue
            if lv in (.1,.2,.3): learned[k]=0
            else:
                require(type(lv) is int and p["lvl"]<lv<=99,f"Invalid P3 skill level {n}/{k}")
                learned[k]=lv
        require(1<=len(learned)<=7 and sorted(learned.values())==sorted(j["learned_ja"].values()),f"P3 independent native schedule mismatch {n}")
        conflicts=[]
        if p["resists"]!=j["resists"]:
            flags["dai_aff"].add(n); conflicts.append(f"Daihouko displayed affinity {j['resists']} vs pinned original {p['resists']}; Kali Wind weak / Slash null directly corroborated by original Arthellinus and documented original-to-FES change {CHANGE}.")
        if a:
            if None not in a["stats"] and p["stats"]!=a["stats"]:
                flags["atwiki_stats"].add(n);conflicts.append(f"Japanese ATWiki stats {a['stats']} vs pinned NA original {p['stats']}. Selected pinned NA source; independent contemporary original guide corroborates checked vectors, not every row, and JP guide may differ by edition/region or contain errors.")
            if p["resists"]!=a["resists"]:
                flags["atwiki_aff"].add(n);conflicts.append(f"ATWiki affinity {a['resists']} vs pinned original {p['resists']}; independent original Daihouko roster supports pinned except Kali (original guide and documented FES change support original Wind weakness).")
            if p["inherits"]!=a["inherits"]:
                flags["atwiki_mask"].add(n);conflicts.append(f"ATWiki class {a['inherits']} vs pinned original {p['inherits']}; Horus original Light class selected pending exact independent game check.")
        sid="p3-personae"
        if conflicts:
            sid="p3-persona-"+n
            sources.append(source(sid,"van-demon-data.json","Conflicting",
                "Original PS2 source disagreements; compare factual p3_reference.json. Original NA guide "+ART+"; Japanese independent "+DAIHOUKO+"143.html; original ATWiki "+ATWIKI+str(a["source_page"] if a else 77)+". No FES or Portable fields adopted.","; ".join(conflicts)))
        condition=unlocks.get(n,"")
        result.append(dict(name=n,name_ja=j["name_ja"],name_ja_source_id="p3-ja",arcana=p["race"],level=p["lvl"],
                           stats=p["stats"],elems=[AFFINITY[v] for v in p["resists"]],skills=learned,trait="",bonus_traits=[],
                           inherits=p["inherits"],area="",floor="",dlc=False,special=n in fixed,treasure=False,condition=condition,
                           condition_source_ids=["p3-unlocks"] if condition else [],source_id=sid))
    require(flags["dai_aff"]=={"Kali"} and flags["atwiki_aff"]=={"Siegfried","Kali","Valkyrie","Berith","Horus"} and flags["atwiki_mask"]=={"Horus"} and len(flags["atwiki_stats"])==93,"P3 source conflicts changed")
    require(counts=={"-":1030,"w":149,"s":145,"n":88,"r":25,"d":13},"P3 affinity counts changed")
    require(len(spell_counts)==18 and set(spell_counts.values())=={2} and sum(len(r["skills"]) for r in result)==867,"P3 native/spell split changed")
    return sorted(result,key=lambda r:(r["level"],r["name"]))

def number_text(value):
    return format(value,"g") if isinstance(value,float) else str(value)

def effect_text(row,templates):
    rank,cost,power,min_hits,max_hits,acc,crit,mod=row["b"]
    effect,cond,card=row["c"]
    cond_str=templates[cond[3:]] if cond.startswith("FMT") else cond
    mod_str=number_text(mod if mod<1000 else (int(mod)-1000)/100)
    pieces=[f"√{power} pwr" if power else "",
            f"{min_hits}-{max_hits} hits" if min_hits!=max_hits else f"{max_hits} hits" if max_hits>=2 else "",
            f"{acc}% acc" if acc and not 90<=acc<=110 else "", f"{crit}% crit" if crit>5 else "",
            "" if cond=="-" else cond_str.replace("$1",mod_str).replace("$2",effect)]
    out=", ".join(x for x in pieces if x)
    require(not any(x in out for x in ("$1","$2","FMT")),f"P3 skill effect unresolved {row['a'][0]}")
    if not out.startswith("x"):out=out[:1].upper()+out[1:]
    target=row["a"][2]
    return (target+": "+out) if target!="-" and out else out or (target if target!="-" else "")

def skill_rows(raw,roster):
    base=raw["van-skill-data"]; catalog={s["a"][0]:s for s in base.values()}
    require(len(base)==479 and len(catalog)==479,"P3 raw skill identity changed")
    donors=defaultdict(set)
    for p in roster:
        for n in p["skills"]: donors[n].add(p["name"])
    require(len(donors)==247 and donors.keys()<=catalog.keys(),"P3 ordinary native skill count changed")
    require(all(n in donors and catalog[n]["b"][1]==v for n,v in COST_CONTROLS.items()),"Original P3 independent attack cost mismatch")
    result=[]
    for n,natural in sorted(donors.items()):
        row=catalog[n]
        require(len(row["a"])==3 and len(row["b"])==8 and len(row["c"])==3 and row["a"][1] in ELEMENTS and
                type(row["b"][0]) in (int,float) and 1<=row["b"][0]<=9 and row["b"][0]*2==int(row["b"][0]*2) and
                type(row["b"][1]) is int and 0<=row["b"][1]<2000 and row["b"][1]!=1000,f"Invalid original P3 skill {n}")
        rank,cost=row["b"][:2]
        # Rank9 is rare but not an exclusive flag. Only the unsupported special-school
        # transfer is conservatively excluded; genuine Trafuri native acquisition remains.
        transferable=n!="Trafuri"
        cost_text=f"{cost-1000} SP" if cost>1000 else f"{cost}% HP" if cost else ""
        result.append(dict(name=n,element=ELEMENTS[row["a"][1]],effect=effect_text(row,raw["skill-effects"]),cost=cost_text,
                           unique="",transferable=transferable,source_id="p3-trafuri" if n=="Trafuri" else "p3-skills"))
    require({r["name"] for r in result if r["element"]=="special"}=={"Trafuri"} and donors["Trafuri"]=={"Black Frost","Orobas","Pixie","Sati"} and sum(s["transferable"] for s in result)==246,"P3 special-school scope changed")
    return result

def build(raw):
    sources=[
        source("p3-metadata","comp-config.json","Verified","Original P3 PS2 dedicated VAN module configuration; 21 arcana, 10 ordered affinities and standard six observed codes, max6 materials. Native ordinary donor eligibility, no manually selected random outcome. Source-only Heart items, paired fusion spells, accidents and randomized inheritance."),
        source("p3-personae","van-demon-data.json","Partial","145 original player Persona identities and 867 native ordinary skill links; independent original Game Daihouko "+DAIHOUKO+"143.html agrees all IDs/JA/level and native level multisets, affinities 144/145. Stats from NA pinned, independent contemporary original Arthellinus "+ART+" corroborates checked vectors; 118 usable partial Japanese AtWiki vectors of which 93 conflict, recorded individually. No party/enemy/FES/Portable entries or hardware check."),
        source("p3-ja",DAIHOUKO+"143.html","Verified","Japanese display names matched by unique original Arcana/base level for all 145; canonical English IDs unchanged. Native skill level multiset checked but no inferred localized skill IDs."),
        source("p3-skills","van-skill-data.json","Partial",f"247 native ordinary labels only. {len(COST_CONTROLS)} representative original SP/passive costs cross-checked against "+DAIHOUKO+"135.html and "+ATWIKI+"19.html. Encoded HP percentage/SP and pinned shared skill effect format (square-root power, not actual dealt damage); native rank 1–9, rank9 alone is not exclusive. No card acquisition, mutation, probability or player-state promise."),
        source("p3-trafuri","van-skill-data.json","Partial","Genuine original Special school Trafuri (トラフーリ, 25 SP, guaranteed escape when permitted), native Black Frost37/Orobas31/Pixie8/Sati25; "+ATWIKI+"19.html. Pinned mask has no ordinary special category; no original concrete transfer proof, conservatively native-only for modeled routes, not a game-wide impossibility."),
        source("p3-inheritance","inheritance-types.json","Conflicting","13 original masks, all 15 raw columns intact. Eligibility uses positive first 13 ordinary school ratios plus passive; source weights/rarity and special columns not simulated. Contemporary original Arthellinus "+ART+" and original Japanese "+ATWIKI+"63.html support masks apart from Recovery/Dark. All result native skills must be acquired naturally in Skill Route.","Recovery/Dark: pinned and Arthellinus permit; original JP ATWiki marks forbidden. Conservative exclude Dark for Recovery, not assertion impossible. Trafuri Special stays native-only pending original transfer evidence."),
        source("p3-rules","van-fusion-chart.json","Conflicting","Original normal chart 231/231 unordered incl diag; triangle 231/231 canonical half. Symmetric Tower/Sun->Moon independently verified in original Aug 2006 ATWiki "+ATWIKI+"95.html (Daihouko reverse directed typo). All unlocks assumed; ordinary same-arc rank-down/up; mixed base-level thresholds, current triangle lead and earlier-arcana tie, exclude operands, saturate nonoperand supported original. 195/200 concrete source examples match base; 3 more match raised leader, 2 guide mismatches retained. 8522 ordinary pairs +424267 trios +18 fixed = 432807 modeled base-order recipes; source-based, not hardware.","Daihouko triangle reverse Sun->Tower says Sun but canonical and 2006 chart say Moon. Mixed-triangle upper rank equal to input remains unverified: 5138 base triples blocked (14946 possible raised lead scenarios on 13792 sets); no guessed result or reverse edge. Distinct from confirmed nonoperand overflow; source example Seiryuu from Naga Raja+King Frost contradicts current same-arc rule (Take-Mikazuchi), and Seiten Taisei from Garuda+Seth+Horus gives Chi You at base, other leads unverified."),
        source("p3-reference-recipes",DAIHOUKO+"139.html","Partial","200 factual original guide examples across all145 targets, spelling aliases normalized, one wrong Valkyrie arcana label retained. Tests distinguish raised lead and two mismatches rather than force guide examples; not exhaustive or own hardware verification."),
        source("p3-special","van-special-recipes.json","Conflicting","All 18 fixed sets (max6) match independent original "+DAIHOUKO+"160.html with name variants. Beelzebub six original Lilim/Vetala/Incubus/Succubus/Lilith/Abaddon also supported original "+NEKO+" and "+ART+"; 4–6 spreads unlocked Sept21; assume unlocks. Norn, Shiva and Messiah use separate pinned pair-special file.","AtWiki "+ATWIKI+"63.html lists FES-like Baal Zebul/Pazuzu Beelzebub, not in original145 roster; keep original-only six."),
        source("p3-unlocks","van-demon-unlocks.json","Verified","6 Elizabeth request unlocks +21 max Social Link conditions match original "+ATWIKI+"63.html and original group guide. All unlocked scenario, actual save/game date/player level not read. 4–6 spread Sept21 shared global rule."),
        source("p3-source-only",ATWIKI+"63.html","Partial","Original randomized skill inheritance (possible eligible set, not selected/guaranteed). Paired fusion spells are separate combat actions: sentinel3883 36 raw links for18 pairs excluded; Heart item 29 raw markers source-only, no ordinary skill/spell capacity or item reward simulation. Raw cardlvl/skill c[2] shared later-era data not available as original skill cards. No weapon fusion FES, mutation or accidents, price or actual game save verification."),
    ]
    rules,specials=fusion_data(raw)
    roster=entities(raw,specials,sources)
    skills=skill_rows(raw,roster)
    rec=raw["p3_reference_recipes"]["recipes"]
    require(len(rec)==200 and {r["result"] for r in rec}=={p["name"] for p in roster},"P3 independent recipe examples changed")
    require(len({s["id"] for s in sources})==len(sources),"Duplicate source IDs")
    return dict(edition=EDITION,entities=roster,skills=skills,specials=specials,sources=sources,rules=rules)

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check",action="store_true",help="compare without rewriting p3.json")
    args=parser.parse_args()
    snapshot=build(inputs())
    content=json.dumps(snapshot,ensure_ascii=False,indent=2)+"\n"
    if args.check: require(TARGET.read_text(encoding="utf-8")==content,"Outdated p3.json")
    else: TARGET.write_text(content,encoding="utf-8",newline="\n")
    for section in ("entities","skills","specials","sources"):print(f"{section}: {len(snapshot[section])}")
    print("Conflicting records:",sum(s["status"]=="Conflicting" for s in snapshot["sources"]))
