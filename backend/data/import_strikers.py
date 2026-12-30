"""Offline Persona 5 Strikers fixed result-menu source import.

The compact upstream anchors are only a crosscheck of independently named
recipe rows, never a recipe generator for the shipped calculator.
"""
import argparse
import hashlib
import itertools
import json
from pathlib import Path
from collections import defaultdict

DIR=Path(__file__).resolve().parent
REV="3f1444fe8760c78ffe58a7c94e60a6a46bf5ef33"
BASE="https://raw.githubusercontent.com/aqiu384/megaten-fusion-tool/"+REV+"/"
PIN=BASE+"src/app/p5s/data/"
GW="https://gamewith.jp/p5s/article/show/"
GFAQ="https://gamefaqs.gamespot.com/ps4/262893-persona-5-strikers/faqs/79116/"
FR="https://www.jeuxvideo.com/wikis-soluce-astuces/"
SG="https://samurai-gamers.com/persona-5-scramble-p5s/"
REF_SHA="845267b5e4b04f83199207e7f64228623f44afb6acb7b0d5fbbd94645944ae67"
ADJ_SHA="baaf80f309d88de93da9384c954a1191c5b0e36c169b708e241b26861158fca4"
REQUIRED={"LICENSE.md","comp-config.json","demon-data.json","down-recipes.json","fusion-prereqs.json","pair-recipes.json","party-data.json","skill-data.json","special-recipes.json"}
RAW_AFF=("phy","gun","fir","ice","ele","win","psy","nuk","lig","dar")
AFFINITIES=("phys","gun","fire","ice","electric","wind","psy","nuclear","bless","curse")
SCHOOLS=(*AFFINITIES,"almighty","ailment","healing","support","passive")
ELEMENTS=dict(zip((*RAW_AFF,"alm","ail","rec","sup","pas"),SCHOOLS,strict=True))
CODES={"w":"weak_125","-":"neutral_100","s":"resist_50","n":"null","r":"repel_100","d":"drain_100"}
RAW_CODES={"w":6125,"-":5100,"s":4050,"n":3100,"r":2100,"d":1100}
ARCANA=("Fool","Magician","Priestess","Empress","Emperor","Hierophant","Lovers","Chariot","Justice","Hermit","Fortune","Strength","Hanged","Death","Temperance","Devil","Tower","Star","Moon","Sun","Judgement")
FEATURES={"traits":False,"treasures":False,"skill_cards":False,"heart_items":False,"theurgy":False,
          "strikers_fusion":True,"inheritance":False,"accidents":False,"persona_points":False,"accumulated_power":False,"combos":False}
SOURCE_ONLY=["skill_cards","combos","inheritance","accidents","persona_points","accumulated_power","party","enemy_only","jail_acquisition","unlock_conditions"]
AREAS={n:n+" Jail" for n in ("Shibuya","Sendai","Sapporo","Okinawa","Kyoto","Osaka")}|{"Abyss":"Jail of the Abyss","Final":"Tree of Life and Wisdom"}
UNLOCKS={"Black Frost":"Shibuya Jail","Seth":"Sendai Jail","King Frost":"Sapporo Jail","Mara":"Okinawa Jail",
         "Siegfried":"Kyoto Jail","Cerberus":"Osaka Jail","Metatron":"Tree of Life and Wisdom"}
STATS=["strength","magic","endurance","agility","luck"]

def require(ok,why):
    if not ok:raise ValueError(why)
def digest(b):return hashlib.sha256(b).hexdigest()
def inputs():
    folder=DIR/"raw_p5s";manifest=json.loads((DIR/"checksums_p5s.json").read_text("utf8"))
    require(manifest.keys()==REQUIRED,"Wrong P5S input manifest")
    raw={}
    for n,h in manifest.items():
        f=folder/n;require(f.resolve().is_relative_to(folder.resolve()),"Invalid path")
        b=f.read_bytes();require(digest(b)==h,"Changed licensed pin "+n)
        if n.endswith(".json"):raw[f.stem]=json.loads(b)
        else:require(b"public domain" in b,"Unexpected license")
    for filename,key,expected in (("p5s_reference.json","reference",REF_SHA),("p5s_recipe_adjudications.json","adjudication",ADJ_SHA)):
        b=(DIR/filename).read_bytes();require(digest(b)==expected,"Changed independent source")
        raw[key]=json.loads(b);require(raw[key]["edition"]=="p5s","Foreign reference")
    return raw

