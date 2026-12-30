'''Reproducible, edition-specific FES Journey and Portable imports, offline.'''
import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
try:
    from .import_p3 import (require, source_url, source, effect_text, AFFINITIES,
        SCHOOLS, ELEMENTS, AFFINITY, AFFINITY_CODES, INHERIT_TYPES, FEATURES)
except ImportError:
    from import_p3 import (require, source_url, source, effect_text, AFFINITIES,
        SCHOOLS, ELEMENTS, AFFINITY, AFFINITY_CODES, INHERIT_TYPES, FEATURES)

DIR=Path(__file__).resolve().parent
ARCANA=("Fool","Magician","Priestess","Empress","Emperor","Hierophant","Lovers","Chariot","Justice","Hermit",
        "Fortune","Strength","Hanged","Death","Temperance","Devil","Tower","Star","Moon","Sun","Judgement","Aeon")
COMMON={"comp-config.json","van-demon-data.json","van-skill-data.json","van-special-recipes.json",
        "pair-special-recipes.json","inheritance-types.json","skill-effects.json","LICENSE.md",
        "fes-demon-data.json","fes-skill-data.json","fes-fusion-chart.json","fes-special-recipes.json","fes-demon-unlocks.json"}
PROFILES={
    "p3-fes":{"folder":"p3_fes","guide":"3fes","count":169,"skills":255,"links":1022,"references":217,
        "affinity":{"-":1172,"s":187,"w":180,"n":104,"r":32,"d":15},
        "rank0":{"Maralagidyne","Vorpal Blade","Weary Thrust"},
        "ref_hashes":("0c6b650d55009790e0c942a810932b56a5d1492fac5a4a0aa9ae3b66314886b3",
                      "b0cc59081fc840900acc89078c80a65f3ba6748f56e60988342f5e4d6a13fdde")},
    "p3p":{"folder":"p3p","guide":"3p","count":173,"skills":251,"links":1050,"references":350,
        "affinity":{"-":1199,"s":191,"w":184,"n":109,"r":32,"d":15},
        "rank0":{"Black Viper","Die for Me!","Heaven's Blade","Magic Skill Up","Maralagidyne","Weapons Master","Weary Thrust"},
        "ref_hashes":("73739ce35e299f178a9d17279cd3de48e6cb21a6dc72bc3575b07b1a7bf580a8",
                      "54eac4b8630ae5af17180079223f479e621c1152cda15b63be4fd5ce7e1561f1")},
}
# Explicit known source-disputed cells, both orientations withheld. Keep raw chart as evidence.
UNVERIFIED_TRIANGLE=[["Emperor","Fool"],["Fool","Justice"],["Fool","Temperance"]]
UNVERIFIED_BOUNDARIES=["mixed_triangle_top_operand"]
ORDINARY_SPECIALS=["Orpheus Telos"]
TELOS=["Asura","Thanatos","Messiah","Chi You","Metatron","Helel"]
ATWIKI="https://w.atwiki.jp/wiki10_persona3/pages/"
MW="https://persona.mtwildwood.net/"
GFES="https://gamefaqs.gamespot.com/ps2/937269-shin-megami-tensei-persona-3-fes/"
GP="https://gamefaqs.gamespot.com/psp/971508-shin-megami-tensei-persona-3-portable/"
PCARDS="https://p3p.ghostlight.uk.com/manuals/EN_Manual_DL.pdf#page=15"
WAZAP="https://wazap.com/cheat/"
WAZAP_SUN=WAZAP+"%E3%83%9A%E3%83%AB%E3%82%BD%E3%83%8A%E5%90%88%E4%BD%93%E7%B4%A0%E6%9D%90%E4%BE%8B%2B%E3%80%8E%E6%9C%88%2B%E3%80%9C%2B%E5%AF%A9%E5%88%A4%E3%80%8F/492235/"
SOURCE_ONLY=["heart_items","accidents","randomized_inheritance","fusion_spells","weapon_fusion"]
# Representative factual costs independently compared with FES ATWiki357 / P3P Daihouko135.
# The special Samsara/Die for Me! cost discrepancies are recorded separately.
COST_CONTROLS={"Agi":1003,"Agilao":1006,"Agidyne":1012,"Maragi":1006,"Maragion":1012,"Maragidyne":1024,
              "Ragnarok":1030,"Maralagidyne":1032,"Bufu":1004,"Bufula":1008,"Bufudyne":1016,"Mabufu":1008,
              "Mabufula":1016,"Mabufudyne":1032,"Niflheim":1032,"Zio":1004,"Zionga":1008,"Ziodyne":1016,
              "Mazio":1008,"Mazionga":1016,"Maziodyne":1032,"Thunder Reign":1032,"Garu":1003,"Garula":1006,
              "Garudyne":1012,"Magaru":1006,"Magarula":1012,"Magarudyne":1024,"Panta Rhei":1030,
              "Megido":1045,"Megidola":1065,"Megidolaon":1085,"Black Viper":1060,"Morning Star":1080,
              "Hama":1006,"Hamaon":1012,"Mahama":1012,"Mahamaon":1024,"Mudo":1006,"Mudoon":1012,
              "Mamudo":1012,"Mamudoon":1024}

