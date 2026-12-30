'''Offline title-isolated Persona 2 Tarot compendium, not orthodox fusion.'''
import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

DIR=Path(__file__).resolve().parent
REV="3f1444fe8760c78ffe58a7c94e60a6a46bf5ef33"
REPO="https://raw.githubusercontent.com/aqiu384/megaten-fusion-tool/"+REV+"/"
ISJP="https://w.atwiki.jp/persona2tsumi/pages/"
EPJP="https://w.atwiki.jp/persona2batsu/pages/"
ISGUIDE="https://kouryakutsushin.com/persona2/"
EPGUIDE="https://persona2-batu.kouryaku.red/"
EPPSP="https://gamefaqs.gamespot.com/ps/257396-persona-2-eternal-punishment/faqs/80377/personas"
ISMANUAL="https://p2is.ghostlight.uk.com/manuals/P2IS-UK-Manual.pdf#page=24"
EPMANUAL="https://www.videogamemanual.com/ps1/Persona%202%20-%20Eternal%20Punishment%20%28USA%29.pdf#page=30"
PROFILES={
    "p2-is":dict(folder="p2_is",code="p2t",default="Vulcanus",entity_count=152,skill_count=193,ordinary_count=872,ordinary_labels=171,extra_count=194,mutation_count=175,tarot_count=121,reference_count=117,
                 reference_sha="ea026b628ecbaaa98fcf22ad20795399472e7e3ca4faa0be958c06513ef172a4"),
    "p2-ep":dict(folder="p2_ep",code="p2b",default="Maia",entity_count=163,skill_count=208,ordinary_count=908,ordinary_labels=182,extra_count=220,mutation_count=103,tarot_count=137,reference_count=133,
                 reference_sha="49a4fbec48c825b198da07ef11b433600c0afeb83ea2b8fcc5ae1bc3c06a6c28"),
}
REQUIRED={"comp-config.json","demon-data.json","enemy-data.json","fusion-prereqs.json","mutations.json",
          "party-affinities.json","skill-cards.json","skill-data.json","jap-skills.json","growth-types.json","LICENSE.md"}
RAW_RESIST=("sla","gun","str","thr","hav","fir","wat","win","ear","ice","ele","nuk","lig","dar","gra","ner","min")
AFFINITIES=("slash","gun","strike","thrust","attack","fire","water","wind","earth","ice","electric","nuclear","light","dark","almighty","nerve","mind")
SCHOOLS=(*AFFINITIES,"almighty_special","healing","support","ailment","special")
ELEMENTS=dict(zip((*RAW_RESIST,"alm","rec","sup","ail","spe"),SCHOOLS,strict=True))
AFFINITY_CODES={"x":"weak_200","w":"weak_150","-":"neutral_100","T":"resist_75","s":"resist_50","S":"resist_25",
                "n":"null","R":"repel_50","r":"repel_100","d":"drain_100"}
RAW_CODES={"x":6200,"w":6150,"-":5100,"T":4075,"s":4050,"S":4025,"n":3100,"R":2050,"r":2100,"d":1100}
FEATURES={"traits":False,"treasures":False,"skill_cards":False,"heart_items":False,"theurgy":False,
          "tarot_summoning":True,"mutations":False,"negotiation":False,"fusion_spells":False,"return_items":False,"rumors":False}
SOURCE_ONLY=["skill_cards","fusion_spells","mutations","negotiation","return_items","rumors","port_specific_rules"]
STAT_ELEMENTS=["strength","vitality","dexterity","agility","luck"]
ARCANA=("Magician","Priestess","Empress","Emperor","Hierophant","Lovers","Chariot","Strength","Hermit","Fortune","Justice",
        "Hanged","Death","Temperance","Devil","Tower","Star","Moon","Sun","Judgement","World","Fool")