def source(key,url,status,notes,conflicts=""):
    require((status=="Conflicting")==bool(conflicts),"Unexpected status")
    return dict(id="p5s-"+key,url=url,imported="2026-12-29",status=status,notes=notes,conflicts=conflicts)

def provenance():
    s=source
    return [
      s("metadata",PIN+"comp-config.json","Partial","Persona 5 Strikers / Japanese Persona 5 Scramble, base Joker compendium. Distinct from P5 and Royal (fixed result-selected named ingredient minimum current levels). 21 collectible Arcana, ten source affinity response coefficients (weak125%, resist50%, etc; not absolute effect odds), 15 source skill schools. No traits, Treasure fusion, DLC Persona substitutions or ordinary formula."),
      s("rules",GW+"187306","Partial","67 targets, 352 explicitly source-checked target-selected fixed recipe rows. 346 fully named guide lines minus four duplicates, corrected three disagreements (one malformed row splits into two) and nine independently identified placeholders. Target selection matters: same ingredients can be available for several results. No general Arcana/rank formula or inferred unlisted alternatives. Checks named materials and individual minimum current levels only; no Joker level, story/save/stock, PP, yen, battle, RNG or acquisition guarantee."),
      s("personae",PIN+"demon-data.json","Partial","67 Joker Personas retained; 8 enemy-only Treasure rows and 9 separate party rows retained only in licensed raw sources. Exact full independent GameWith 67/67 Arcana and base level, GameFAQs in-game-screen-derived 67/67 affinity vectors and 66/67 five-stat vectors; Cu Chulainn disagreement recorded separately. Own version-only stat values, native skill links and combos."),
      s("ja",GW+"186036","Verified","All 67 exact Japanese display names matched by own edition Arcana/base level; stable canonical English pin identifiers retained."),
      s("stats",GFAQ+"persona-list","Conflicting","Full 67/67 base level and 66/67 stat vector independent direct PS4 guide matches. Cu Chulainn Agility40 retained: Japanese GameWith "+GW+"187708 and Kamigame https://kamigame.jp/P5S/%E3%83%9A%E3%83%AB%E3%82%BD%E3%83%8A/%E3%82%AF%E3%83%BC%E3%83%BB%E3%83%95%E3%83%BC%E3%83%AA%E3%83%B3.html independently give [40,32,40,40,32].","GameFAQs tabular Cu Chulainn Agility32 conflicts with pin40 and two Japanese original guide tables; selected40."),
      s("affinity",GFAQ+"persona-list","Conflicting","GameFAQs 67/67 complete affinity vectors agree pinned roster; Japanese independent https://11game.site/p5s-personalist/ matches 66/67. Raw coefficients retained, not actual status probability.","11game King Frost row displaces Fire weakness/Ice absorb to Gun/Fire. Actual PS4 table and PowerPyx https://www.powerpyx.com/persona-5-strikers-all-personas/ and Samurai King Frost individual guide corroborate Fire weakness, Ice absorb, Bless null; retain pin."),
      s("skills",PIN+"skill-data.json","Partial","214 native skill labels and 360 native learned links from own Strikers data. Independent PS4 "+GFAQ+"persona-database 161/161 exact explicit links (29 complete target schedules, 3 partial indexed target schedules). Raw cost encoded HP percent or SP above1000, passive no cost; one combo-only spell has no independently defined normal cost. Other tables/effects are source-backed, not all independently measured. No transferable claim or inherited-skill route."),
      s("combos",PIN+"demon-data.json","Partial","201 separate combo reference positions (3 each, 119 distinct labels), including Mara Maralagidyne combo-only (not a native learned slot or transferable skill). Combo execution/input, damage, exact current skill version and XP not simulated. Actual PS4 "+GFAQ+"persona-database distinguishes combo and learned skills."),
      s("recipes",GW+"187306","Verified","321 distinct named rows corroborated by the pinned Strikers compact evidence, including all 11 exact named source special recipes. Raw derived candidates are used solely as a comparison set. No formula expansion in published results; see independent factual source/adjudication rows."),
      s("extra-recipes",GFAQ+"persona-database","Conflicting","Actual PS4 and independent 2021 French guide exact same-Arcana and alternative routes: Arsene Bugs53+Legion34, Bicorn Kurama Tengu52+Naga44, Succubus Black Ooze33+Lilith54, Slime Cerberus57+Thor61; Cerberus Thor61+Yatagarasu58 and Mara Alice75+Yoshitsune78 established in French and Samurai individual/source guides. Target choice is explicit. Exact factual citations in p5s_recipe_adjudications.json.","Compressed pin omits six independently named alternatives; Samurai general guide Cerberus Thor81 conflicts with individual exact61 and both GameWith/French; selected61."),
      s("forneus",GFAQ+"persona-database","Conflicting","All 16 exact named Forneus pairs reported independently in PS4 GameFAQs and French "+FR+"1361955/arcane-du-pape.htm; Moon Succubus/Mothman/Black Ooze/Lilith at54, Hermit Bicorn/Arahabaki/Naga at51, Kurama Tengu at52. 12 corrected independent alternatives plus 4 exact pin rows.","Pinned expanded anchor and Samurai grouped guide use52 as the same threshold for all Hermit names; actual independently named rows use51 for lower three, retain exact individual minima."),
      s("minimum-conflicts",GFAQ+"persona-database","Conflicting","Independently confirmed Shiisaa Jack-o'-Lantern24+Mothman28 ("+FR+"1362023/arcane-du-chariot.htm) and Neko Shogun Mitra33+Succubus28 (direct GameFAQs); no below-base gate.","GameWith Shiisaa Jack-o'-Lantern28 vs pin/French24; Neko Shogun Mitra23 below base33 vs actual direct guide33. Corrected exact two source facts only."),
      s("mithras",FR+"1362463/arcane-du-soleil.htm","Conflicting","Two independent original exact Mithras rows: Jack-o'-Lantern24+Kaiwan30+Principality27 and Ganesha47+Okuninushi42.","GameWith malformed missing separator joined these as a five-ingredient row. No such five-ingredient combination imported."),
      s("named-placeholders",FR+"1361831/arcane-du-mat.htm","Conflicting","Nine source placeholder names individually independently confirmed: High Pixie Black Frost+Legion, Black Frost+Bugs; Legion Black Frost+Bugs; Bugs Black Frost+Lilith (French Fool); Setanta King Frost+Eligor or Okuninushi, Eligor King Frost+Okuninushi, Okuninushi King Frost+Queen Mab (French Emperor "+FR+"1361879/arcane-de-l-empereur.htm); Seth Mara72+Kurama Tengu52 (actual GameFAQs and Samurai individual).","Early GameWith guide left nine names as question marks. Do not infer identity merely from level. French Tower source typo for Seth names Koppa at52, not used; exact named actual PS4 and Samurai individual agree Kurama."),
      s("acquisitions",GW+"186036","Conflicting","41 documented possible direct Jail mask sources match own pin location; no guaranteed drops, exact floor, progression, encounter or new mask availability. Arsene starts owned separately. Only these same named location rows are modeled as conditional acquisition leaves.","GameWith lists Archangel in Sendai but raw pin does not designate a mask location; other guides differ, actual trophy checklist describes fusion-only. Do not assert direct acquisition for Archangel."),
      s("starter",SG+"persona-compendium-2/","Verified","Arsene is Joker's starting Persona (base Lv1), not a guaranteed reacquisition in actual player save. Direct source label only."),
      s("unlocks",SG+"post-game-features/","Partial","Seven collectible fusion unlocks require clearing respective Powerful Shadow requests for Black Frost, Seth, King Frost, Mara, Siegfried, Cerberus and post-game Metatron; Lucifer requires New Game Plus, unlocked after Reaper sequence. No request progression or unlock state simulated. "+PIN+"fusion-prereqs.json plus PowerPyx/PC Gamer corroborate."),
      s("source-only",GFAQ+"persona-and-the-velvet-room","Partial","Skill card, inheritance, combo execution, accumulated power, Persona Points, stat growth, fusion accidents, party Personas, enemy-only uncatchable Treasure, unlock conditions, and Jail acquisition are informational source scope; no numerical readiness or ordinary modern Skill Route. Raw P5S upstream module internally references P5 inheritance masks; these are deliberately not imported or used."),
    ]