def guide(edition):
    return "https://game.daihouko.com/persona/"+PROFILES[edition]["guide"]+"/"

def inputs(edition):
    profile=PROFILES[edition]; folder=profile["folder"]; raw_dir=DIR/("raw_"+folder)
    manifest=json.loads((DIR/("checksums_"+folder+".json")).read_text(encoding="utf-8"))
    required=COMMON|({"p3p-demon-data.json","p3p-skill-data.json"} if edition=="p3p" else set())
    require(manifest.keys()==required,"Incorrect "+edition+" manifest")
    raw={}
    for filename,digest in manifest.items():
        path=raw_dir/filename
        require(path.resolve().is_relative_to(raw_dir.resolve()),"Invalid source path")
        b=path.read_bytes()
        require(hashlib.sha256(b).hexdigest()==digest,"Changed source: "+filename)
        if filename.endswith(".json"):raw[path.stem]=json.loads(b)
        else: require(b"public domain" in b,"Unexpected source license")
    for suffix,digest in zip(("_reference","_reference_recipes"),profile["ref_hashes"],strict=True):
        path=DIR/(folder+suffix+".json")
        b=path.read_bytes()
        require(hashlib.sha256(b).hexdigest()==digest,"Changed reference: "+path.name)
        ref=json.loads(b);require(ref["edition"]==edition,"Foreign reference edition")
        raw[suffix]=ref
    return raw

def raw_roster(raw,edition):
    base={**raw["van-demon-data"],**raw["fes-demon-data"]}
    require(len(base)==169,"Changed FES overlay roster")
    # Match the underlying original module's Portable NOFS overlay explicitly:
    # drop paired combat-spell sentinel links before applying Portable replacements.
    if edition=="p3p":
        base={n:{**p,"skills":{s:l for s,l in p["skills"].items() if l!=3883}} for n,p in base.items()}
        base.update(raw["p3p-demon-data"])
    require(len(base)==PROFILES[edition]["count"],"Wrong edition roster")
    return base