UNCERTAIN_EP={"Nannar":(292,301),"Satan":(384,396)}
EP_MUTATION_FIRST={"Pallas Athena","Mot","Lugh","Michael","Shokuin"}
EP_NG_PLUS={"Michael","Shokuin"}
EP_ANCESTORS={
    "Junnosuke Kuroda":"Complete the ancestral Persona quest: donate 10,000 yen at Kuroda's Mt. Mifune shrine; visit Mizuno after Nanjo/Elly joins, decline her question; spread Kashihara's post-Torifune rumor; speak to Kuroda in Sumaru Castle's Warrior Room.",
    "Maihime Amano":"Complete the ancestral Persona quest: visit Mizuno after Nanjo/Elly joins and decline her question; spread Kashihara's post-Torifune rumor; find Setsu Nishitani, then spread her extra rumor; speak to Amano in Sumaru Castle's Princess Room.",
    "Tatsunoshin Suou":"Complete the ancestral Persona quest: visit Mizuno after Nanjo/Elly joins and decline her question; spread Kashihara's post-Torifune rumor; speak to Suou in Sumaru Castle's Warrior Room. Kuroda donation and Setsu's extra rumor not required for Suou.",
}
IS_UPGRADES={"Apollo Prime":"Apollo","Hades Prime":"Hades","Venus Prime":"Venus"}

def require(ok,why):
    if not ok:raise ValueError(why)

def url(edition,filename):
    if filename.startswith("https://"):return filename
    path="LICENSE.md" if filename=="LICENSE.md" else "src/app/"+("p2t" if filename=="growth-types.json" else PROFILES[edition]["code"])+"/data/"+filename
    return REPO+path

def source(edition,key,filename,status,notes,conflicts=""):
    require((status=="Conflicting")==bool(conflicts),"Unexpected status")
    return dict(id=edition+"-"+key,url=url(edition,filename),imported="2026-12-29",status=status,notes=notes,conflicts=conflicts)

def inputs(edition):
    p=PROFILES[edition];folder=DIR/("raw_"+p["folder"])
    manifest=json.loads((DIR/("checksums_"+p["folder"]+".json")).read_text("utf8"))
    require(manifest.keys()==REQUIRED,"Wrong source manifest")
    raw={}
    for n,h in manifest.items():
        f=folder/n;require(f.resolve().is_relative_to(folder.resolve()),"Invalid path")
        b=f.read_bytes();require(hashlib.sha256(b).hexdigest()==h,"Changed source "+n)
        if n.endswith(".json"):raw[f.stem]=json.loads(b)
        else:require(b"public domain" in b,"Unexpected license")
    ref=(DIR/(p["folder"]+"_reference.json")).read_bytes()
    require(hashlib.sha256(ref).hexdigest()==p["reference_sha"],"Changed reference evidence")
    raw["reference"]=json.loads(ref);require(raw["reference"]["edition"]==edition and len(raw["reference"]["roster"])==p["reference_count"],"Foreign reference")
    return raw