def key(parts):return tuple(sorted(tuple(v) for v in parts))

def compact_evidence(raw,d):
    # Reconstruct the pin's compact candidate *comparison* set only,
    # never use any row not explicitly source-checked by reference.
    p=defaultdict(set)
    for t,rr in raw["special-recipes"].items():
        p[t].add(key([(x.rsplit(" ",1)[0],int(x.rsplit(" ",1)[1])) for x in rr]))
    for t,rs in raw["pair-recipes"].items():
        for r in rs:
            groups=[[(n,d[anchor]["lvl"]) for n,v in d.items() if v["race"]==d[anchor]["race"] and v["lvl"]<=d[anchor]["lvl"]] for anchor in r.split(" x ")]
            for choice in itertools.product(*groups):
                if len({n for n,lv in choice})==len(choice):p[t].add(key(choice))
    for t,v in d.items():
        if t in raw["special-recipes"]:continue
        higher=sorted([(n,dd["lvl"]) for n,dd in d.items() if dd["race"]==v["race"] and dd["lvl"]>v["lvl"]],key=lambda a:a[1])
        if higher:
            for h in higher[1:]:p[t].add(key([higher[0],h]))
            if t in raw["down-recipes"]:
                c=raw["down-recipes"][t][0];p[t].add(key([higher[0],(c,d[c]["lvl"])]))
    require(sum(map(len,p.values()))==478,"Changed compact source candidate evidence")
    return p