def fusion_data(raw,edition,roster):
    chart=raw["fes-fusion-chart"];ref=raw["_reference"]
    require(tuple(chart["races"])==ARCANA and len(chart["table"])==22,"Changed own chart")
    arc={a:{a:a} for a in ARCANA};tri={a:{a:a} for a in ARCANA}
    for i,a in enumerate(ARCANA):
        row=chart["table"][i];require(len(row)==22 and row[i]==a,"Invalid chart row")
        for j,b in enumerate(ARCANA):
            if i==j: continue
            c=row[j]
            if c=="-":
                require(i<j,"Unexpected triangle prohibition")
                continue
            require(c in ARCANA,"Foreign arcana")
            table=arc if i<j else tri;table[a][b]=table[b][a]=c
    require(arc==ref["normal_chart"] and sum(map(len,arc.values()))==388 and sum(map(len,tri.values()))==484,
            "Independent chart mismatch")
    differences=[["triangle",a,b,ref["triangle_chart"][a].get(b),tri[a].get(b)] for a in ARCANA for b in ARCANA
                 if ref["triangle_chart"][a].get(b)!=tri[a].get(b)]
    require(differences==ref["chart_conflicts"] and len(differences)==(11 if edition=="p3-fes" else 7),"Unreviewed triangle difference")
    config=raw["comp-config"]
    require(tuple(config["races"])==ARCANA and tuple(ELEMENTS[e] for e in config["resistElems"])==AFFINITIES and
            config["skillElems"]==["ail","rec","sup","spe","pas"],"Unexpected shared config")
    masks=raw["inheritance-types"]
    require(tuple(masks["inherits"])==INHERIT_TYPES and masks["elems"]==["sla","str","pie","fir","ice","ele","win","lig","dar","alm","ail","rec","sup","spa","spb"],"Invalid inheritance identity")
    inherit={}
    for kind,ratios in zip(INHERIT_TYPES,masks["ratios"],strict=True):
        require(len(ratios)==15 and all(type(v) is int and v>=0 for v in ratios),"Malformed inheritance ratio")
        allowed={ELEMENTS[e] for e,v in zip(masks["elems"][:13],ratios[:13],strict=True) if v}
        if kind=="recovery":allowed.discard("dark") # distinct original FES and Portable guide conflicts
        inherit[kind]=[e for e in SCHOOLS if e in allowed|{"passive"}]
    require({p["inherits"] for p in roster.values()}==set(INHERIT_TYPES),"Unexpected used masks")
    combined={**raw["van-special-recipes"],**raw["pair-special-recipes"],**raw["fes-special-recipes"]}
    require(len(combined)==20 and "Orpheus Telos" not in combined,"Changed fixed overlay")
    combined["Orpheus Telos"]=TELOS
    require(set(combined)==set(ref["specials"]),"Independent fixed set identities changed")
    specials=[];seen=set()
    for n,ingredients in combined.items():
        key=frozenset(ingredients)
        require(n in roster and n not in key and key<=roster.keys() and 2<=len(key)==len(ingredients)<=6 and
                key not in seen and key==frozenset(ref["specials"][n]["ingredients"]),f"Fixed set mismatch {n}")
        seen.add(key); specials.append(dict(result=n,ingredients=ingredients,source_id=edition+"-special"))
    require(Counter(len(s["ingredients"]) for s in specials)=={2:2,3:1,4:8,5:5,6:5},"Unexpected special sizes")
    metadata={"default_persona":"Orpheus","affinity_elements":list(AFFINITIES),"affinity_codes":AFFINITY_CODES,
              "skill_elements":list(SCHOOLS),"features":{**FEATURES,"weapon_fusion":False},"max_ingredients":6,
              "inheritance_scope":"ordinary_native_donor","source_only":SOURCE_ONLY+(["skill_cards"] if edition=="p3p" else []),
              "source_id":edition+"-metadata"}
    return {"source_id":edition+"-rules","arcana":arc,"triangle":tri,"arcana_order":list(ARCANA),
            "unverified_triangle":UNVERIFIED_TRIANGLE,"unverified_boundaries":UNVERIFIED_BOUNDARIES,
            "ordinary_specials":ORDINARY_SPECIALS,"treasure":{},"inheritance":inherit,"metadata":metadata},specials