def provenance(edition,raw):
    is_=edition=="p2-is";p=PROFILES[edition];guide=ISGUIDE+"persona-magician.htm" if is_ else EPGUIDE+"entry1.html"
    source_title="IS title-reference, source pin platform unspecified; combined PS/PSP Japanese roster and original PS1/PSP checks" if is_ else "EP title-reference, aqiu cites original PS1 RPGClassics, original PS1 guide and later PSP comparisons"
    def s(k,f,st,nt,c=""):return source(edition,k,f,st,nt,c)
    sources=[
        s("metadata","comp-config.json","Partial",source_title+". Base compendium only; not four independently verified ports. Explicit source core Tarot summoning and ranks1–8, no ordinary fusion, skill-route or modern masks. Source module hasFusion false."),
        s("rules",ISMANUAL if is_ else EPMANUAL,"Conflicting","Title-correct summoning uses specific Arcana Tarot and sometimes a Material Card. No player level/equip/stock eligibility assertion or exact negotiation route. Actual cards and Free Tarot deficit only, not purchase readiness.",
          "IS PSP English publisher manual describes average party level+5, combined Japanese PS/PSP guide "+ISGUIDE+"persona-summon.htm describes highest+5." if is_ else "EP original USA manual refers to protagonist level; Japanese guide "+EPJP+"89.html describes highest party level+5. Exact save-state/port-specific gate not modeled."),
        s("personae","demon-data.json","Partial",f"{p['entity_count']} title reference rows (including {'three enhanced existing ultimate forms, not separately summoned' if is_ else 'individual defined base Persona'}). {p['reference_count']} normalized independent guide row comparisons; source title pin selected except explicitly documented corrections. "+source_title+". Not full port parity; base stats, affinities and other fields source-backed by pinned table, not all independently checked."),
        s("ja",guide,"Partial",f"Japanese display names only for {p['reference_count']} unique arcana/base-level reference matches plus explicitly corroborated named cases. No forced transliteration for missing rows. Original English canonical IDs remain stable."),
        s("skills","skill-data.json","Partial",f"{p['skill_count']} distinct ordinary/conditional linked skill labels only; {p['ordinary_labels']} naturally acquired rank skills, {p['ordinary_count']} rank1–8 ordinary links. Actual spell cost depends on equipped Persona's SP use and compatibility, not a per-skill fixed SP number. Conditional skills not native rank or ordinary donor transfer; no invented damage/slot mechanics."),
        s("extras","demon-data.json","Partial",f"{p['extra_count']} conditional references, exact pin slots9 mutation,10 rumor,11/12 Fusion Spell participation; never rank9+. {'No unknown power categories in IS.' if is_ else 'EP unknown automatic potential power category stored separately (not a learned skill).'}"),
        s("tarot","demon-data.json","Partial",f"Explicit source card counts, {p['tarot_count']} known Tarot methods (no count inferred from level, no amount invented for missing cards). Fool cards cannot be fabricated or converted from Free Tarot. Deficit is holdings arithmetic only, not summon availability."),
        s("material","fusion-prereqs.json","Partial","Exact named Material Card prerequisites associated only with explicit positive-cost Tarot methods. IS mask-only ultimate Personas are story gifts, not a zero-card summon. Original source spelling preserved where known."),
        s("story","fusion-prereqs.json","Partial","Role/story/attendant choices and gifted/existing enhanced forms retained as conditional information. No inferred automatic acquisition or numeric cost. "+(ISGUIDE+"persona-senyou.htm; "+ISJP+"128.html." if is_ else EPJP+"25.html.")),
        s("mutations","mutations.json","Partial",f"{p['mutation_count']} own title-specific source transformation candidates, not ordinary recipes, no probability/availability guarantee. "+(ISJP+"219.html and actual PSP quest/story differences; some Prime alternatives not present on PS1, no port-specific simulation." if is_ else EPJP+"25.html; PS1 target could be forced by already-stocked alternative, PSP target fixed at awakening; extra scenario excluded. Five major transformations unlock later Tarot summoning (conditions displayed).") ),
        s("source-only","skill-cards.json","Partial","73 source skill-card mappings and rank8 Return items are separate informational paths, not simulated in inherited skills/recipe graph. Enemy contact table separate; no exact Tarot yield, contact negotiation, card conversions beyond inventory arithmetic, rumor, mutation or combat spell simulation. No extra scenario claim."),
        s("platform",ISGUIDE+"psp.htm" if is_ else EPJP+"35.html","Partial",source_title+". Platform-specific battle UI, difficulties, quest/extra story scenarios and mutation behavior differ; no complete PS1/PSP compatibility, own game runs, regional translation or in-game save verification."),
    ]
    if is_:
        sources.extend([
            s("prime-upgrades",ISJP+"128.html","Verified","Existing Apollo Lv53, Hades Lv57, Venus Lv57 receive improved resistances after respective temples (Leo, Scorpio, Taurus) when equipped. Raw Apollo Prime53.1/Hades Prime57.1/Venus Prime57.1 are source sorting distinctions, not fractional in-game levels; keep separate reference variants and integer base levels 53/57/57. Original full roster "+ISJP+"220.html and PSP guide https://www.neoseeker.com/persona2-innocent/faqs/248946-smt-persona-2-is-psp-a.html corroborate upgraded forms, not separately summoned Persona."),
            s("reference-conflicts",guide,"Conflicting","Partial combined PSP/PS guide, 117 mapped rows. Independent guide comparisons preserve differences; pinned title-reference selected rather than infer a platform type.",
              "Parvati source102 vs pin129 (actual PSP guide diary and original "+ISJP+"223.html support129). Vivian Vitality29 vs19, Byakko Agility34 vs24, Maia Prime Luck20 vs30, Hades base SP74 vs76, Ebisu SP26 vs25; selected pin, exact port evidence incomplete. Sarasvati source level55 vs pinned50, "+ISJP+"219.html supports50."),
            s("pixie-ranks",ISJP+"220.html","Conflicting","IS Pixie base Lv2 Lovers8, Dia1/Garu2/Kotoludi3/Zio5/Media8. Actual PSP play diary and fixed PS1 guide both show8; pin Magaru rank7 retained with uncertainty.","Source JP rank6 vs pin7; some modern guide reports six rather than eight Tarot, original PS/PSP controls support8. No exact contradictory-rank platform claim."),
            s("jack-ranks",ISGUIDE+"persona-lovers.htm","Conflicting","IS Jack Frost base18 Lovers72, rank schedule pinned (Bufu1/Sonic Punch2/Patra4/Sukukaja6/Bufula8).","Combined guide lists a different skill sequence / Bufudyne; rank schedule and platform differences not independently resolved.")
        ])
    else:
        sources.extend([
            s("reference-conflicts",EPGUIDE+"entry2.html","Conflicting","133 mapped original PS1 independent guide rows; own title pin platform-specific costs can differ in guides. Vritra raw224 corroborated JP EP table and original Prima-derived compendium; guide omitted amount. Guide Quetzalcoatl Chariot vs own Rod, Bishamonten69 vs source59 retained own identity.",
              "Two card discrepancies separately withheld in arithmetic: Nannar, Satan. Pairika exact selected correction documented separately. Source rank/return/affinity differences not treated as full platform parity."),
            s("ankou",EPGUIDE+"entry1.html","Conflicting","Corrected Ankou from pinned level25 to44, Tarot176 unchanged. Contemporary original q_cept FAQ https://gamefaqs.gamespot.com/ps/257396-persona-2-eternal-punishment/faqs/10212; RPGClassics original https://tartarus.rpgclassics.com/persona2ep/Persona-Major.shtml; Japanese "+EPJP+"104.html and PSP guide "+EPPSP+" all level44.",
              "Raw Ankou level25 vs multiple original/PSP sources level44. No other numeric correction inferred."),
            s("ancestors","https://tartarus.rpgclassics.com/persona2ep/Persona-Hidden.shtml","Conflicting","Junnosuke Kuroda, Maihime Amano and Tatsunoshin Suou require the ancestor quest and specific dialogue/rumors, corroborated later PSP guide https://gamefaqs.gamespot.com/ps/257396-persona-2-eternal-punishment/faqs/80377/rare-personas. Actual player quest state not verified; Tarot holdings alone insufficient.","Tatsunoshin selected pinned Lv59 agrees later PSP guide; original PS1 source Lv58 (both specify 174 Tarot). No level correction or full port parity claim."),
            s("pairika",EPGUIDE+"entry2.html","Conflicting","Corrected Pairika Moon Lv20 Tarot88 to80. Original PS1 guide and JP "+EPJP+"90.html confirm80; actual PSP firsthand diary https://suidounayoru.aikotoba.jp/psp_persona2_batsu.html reports two 80-card summons, and independent run https://mizusima40.seesaa.net/category/27569309-1.html corroborates80.","Pinned88 and PSP secondary guide88 conflict with original PS1 and firsthand PSP80; selected source-supported80 for shared core."),
            s("uncertain-tarot",EPPSP,"Conflicting","Exact amounts disagree across PS1 and PSP guides; source report retained, no universal deficit or false zero. Player's actual version/cost needs verification.",
              "PS1 original guide "+EPGUIDE+"entry2.html and JP "+EPJP+"90.html versus PSP guide: Nannar292/301 and Satan384/396. Unknown arithmetic until actual platform cost resolved.")
        ])
    return sources