def recipes(raw,d):
    ref=raw["reference"];p=compact_evidence(raw,d)
    require(set(ref["gamewith_recipes"])==set(d),"Missing reference targets")
    named={t:{key(x) for x in xs} for t,xs in ref["gamewith_recipes"].items()}
    require(sum(map(len,ref["gamewith_recipes"].values()))==346 and sum(map(len,named.values()))==342 and len(ref["unparsed_recipes"])==9,"Changed source row count")
    result={t:{x:"p5s-recipes" for x in xs&p[t]} for t,xs in named.items()}
    rejected={(t,x) for t,xs in named.items() for x in xs-p[t]}
    require(sum(map(len,result.values()))==321 and len(rejected)==21,"Unreviewed source disagreement")
    adj=raw["adjudication"]["rows"];handled=set();placeholders=0
    require(len(adj)==31,"Unexpected adjudication count")
    for row in adj:
        t=row["result"];x=key(row["ingredients"]);k=row["kind"]
        require(t in d and row["sources"] and all(url.startswith("https://") for url in row["sources"]),"Invalid exact references")
        if k=="named_placeholder":
            placeholders+=1;sid="p5s-named-placeholders"
            require(x not in named[t],"Placeholder already named")
        else:
            old=key(row.get("replaces",row["ingredients"]));require((t,old) in rejected,"Unreviewed source correction")
            handled.add((t,old))
            sid="p5s-forneus" if t=="Forneus" else "p5s-minimum-conflicts" if k=="corrected_min" else "p5s-mithras" if k=="split" else "p5s-extra-recipes"
        require(x not in result[t],"Duplicate adjudicated row")
        result[t][x]=sid
    require(handled==rejected and placeholders==len(ref["unparsed_recipes"]),"Unresolved source rows")
    require(sum(map(len,result.values()))==352 and all(result.values()),"Changed modeled recipe count")
    for t,rs in result.items():
        species=set()
        for parts in rs:
            names=frozenset(n for n,lv in parts)
            require(2<=len(parts)<=5 and len(names)==len(parts) and t not in names and names<=d.keys(),"Invalid recipe identity")
            require(names not in species and all(type(lv) is int and d[n]["lvl"]<=lv<=99 for n,lv in parts),"Invalid exact minimum or duplicate target recipe")
            species.add(names)
    for t,rr in raw["special-recipes"].items():
        expected=key([(x.rsplit(" ",1)[0],int(x.rsplit(" ",1)[1])) for x in rr])
        require(expected in result[t],"Missing exact source fixed recipe")
    return {t:[dict(ingredients=[dict(name=n,min_level=lv) for n,lv in parts],source_id=sid)
               for parts,sid in sorted(rs.items())] for t,rs in sorted(result.items())}