def entities(raw,edition,roster,specials):
    profile=PROFILES[edition];jp=raw["_reference"]["roster"]
    require(roster.keys()==jp.keys() and len({(p["race"],p["lvl"]) for p in roster.values()})==len(roster),"Wrong identity set")
    blocks={b["category"]:b for b in raw["fes-demon-unlocks"]}
    require({k:len(v["conditions"]) for k,v in blocks.items()}=={"Story Progression":11,"Maxed Social Link":23} and
            all(b["unlocked"] is True for b in blocks.values()),"Changed unlock profile")
    unlocks={n:c for b in blocks.values() for n,c in b["conditions"].items()}
    require(set(unlocks)<=roster.keys(),"Invalid unlock name")
    fixed={s["result"] for s in specials};result=[];counts=Counter();spells=Counter();aff_conflicts=[];learn_conflicts=[];hearts=0
    for n,p in roster.items():
        j=jp[n]
        require(j["arcana"]==p["race"] in ARCANA and j["level"]==p["lvl"] and j["name_ja"],"Identity discrepancy "+n)
        require(len(p["stats"])==5 and all(type(v) is int and 1<=v<=99 for v in p["stats"]) and
                1<=p["lvl"]<=90 and len(p["resists"])==10 and p["resists"][-1]=="-" and
                set(p["resists"])<=AFFINITY.keys() and p["inherits"] in INHERIT_TYPES,"Invalid entity "+n)
        if edition=="p3p":require(j["inherits"]==p["inherits"],"Portable inherited class source mismatch")
        if p.get("heart"):hearts+=1
        counts.update(p["resists"]);learned={}
        for s,lv in p["skills"].items():
            if lv==3883:spells[s]+=1;continue
            if lv in (.1,.2,.3):learned[s]=0
            else:
                require(type(lv) is int and p["lvl"]<lv<=99,"Invalid learned level "+n+"/"+s)
                learned[s]=lv
        require(1<=len(learned)<=8,"Invalid native loadout")
        sid=edition+"-personae"
        if p["resists"]!=j["resists"]:
            aff_conflicts.append(n);sid=edition+"-vasuki"
            require(n=="Vasuki" and p["resists"]=="----s-wn--" and j["resists"]=="---s--wn--","Unreviewed affinity discrepancy")
        if sorted(learned.values())!=sorted(j["learned_ja"].values()):
            learn_conflicts.append(n);sid=edition+"-neko"
            require(edition=="p3p" and n=="Neko Shogun" and learned.get("Dodge Wind")==22 and
                    sorted(l for s,l in learned.items() if s!="Dodge Wind")==sorted(j["learned_ja"].values()),"Unreviewed learned schedule discrepancy")
        condition=unlocks.get(n,"")
        if n=="Orpheus Telos":
            condition="Max all Social Links; after unlock, either the fixed six-Persona recipe or an eligible ordinary triple. "+("Protagonist route requirements not modeled." if edition=="p3p" else "The Journey only.")
        elif edition=="p3p" and condition.startswith("Clear Elizabeth's Request"):
            condition=condition.replace("Elizabeth's","Velvet Room attendant's")+" (Elizabeth or Theodore, where applicable)"
        result.append(dict(name=n,name_ja=j["name_ja"],name_ja_source_id=edition+"-ja",arcana=p["race"],level=p["lvl"],
                           stats=p["stats"],elems=[AFFINITY[v] for v in p["resists"]],skills=learned,trait="",bonus_traits=[],
                           inherits=p["inherits"],area="",floor="",dlc=False,special=n in fixed,treasure=False,condition=condition,
                           condition_source_ids=[edition+"-unlocks"] if condition else [],source_id=sid))
    require(aff_conflicts==["Vasuki"] and learn_conflicts==(["Neko Shogun"] if edition=="p3p" else []),"Changed documented roster conflicts")
    require(counts==profile["affinity"] and hearts==29,"Changed affinity/heart counts")
    require((not spells if edition=="p3p" else len(spells)==18 and set(spells.values())=={2}) and
            sum(len(p["skills"]) for p in result)==profile["links"],"Changed ordinary/spell separation")
    require([p["name"] for p in result if 0 not in p["skills"].values()]==["Orpheus Telos"],"Unexpected zero-innate Persona")
    return sorted(result,key=lambda r:(r["level"],r["name"]))