def build(raw,edition):
    p=PROFILES[edition];is_=edition=="p2-is";d=raw["demon-data"];catalog=raw["skill-data"];ref=raw["reference"]
    conf=raw["comp-config"];arcana=ARCANA+(("Wand","Cup","Sword","Coin") if is_ else ("Rod","Cup","Sword","Pentacle"))
    require(tuple(conf["races"])==arcana and tuple(conf["resistElems"])==RAW_RESIST and conf["resistCodes"]==RAW_CODES and
            conf["skillElems"]==["alm","rec","sup","ail","spe"] and conf["learnRanks"]==[0,2,3,4,5,6,7,8,4585,5085,3883,3883],"Changed P2 profile")
    require(len(d)==p["entity_count"] and {v["race"] for v in d.values()}==set(arcana),"Changed roster")
    source_rows=provenance(edition,raw);methods={};incoming=defaultdict(list)
    for n,targets in raw["mutations"].items():
        require(n in d and all(t in d and t!=n for t in targets) and len(targets)==len(set(targets)),"Invalid mutation relation")
        for t in targets: incoming[t].append(n)
    require(sum(map(len,incoming.values()))==p["mutation_count"],"Changed mutation edges")
    prerequisites=raw["fusion-prereqs"];party=raw["party-affinities"];members=party["party"]
    require(len(prerequisites)==(41 if is_ else 40) and set(prerequisites)<=d.keys(),"Invalid prerequisites")
    require(set(party["table"])==set(arcana),"Invalid party affinity table")
    entities=[];used=set();ordinary=set();ordinary_count=0;extras_count=0
    for name,row in d.items():
        race=row["race"];learned={};extras=[]
        require(len(row["skills"])<=12 and len(row["resists"])==17 and set(row["resists"])<=AFFINITY_CODES.keys() and
                len(row["stats"])==5 and len(row["atks"])==5 and all(type(v) is int and v>=0 for v in row["stats"]+row["atks"]),"Invalid Persona values")
        for i,k in enumerate(row["skills"]):
            if k=="-":continue
            require(k in catalog,"Unknown skill "+k);used.add(k)
            if i<8:
                require(k not in learned,"Duplicate ordinary skill");learned[k]=i+1
                ordinary.add(k);ordinary_count+=1
            else:
                extras.append(dict(name=k,kind=("mutation","rumor","fusion_spell","fusion_spell")[i-8],source_id=edition+"-extras"));extras_count+=1
        affin=row.get("party",party["table"][race]);require(len(affin)==len(members) and set(affin)<=set("xw-sn"),"Invalid compatibility")
        subtype=row.get("subtype");require(subtype in (None,"fir","wat","win","ear"),"Wrong subtype")
        level=44 if not is_ and name=="Ankou" else row["lvl"]
        if is_ and name in IS_UPGRADES:
            expected={"Apollo Prime":53.1,"Hades Prime":57.1,"Venus Prime":57.1}[name]
            require(level==expected and d[IS_UPGRADES[name]]["lvl"]==int(expected),"Changed enhanced form identity")
            level=int(expected)
        require(type(level) is int and 1<=level<=99,"Invalid level "+name)

        sid=edition+"-personae"
        if is_:
            if name in {v[0] for v in ref["conflicts"]}|{"Sarasvati"}:sid=edition+"-reference-conflicts"
            if name=="Pixie":sid=edition+"-pixie-ranks"
            if name=="Jack Frost":sid=edition+"-jack-ranks"
            if name in IS_UPGRADES:sid=edition+"-prime-upgrades"
        elif name=="Ankou":sid=edition+"-ankou"
        elif name=="Pairika":sid=edition+"-pairika"
        elif name in EP_ANCESTORS:sid=edition+"-ancestors"
        elif name in UNCERTAIN_EP:sid=edition+"-uncertain-tarot"
        elif name in {"Vritra","Quetzalcoatl","Bishamonten"}:sid=edition+"-reference-conflicts"
        condition=prerequisites.get(name,"")
        material=None
        if condition.startswith("Requires ") and condition.endswith(" material card"):
            material=condition[len("Requires "):-len(" material card")]
        if not is_ and name in EP_ANCESTORS:condition=EP_ANCESTORS[name]
        if not is_ and name in EP_MUTATION_FIRST:
            condition="First obtain via documented transformation; later Tarot summoning after unlock."+(" New Game Plus." if name in EP_NG_PLUS else "")+(" Il-Dana and demon information required." if name=="Lugh" else "")
        if is_ and name in IS_UPGRADES:
            condition="Existing "+IS_UPGRADES[name]+" resistance-enhanced after the corresponding temple boss with it equipped; not a new Persona summon."
        if is_ and name in ("Apollo","Hades","Venus","Artemis"):
            condition+="; story gift from Philemon after Caracol if mask collected, not Tarot summon."
        if not is_ and name in UNCERTAIN_EP:
            old,new=UNCERTAIN_EP[name];condition=f"Unverified title-wide Tarot cost: original PS1 guide {old}, PSP guide/source pin {new}. Verify the actual platform and source before planning."+(f" Requires {material} material card." if material else "")
        rows=[]
        if "cards" in row:
            require(type(row["cards"]) is int and row["cards"]>0,"Invalid card requirement")
            if not is_ and name in UNCERTAIN_EP:rows.append(dict(kind="unknown",condition=condition,source_id=edition+"-uncertain-tarot"))
            else:rows.append(dict(kind="tarot",arcana=race,count=80 if not is_ and name=="Pairika" else row["cards"],material_card=material,condition=condition or None,
                                  source_id=edition+("-pairika" if not is_ and name=="Pairika" else "-ancestors" if not is_ and name in EP_ANCESTORS else "-material" if material else "-tarot")))
        elif condition:
            rows.append(dict(kind="story",condition=condition,source_id=edition+("-prime-upgrades" if is_ and name in IS_UPGRADES else "-story")))
        for origin in incoming.get(name,[]):
            detail="Conditional transformation candidate; obtain required mutation ability and satisfy rank/stock/story requirements, not guaranteed."
            if not is_ and name in EP_MUTATION_FIRST:
                detail+=" "+condition
            if is_ and (name.endswith(" Prime") or name=="Chronos"):detail+=" Story/port-specific eligibility; verify in actual game."
            rows.append(dict(kind="mutation",**{"from":origin},condition=detail,source_id=edition+"-mutations"))
        if not rows:
            rows.append(dict(kind="unknown",condition="No verified acquisition method; no Tarot cost assumed.",source_id=edition+"-personae"))
        methods[name]=rows
        e=dict(name=name,arcana=race,level=level,stats=row["stats"],elems=list(row["resists"]),skills=learned,trait="",bonus_traits=[],
               inherits="",area="",floor="",dlc=False,special=False,treasure=False,condition=condition,
               condition_source_ids=[edition+("-uncertain-tarot" if not is_ and name in UNCERTAIN_EP else "-ancestors" if not is_ and name in EP_ANCESTORS else "-prime-upgrades" if is_ and name in IS_UPGRADES else "-material" if material else "-story")] if condition else [],
               source_id=sid,p2=dict(base_sp=row["atks"][0],physical_attack=row["atks"][1],physical_defense=row["atks"][2],
                    magic_attack=row["atks"][3],magic_defense=row["atks"][4],rank_growth=row["growth"],rank_exp=row["exp"],
                    traits=row["traits"],party_affinity=dict(zip(members,affin,strict=True)),return_item=row["drop"] or None,
                    subtype=ELEMENTS[subtype] if subtype else None,extra_skills=extras,unknown_power=row.get("unknown")))
        jp=ref["roster"].get(name)
        if jp:
            require(jp["arcana"]==race and jp["level"]==level,"Reference identity mismatch "+name)
            e.update(name_ja=jp["ja"],name_ja_source_id=edition+"-ja")
        elif is_ and name=="Sarasvati":e.update(name_ja="サラスヴァティ",name_ja_source_id=edition+"-reference-conflicts")
        elif not is_ and name in {"Ankou","Quetzalcoatl","Bishamonten"}:
            e.update(name_ja={"Ankou":"アンクウ","Quetzalcoatl":"ケツアルカトル","Bishamonten":"ビシャモンテン"}[name],name_ja_source_id=sid)
        entities.append(e)
    require(len(used)==p["skill_count"] and ordinary_count==p["ordinary_count"] and len(ordinary)==p["ordinary_labels"] and extras_count==p["extra_count"],"Changed rank/extras links")
    require(sum(m["kind"]=="tarot" for ms in methods.values() for m in ms)==p["tarot_count"],"Changed exact Tarot coverage")
    require({n for n,ms in methods.items() if any(m["kind"]=="unknown" for m in ms)}==(set() if is_ else set(UNCERTAIN_EP)),"Unexpected unknown acquisition")
    skills=[]
    for n in sorted(used):
        row=catalog[n];element=ELEMENTS[row["element"]]
        pieces=([f"{row['power']} power"] if row.get("power") else [])+([row["effect"]] if row.get("effect") else [])
        effect=", ".join(pieces)
        target=row.get("target")
        if target:effect=target+(": "+effect if effect else "")
        skills.append(dict(name=n,element=element,effect=effect,cost="Fusion spell" if row.get("cost") else "Varies (Persona SP)",
                           unique="",transferable=False,source_id=edition+"-skills"))
    metadata=dict(default_persona=p["default"],affinity_elements=list(AFFINITIES),affinity_codes=AFFINITY_CODES,skill_elements=list(SCHOOLS),
                  features=FEATURES,source_only=SOURCE_ONLY,max_ingredients=0,inheritance_scope="native_rank_only",source_id=edition+"-metadata",
                  mechanics="tarot_summoning",stat_elements=STAT_ELEMENTS,learned_skill_basis="rank",
                  platform_coverage=dict(basis="title_reference",crosschecked=["ps1","psp"],port_specific_complete=False))
    return dict(edition=edition,entities=sorted(entities,key=lambda x:(x["level"],x["name"])),skills=skills,specials=[],sources=source_rows,
                rules=dict(source_id=edition+"-rules",metadata=metadata,summoning=methods))

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--edition",choices=PROFILES,required=True)
    parser.add_argument("--check",action="store_true")
    args=parser.parse_args();snapshot=build(inputs(args.edition),args.edition);target=DIR/(args.edition+".json")
    content=json.dumps(snapshot,ensure_ascii=False,indent=2)+"\n"
    if args.check:require(target.read_text("utf8")==content,"Outdated "+target.name)
    else:target.write_text(content,encoding="utf8",newline="\n")
    for section in ("entities","skills","sources","specials"):print(section,len(snapshot[section]))
    print("methods",dict(Counter(m["kind"] for rows in snapshot["rules"]["summoning"].values() for m in rows)))

if __name__=="__main__":main()