def build(raw):
    conf=raw["comp-config"];ref=raw["reference"];d={n:v for n,v in raw["demon-data"].items() if v["race"]!="Treasure"};catalog=raw["skill-data"]
    require(tuple(conf["races"])==ARCANA+("Hope","Apostle","Treasure") and conf["resistCodes"]==RAW_CODES and tuple(conf["resistElems"])==RAW_AFF and conf["skillElems"]==["alm","ail","rec","sup","pas"],"Wrong Strikers profile")
    require(len(d)==67 and len(raw["demon-data"])==75 and len(raw["party-data"])==9 and len(catalog)==261 and {v["race"] for v in d.values()}==set(ARCANA),"Changed own roster")
    require(set(d)==set(ref["roster"])==set(ref["reference_stats"])==set(ref["reference_affinities"]),"Incomplete own reference")
    require(len(raw["pair-recipes"])==53 and len(raw["down-recipes"])==46 and len(raw["special-recipes"])==11 and len(raw["fusion-prereqs"])==16,"Changed compact input")
    require({n for n in raw["fusion-prereqs"] if n in d}==set(UNLOCKS)|{"Lucifer"},"Changed unlocks")
    stat_diff=set();aff_diff=set();area_diff=set()
    acquisitions={"Arsene":dict(area="Initial Persona",source_id="p5s-starter")}
    for n,row in d.items():
        jr=ref["roster"][n];sr=ref["reference_stats"][n]
        require(jr["arcana"]==row["race"] and jr["level"]==sr["level"]==row["lvl"] and bool(jr["ja"]),"Conflicting source identity")
        require(sr["affinity"]==row["resists"],"Unreviewed full affinity disagreement")
        if jr["location"]!=row.get("location"):area_diff.add(n)
        if sr["stats"]!=row["stats"]:stat_diff.add(n)
        if ref["reference_affinities"][n]!=row["resists"]:aff_diff.add(n)
        if row.get("location") and jr["location"]==row["location"]:
            acquisitions[n]=dict(area=AREAS[row["location"]],source_id="p5s-acquisitions")
    require(stat_diff=={"Cu Chulainn"} and ref["reference_stats"]["Cu Chulainn"]["stats"]==[40,32,40,32,32] and d["Cu Chulainn"]["stats"]==[40,32,40,40,32],"Unreviewed stat conflict")
    require(aff_diff=={"King Frost"} and ref["reference_affinities"]["King Frost"]=="-wd-----n-" and d["King Frost"]["resists"]=="--wd----n-","Unreviewed affinity conflict")
    require(area_diff=={"Archangel"} and len(acquisitions)==42,"Unreviewed acquisition conflict")
    known_links=ref["reference_native"]
    require(len(known_links)==32 and sum(map(len,known_links.values()))==161 and sum(rs==d[n]["skills"] for n,rs in known_links.items())==29,"Changed native reference coverage")
    for n,rs in known_links.items():require(all(d[n]["skills"].get(sk)==lv for sk,lv in rs.items()),"Conflicting source learned level")
    entities=[];used=set();native=set();combos=set();native_links=combo_links=0
    for name,row in sorted(d.items()):
        sk=row["skills"];co=row["combos"]
        require(all(k in catalog and type(lv) is int and 0<=lv<=99 for k,lv in sk.items()) and len(co)==3 and len(set(co))==3 and set(co)<=catalog.keys(),"Invalid learned or combo reference")
        require(len(row["stats"])==5 and all(type(v) is int and 1<=v<=99 for v in row["stats"]) and len(row["resists"])==10 and set(row["resists"])<=CODES.keys(),"Invalid base data")
        native.update(sk);combos.update(co);native_links+=len(sk);combo_links+=len(co);used.update(sk);used.update(co)
        sid="p5s-stats" if name=="Cu Chulainn" else "p5s-affinity" if name=="King Frost" else "p5s-personae"
        area=acquisitions.get(name,{}).get("area","")
        condition="";cids=[]
        if name in UNLOCKS:
            condition="Clear the corresponding Powerful Shadow Request and defeat "+name+" in "+UNLOCKS[name]+(" (post-game)." if name=="Metatron" else ".")
            cids=["p5s-unlocks"]
        elif name=="Lucifer":
            condition="New Game Plus only (after unlocking it through the post-game Reaper sequence).";cids=["p5s-unlocks"]
        entities.append(dict(name=name,arcana=row["race"],level=row["lvl"],stats=row["stats"],elems=list(row["resists"]),skills=sk,
             trait="",bonus_traits=[],inherits="",area=area,floor="",dlc=False,special=False,treasure=False,condition=condition,condition_source_ids=cids,
             source_id=sid,name_ja=ref["roster"][name]["ja"],name_ja_source_id="p5s-ja",
             p5s=dict(combo_skills=[dict(name=k,source_id="p5s-combos") for k in co])))
    require(len(native)==214 and native_links==360 and len(combos)==119 and combo_links==201 and combos-native=={"Maralagidyne"} and len(used)==215,"Changed native/combo coverage")
    skill_rows=[]
    for name in sorted(used):
        row=catalog[name];el=ELEMENTS[row["element"]];raw_cost=row.get("cost")
        if raw_cost:
            require(type(raw_cost) is int and raw_cost>0,"Invalid source cost")
            cost=str(raw_cost-1000)+" SP" if raw_cost>1000 else str(raw_cost)+"% HP"
        elif el=="passive":cost="Auto"
        else:require(name=="Maralagidyne","Unknown active cost");cost="Combo only"
        effect=(str(row["target"])+": " if row.get("target") else "")+row.get("effect","")
        skill_rows.append(dict(name=name,element=el,effect=effect,cost=cost,unique="",transferable=False,source_id="p5s-combos" if name=="Maralagidyne" else "p5s-skills"))
    meta=dict(default_persona="Arsene",affinity_elements=list(AFFINITIES),affinity_codes=CODES,skill_elements=list(SCHOOLS),features=FEATURES,source_only=SOURCE_ONLY,
              inheritance_scope="native_level_only",source_id="p5s-metadata",mechanics="strikers_fusion",stat_elements=STATS,learned_skill_basis="level",max_ingredients=0,strikers_max_ingredients=5)
    rules=dict(source_id="p5s-rules",metadata=meta,strikers_recipes=recipes(raw,d),strikers_acquisitions=dict(sorted(acquisitions.items())))
    return dict(edition="p5s",entities=entities,skills=skill_rows,sources=provenance(),specials=[],rules=rules)

def serialize(snapshot):return (json.dumps(snapshot,ensure_ascii=False,indent=2,sort_keys=True)+"\n").encode("utf8")
def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--check",action="store_true");args=parser.parse_args()
    payload=serialize(build(inputs()));dst=DIR/"p5s.json"
    if args.check:require(dst.read_bytes()==payload,"Snapshot differs from offline import")
    else:dst.write_bytes(payload)
    print("p5s",digest(payload),len(payload),"bytes", "checked" if args.check else "saved")
if __name__=="__main__":main()