def skill_rows(raw,edition,roster):
    profile=PROFILES[edition]
    base={**raw["van-skill-data"],**raw["fes-skill-data"],**raw.get("p3p-skill-data",{})}
    catalog={s["a"][0]:s for s in base.values()}
    require(len(base)==len(catalog)==495,"Changed skill overlay identity")
    donors=defaultdict(set)
    for p in roster:
        for n in p["skills"]: donors[n].add(p["name"])
    require(len(donors)==profile["skills"] and donors.keys()<=catalog.keys(),"Changed native skill count")
    require(all(n in donors and catalog[n]["b"][1]==v for n,v in COST_CONTROLS.items()),"Independent representative cost mismatch")
    require({n for n in donors if catalog[n]["b"][0]==0}==profile["rank0"],"Changed nontransferable rank0 set")
    result=[]
    for n,natural in sorted(donors.items()):
        row=catalog[n];rank,cost=row["b"][:2]
        require(len(row["a"])==3 and len(row["b"])==8 and len(row["c"])==3 and row["a"][1] in ELEMENTS and
                type(rank) in (int,float) and 0<=rank<=9 and rank*2==int(rank*2) and type(cost) is int and 0<=cost<2000 and cost!=1000,
                "Invalid native skill "+n)
        transferable=rank!=0 and n!="Trafuri";unique=next(iter(natural)) if rank==0 and len(natural)==1 else ""
        cost_text=f"{cost-1000} SP" if cost>1000 else f"{cost}% HP" if cost else ""
        sid=edition+"-trafuri" if n=="Trafuri" else edition+"-rank0" if rank==0 else edition+"-cost-conflict" if n=="Samsara" or (edition=="p3-fes" and n=="Die for Me!") else edition+"-skills"
        result.append(dict(name=n,element=ELEMENTS[row["a"][1]],effect=effect_text(row,raw["skill-effects"]),cost=cost_text,
                           unique=unique,transferable=transferable,source_id=sid))
    require({r["name"] for r in result if r["element"]=="special"}=={"Trafuri"} and
            donors["Trafuri"]=={"Black Frost","Orobas","Pixie","Sati","High Pixie"} and
            sum(s["transferable"] for s in result)==profile["skills"]-len(profile["rank0"])-1,"Unexpected special transfer scope")
    return result

def provenance(edition):
    p=PROFILES[edition];fes=edition=="p3-fes";g=guide(edition)
    label="FES The Journey PS2 2007/2008" if fes else "Portable PSP 2009/2010 (and corresponding port compendium)"
    scope="The Journey only; The Answer has no Journey compendium, excluded. Official Atlus FAQ "+GFES+"boards/41625560." if fes else "Male/female protagonist canonical species shared, including Orpheus species (cosmetic/save variant not separately modeled); route-specific links and attendant requests not guaranteed. "+GP+"answers/590277-does-male-route-orpheus-stats-and-skills-carry-over-to-orpheus-f."
    overlay="VAN plus FES replacements" if fes else "VAN plus FES replacements, NOFS filter, then Portable PS-specific replacements"
    maskref=ATWIKI+"373.html" if fes else g+"209.html"
    costref=ATWIKI+"357.html" if fes else g+"135.html"
    stats_note="Pinned five-base-stat vectors; independent roster verifies identities, affinities and level multisets but not every stat vector or localized skill identity."
    rules_conflicts=("Three symmetric triangle meetings unresolved: Fool/Emperor pinned Chariot vs original guide Lovers, Fool/Justice Magician vs Chariot, Fool/Temperance Strength vs Hierophant. "
                     "Both directions withheld from direct and reverse until distinguishing evidence; raw matrix preserved. Mixed triangle top rank equals operand is separately unverified, no guessed fallback. ")
    if fes:
        rules_conflicts+="Other FES Daihouko disagreements Magician/Star Fortune vs pinned Empress, Empress/Judgement Lovers vs pinned Devil, one directed Chariot/Hierophant Temperance vs pinned Sun: original ATWiki "+ATWIKI+"361.html corroborates pin, including first three guide alternatives."
    else:
        rules_conflicts+="One directed Chariot/Hierophant Temperance vs pinned Sun: PSP 2010 Wazap both orientations independently Quetzalcoatl; "+WAZAP_SUN+". Other chart cells match."
    def s(key,file,status,notes,conflicts=""):
        return source(edition+"-"+key,file,status,notes,conflicts)
    model_summary=("11,585 ordinary pairs + 664,264 ordinary triples + 21 fixed = 675,870 modeled base-order recipes; 6,748 chart + 5,534 top-operand base triples withheld, 18,135 chart + 17,264 top-operand possible leading-member scenarios across 33,150 sets. Nonoperand saturation original source control: "+GFES+"answers/370643-when-i-try-to-fuse-satan-i-end-up-with-barong-help." if fes else "12,122 ordinary pairs + 710,289 ordinary triples + 21 fixed = 722,432 modeled base-order recipes; 7,278 chart + 5,683 top-operand base triples withheld, 19,242 chart + 17,700 top-operand possible leading-member scenarios across 34,654 sets. Nonoperand saturation: Odin57 from Kohryu66/Arahabaki60/Siegfried59 in "+g+"142.html (guide example).")
    recipe_summary=("214/217 base-order match; guide Pyro Jack from Berith/Unicorn, High Pixie from Gurr/Unicorn, Yaksini from Naga/Unicorn disagree; do not force results." if fes else "335/350 base-order match +5 after changed current leader; 10 guide mismatches (including some uncertain chart paths), do not force results.")
    raw_entity="fes-demon-data.json" if fes else "p3p-demon-data.json"
    raw_skill="fes-skill-data.json" if fes else "p3p-skill-data.json"
    sources=[
        s("metadata","comp-config.json","Verified",f"{label}; 22 arcana, 10 ordered affinities and standard six observed codes, max6 materials. Native ordinary donor eligibility only, randomized not manually selectable. {scope}"),
        s("personae",raw_entity,"Partial",f"{label}; {overlay}; {p['count']} player-compendium Persona IDs and {p['links']} native ordinary links. Own independent {g}143.html verifies all identities/JA/level and {'169/169' if fes else '172/173'} native learn-level multisets; affinities {p['count']-1}/{p['count']}. {stats_note} No party/enemy/other campaigns or hardware verification."),
        s("ja",g+"143.html","Verified",f"All {p['count']} Japanese display names matched by own edition's unique arcana/base level. English canonical names unchanged, localized skill names not inferred."),
        s("vasuki",raw_entity,"Conflicting","Vasuki selected Ice resistance, Wind weakness and Light null, independent original "+(ATWIKI+"364.html" if fes else MW+"personas/vasuki/")+" corroborates; no other edition extrapolation.","Own Daihouko roster lists Fire resistance, pinned lists Ice resistance; retain corroborated pinned value."),
        s("skills",raw_skill,"Partial",f"{p['skills']} ordinary native labels, not raw party/enemy/spell/card catalog. {len(COST_CONTROLS)} representative active costs compared with own edition {costref}, HP percentage/SP encoding and pinned effect format. Rank0 means conservative native-only; rank9 alone not exclusive. No guarantee of card/skill mutation or random inheritance."),
        s("rank0",raw_skill,"Partial",f"Pinned {label} nontransferable rank0: "+", ".join(sorted(p["rank0"]))+". "+(ATWIKI+"345.html corroborates three FES-only nontransferable skills; mutation route outside model." if fes else g+"27.html and original PSP player reports confirm exclusive flags; some card routes such as Mara Maralagidyne remain possible, not ordinary transfer.")+" Sole natural donor marked unique only for these native-only rows; multiple donors retained."),
        s("trafuri",raw_skill,"Conflicting" if fes else "Partial","Trafuri, legitimate native Special school escape, 25 SP; Black Frost37/Orobas38/Pixie8/Sati31/High Pixie26. No exact ordinary Special mask mapping, conservative native-only in model; not a game-wide impossibility.",
          "Original FES player discussion "+GFES+"boards/43269389?page=8 suggests inheritance possible, exact eligibility not verified; raw special spa/spb differ from ordinary spe, no guessed universal transfer." if fes else ""),
        s("cost-conflict",raw_skill,"Conflicting","Pinned 40 SP retained for Samsara"+(" and Die for Me!" if fes else "")+"; Megatenwiki distinct edition rows https://megatenwiki.com/wiki/Samsara and https://megatenwiki.com/wiki/Die_for_Me! corroborate 40 SP but independence of database uncertain, no hardware test.",
          f"Own guide {costref} lists 35 SP for Samsara"+(" and Die for Me!" if fes else " (Die for Me! 40 SP agrees)")+" vs pinned 40 SP."),
        s("inheritance","inheritance-types.json","Conflicting",f"{label}: own {maskref} independent 13 class binary mask table corroborates positive ordinary first13 raw ratios plus passive except Recovery/Dark; weights and random selection unmodeled. Native-only Special Trafuri; exclude ALL result-native skills from route donor counting.",
          "Recovery/Dark pinned 20 positive, own original guide excludes; conservatively withhold Dark for Recovery, not assertion impossible."),
        s("rules","fes-fusion-chart.json","Conflicting",f"{label} normal chart 253/253 unordered including diagonals agrees own {g}53.html; triangle full symmetric raw matrix 484 cells retained as evidence, disputed meetings withheld. Current level only chooses triangle lead (earlier arcana tie), base-level thresholds and nonoperand saturation; all unlocks assumed. Telos eligible ordinary triple after unlock. "+(ATWIKI+"373.html and "+ATWIKI+"361.html." if fes else g+"53.html and "+WAZAP_SUN+".")+" "+model_summary+" Source facts, not hardware-certified.",rules_conflicts),
        s("reference-recipes",g+"139.html","Partial",f"{p['references']} factual unique own-edition recipe examples, coverage all {p['count']} targets; source chart discrepancies and current-level lead differences retained. {recipe_summary} Not every guide example treated as base-level proof."),
        s("special","fes-special-recipes.json","Verified",f"All 21 fixed recipes, maximum six, corroborated own {g}195.html (20 merged raw + exact Telos fixed six). Telos also permits ordinary triangles post-unlock; no invented ordinary dyad. Independent "+(g+"161.html and "+g+"142.html." if fes else g+"195.html and original PSP "+GP+"boards/55854969.")+" Four-to-six spreads unlock Sept21."),
        s("unlocks","fes-demon-unlocks.json","Partial",f"11 attendant request +22 individual max link +1 all-links condition (Telos). All unlocks assumed, actual player date/level/save not read. {scope}"),
        s("source-only",maskref,"Partial",f"{label}: randomized skill inheritance; no guaranteed selection, no accidents, no mutation or weapon-fusion itemization simulation. 29 Heart item markers source-only. "+("36 sentinel3883 links to 18 paired battle spells excluded; card data shared raw not available as FES skill cards." if fes else "Portable removes sentinel3883 combat spells; paired fusion spells instead consumables outside planner, separate level-triggered skill cards per official original PSP manual "+PCARDS+". Card acquisition not an ordinary learned skill.")
          +" Actual stats/skills of stored player instances not inferred; no actual game execution."),
    ]
    if not fes:
        sources.append(s("neko",raw_entity,"Conflicting","Neko Shogun Lv19 learns Dodge Wind Lv22, corroborated actual PSP-era guide https://w.atwiki.jp/kwskp3/pages/689.html and "+MW+"personas/neko-shogun/; keep pinned.","Own Daihouko roster omits this learned skill; no invented link."))
    return sources

def build(raw,edition):
    roster=raw_roster(raw,edition)
    rules,specials=fusion_data(raw,edition,roster)
    entities_out=entities(raw,edition,roster,specials)
    skills=skill_rows(raw,edition,entities_out)
    sources=provenance(edition)
    ref=raw["_reference_recipes"]["recipes"]
    require(len(ref)==PROFILES[edition]["references"] and {r["result"] for r in ref}==roster.keys(),"Changed independent recipe coverage")
    ids={s["id"] for s in sources}
    require(len(ids)==len(sources) and all(r["source_id"] in ids for r in entities_out+skills+specials),"Invalid source identities")
    return dict(edition=edition,entities=entities_out,skills=skills,specials=specials,sources=sources,rules=rules)

def main(edition):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check",action="store_true",help="compare own snapshot without writes")
    args=parser.parse_args();snapshot=build(inputs(edition),edition)
    content=json.dumps(snapshot,ensure_ascii=False,indent=2)+"\n";target=DIR/(edition+".json")
    if args.check:require(target.read_text(encoding="utf-8")==content,"Outdated "+target.name)
    else: target.write_text(content,encoding="utf-8",newline="\n")
    for section in ("entities","skills","specials","sources"):print(section+":",len(snapshot[section]))
    print("Conflicting records:",sum(s["status"]=="Conflicting" for s in snapshot["sources"]))
