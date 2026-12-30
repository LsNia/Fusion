"""Offline Persona 1 original-JP-PS1 and PSP source profiles.

Licensed core source is shared explicitly; independent port tables and
documented overlays must not be interpreted as two independent raw pins.
Only actual demon Spell Cards are operands, never owned Persona.
"""
import argparse
import hashlib
import json
from pathlib import Path

DIR=Path(__file__).resolve().parent
REV="3f1444fe8760c78ffe58a7c94e60a6a46bf5ef33"
BASE="https://raw.githubusercontent.com/aqiu384/megaten-fusion-tool/"+REV+"/"
PS1="http://gkwiki3.com/persona/"
PSP="http://p1psp.gkwiki2.com/"
AT="https://w.atwiki.jp/persona1/pages/"
MIX="https://kouryakutsushin.com/persona/"
PIN=BASE+"src/app/p1/data/"
PROFILES={
    "p1-ps1":dict(platform="ps1",roster=PS1+"72.html",enemy=PS1+"36.html",totems=PS1+"64.html",chart=AT+"543.html",skills=203,links=519,native=202,
                 reference_sha="2c335db12e7da59028f1ecd6f939c91acc6300635c683a12cc2360fcf0817456"),
    "p1-psp":dict(platform="psp",roster=PSP+"75.html",enemy=PSP+"36.html",totems=PSP+"66.html",chart=AT+"36.html",skills=205,links=526,native=204,
                 reference_sha="1887423b33ebd4b18716dd3fff69f0fd663b1d91e34b5d92638bc652a52db8e6"),
}
REQUIRED={"LICENSE.md","comp-config.json","demon-data.json","enemy-data.json","element-chart.json","fusion-chart.json","fusion-prereqs.json","growth-types.json","party-affinity.json","skill-data.json","special-recipes.json"}
RAW_PHYS=("s1h","s2h","spr","axe","whi","thr","arr","fis","hgn","agn","sgn","rif","tec","rus")
RAW_MAGIC=("fir","ice","win","ear","ele","nuk","bla","gra","exp","mir","dea","cur","ner","alm")
AFFINITIES=("one_hand_sword","two_hand_sword","spear","axe","whip","thrown","arrow","fist","handgun","machine_gun","shotgun","rifle","technique","rush","fire","ice","wind","earth","electric","nuclear","blast","gravity","expel","miracle","death","curse","nerve","almighty")
SCHOOLS=(*AFFINITIES,"occult","bless","prayer","special","normal")
ELEMENTS=dict(zip((*RAW_PHYS,*RAW_MAGIC,"occ","ble","pra","spe","nor"),SCHOOLS,strict=True))
CODES={"X":"weak_300","x":"weak_200","W":"weak_175","w":"weak_150","V":"weak_125","-":"neutral_100","T":"resist_75","s":"resist_50","S":"resist_25","n":"null","R":"repel_50","r":"repel_100","Q":"repel_200","D":"drain_50","d":"drain_100"}
RAW_CODES={"X":6300,"x":6200,"W":6175,"w":6150,"V":6125,"-":5100,"T":4075,"s":4050,"S":4025,"n":3100,"R":2050,"r":2100,"Q":2200,"D":1050,"d":1100}
FEATURES={"traits":False,"treasures":False,"skill_cards":False,"heart_items":False,"theurgy":False,
          "spell_card_fusion":True,"negotiation":False,"inheritance":False,"accidents":False,"gems":False,"return_items":False}
SOURCE_ONLY=["negotiation","inheritance","accidents","gems","return_items","port_specific_rules"]
STATS=["strength","vitality","dexterity","agility","luck"]
ARCANA=("Magician","Priestess","Empress","Emperor","Hierophant","Lovers","Chariot","Strength","Hermit","Fortune","Justice","Hanged","Death","Temperance","Devil","Tower","Star","Moon","Sun","Judgement","World","Fool")
ORDERS=("Night","Yoma","Fairy","Divine","Fallen","Snake","Drake","Flight","Raptor","Beast","Wilder","Femme","Brute","Jirae","Jaki","Haunt","Spirit","Grave","Foul")
RANKS=(1,3,4,5,7,8)
PSP_UTILITY={"Shouki":("Estoma",3),"Cu Chulainn":("Estoma",5),"Byakko":("Estoma",4),"Urd":("Estoma",4),
             "Quetzalcoatl":("Traesto",4),"Aonbharr":("Traesto",5),"Otohime":("Traesto",3)}
ACCIDENTS={"Kamakura Gongorou","Narukami","Tenjiku Tokubei"}

def require(ok,why):
    if not ok: raise ValueError(why)
def digest(b):return hashlib.sha256(b).hexdigest()
def inputs(edition):
    profile=PROFILES[edition];folder=DIR/"raw_p1_core"
    manifest=json.loads((DIR/"checksums_p1_core.json").read_text("utf8"))
    require(manifest.keys()==REQUIRED,"Wrong P1 core manifest")
    raw={}
    for n,h in manifest.items():
        f=folder/n;require(f.resolve().is_relative_to(folder.resolve()),"Invalid path")
        b=f.read_bytes();require(digest(b)==h,"Changed pin "+n)
        if n.endswith(".json"):raw[f.stem]=json.loads(b)
        else:require(b"public domain" in b,"Unexpected license")
    ref=(DIR/(edition.replace("-","_")+"_reference.json")).read_bytes()
    require(digest(ref)==profile["reference_sha"],"Changed port-specific source facts")
    raw["reference"]=json.loads(ref);require(raw["reference"]["edition"]==edition,"Foreign reference")
    return raw

def source(edition,key,url,status,notes,conflicts=""):
    require((status=="Conflicting")==bool(conflicts),"Unexpected status")
    return dict(id=edition+"-"+key,url=url,imported="2026-12-29",status=status,notes=notes,conflicts=conflicts)

def provenance(edition):
    p=PROFILES[edition];original=edition=="p1-ps1"
    scope="Original Japanese PS1 Megami Ibunroku Persona, SEBEC and Snow Queen Quest. Not the cut North American Revelations: Persona localization." if original else "PSP Shin Megami Tensei: Persona remake, SEBEC and Snow Queen Quest."
    sat_url="https://note.com/de_z_gorzevalus/n/ne0311d8ae532" if original else "https://kojikoji2200.blog.fc2.com/blog-entry-2450.html"
    def s(k,u,st,nt,c=""):return source(edition,k,u,st,nt,c)
    rows=[
      s("metadata",PIN+"comp-config.json","Partial",scope+" Shared licensed pin plus independently checked per-port source overlay; no complete platform equivalence. Ranks 1,3,4,5,7,8, 28 raw damage response coefficients and 33 native/card skill school keys. Use rank, not ordinary level-to-learn. No modern Persona fusion, Tarot, or native donor planner."),
      s("rules",p["chart"],"Partial",scope+" Actual two enemy Spell Cards; two distinct Orders. 9,234 ordinary intended-result pairs +11 exact fixed Totem pairs +14,072 generic Totem routes (23,317 total), calculated after threshold uncertainty exclusions. Neither result readiness nor game-state, actual contact, stock, level, order-dependent stat/skill changes or accidents are simulated."),
      s("personae",PIN+"demon-data.json","Partial","100 exact shared-core Persona identities compared against own port table by unique Arcana/base level. All five stats, base SP and magic attack/defense verified against own port table except documented resolved differences. Other fields, including detailed coefficient affinity, party compatibility, growth, inherited mask and Return item sourced from pin; not full port-specific combat validation."),
      s("ja",p["roster"],"Verified","Own port Japanese display names for all 100 independent roster identities; English canonical identifiers retained for cross-language search, not claiming original US localized names."),
      s("skills",PIN+"skill-data.json","Partial",f"{p['skills']} distinct linked factual native/card-transfer skill labels, {p['links']} native rank links, {p['native']} native labels. Actual equipped Persona has its own SP cost; do not use pin enemy per-spell cost as player spell price. Shared reference power/effect wording only; exact version-specific combat changes not fully adjudicated. Card transfers are source-only labels, not guaranteed transferable or learnable through modeled routes."),
      s("cards",p["enemy"],"Partial","Own port 152/152 independent enemy identities crossmatched by unique Order/base level. Exactly 142 obtainable demon cards in 19 Orders, not Persona. 10 Karma/Fiend/Meta rows excluded. Source pin offers area/transfer reference lists, not fully port-resolved availability or negotiation. Card transfer list is not modeled as selectable inheritance."),
      s("totems",p["totems"],"Conflicting","Own port 40 exact named Totem/result facts; 11 fixed two-card sets and 29 arcana-dependent Totems. Generic exact named Totem applied only when a verified no-item result Arcana equals the Totem target Arcana; no disputed/no-result/Fool bypass. Original PS1 guide https://game.daihouko.com/megaten/persona/64.html and PSP detailed https://w.atwiki.jp/persona1/pages/26.html corroborate generic Arcana condition. Combined original PS/PSP guide "+MIX+"housingu-gattai.htm corroborates fixed combinations. Return/casino/boss/party route acquisition and 142 different card collection for Vishnu are requirements, not verified player holdings.",
        "Both source tables list Rakshasa level4 in Garuda fixed set, but the separately named exact card is Lv42 in both enemy tables and combined guide. Ildanach fullwidth LV58 normalized. Raw pinned 11 exact named card pairs retained."),
      s("chart",p["chart"],"Verified","Own edition independent full 19-Order chart and shared licensed chart compare all171 unordered cross-Order cells (342 symmetric directed); same Order not ordinary. No Fool ordinary output."),
      s("threshold",p["chart"],"Conflicting","Both inclusive and strict base level formula guides exist (floor average+3). Evaluate both and expose only agreeing rank (including saturation); 307 competing non-top boundaries withheld. Source-based model not verified by launching game.",
        "ATWiki inclusive versus "+MIX+"mix-basic.htm and https://wikiwiki.jp/persona/%E3%82%BB%E3%83%AB%E3%83%95%E5%90%88%E4%BD%93%E8%A1%A8 strict. No guessed result at disputed exact boundaries."),
      s("saturation",sat_url,"Partial", "Original PS1 independently documented high-type saturation to highest eligible no-item rank (Loki/Lilim/Pyro Jack)." if original else "PSP independently documented high-card saturation (Kwancha/Gremies intended Otohime and high normal Moon pairs Lilim https://gamefaqs.gamespot.com/boards/924580-shin-megami-tensei-persona/63551971); exclude Totem-only and Fool accident-only."),
      s("source-only",PIN+"element-chart.json","Partial","Gem, colored fusion, latent ability, inherited spell, party compatibility restrictions, negotiation/stock, Return and accidents are reference only; raw gem chart has a malformed Fool row, not normalized into executable result. Rank8 Return item informational. Route availability differs by recruited party and story. No exact damage or random outcome simulation."),
      s("accidents",PIN+"special-recipes.json","Partial","Kamakura Gongorou, Narukami and Tenjiku Tokubei source empty combinations are Fool accident candidates, not fixed empty recipe. No probability or guaranteed recipe."),
      s("overlay",p["roster"],"Conflicting","Actual port-specific differences documented against own independent data. "+("Original Ogun Strength13, Succubus SP27, Yamaoka SP20, seven PSP-only Estoma/Traesto slots absent." if original else "Remake Ogun Strength18, Succubus SP37, Yamaoka SP30, seven PSP utility additions (Estoma/Traesto)."),
        "Shared pin has PSP numeric/native rows; own original full table plus "+AT+"607.html (Ogun13), "+MIX+"persona-a.htm (original SP27/20) and "+AT+"609.html / "+AT+"210.html (Urd Rank4) distinguish ports. Other values unchanged."),
      s("verdandi",AT+("609.html" if original else "210.html"),"Conflicting","Own edition detailed reference verifies Verdandi Media Rank1 and Recarm Rank3, consistent with pin.","Both abbreviated per-port roster guides reverse Media/Recarm. Preserve detailed independently corroborated ranks, not swap."),
      s("urd",AT+("609.html" if original else "210.html"),"Conflicting","Own port detailed reference verifies Urd native rank4 "+("empty, no original Estoma" if original else "Estoma, omitted by abbreviated PSP table")+".","Both abbreviated tables leave rank4 blank; PSP directed ATWiki exact entry confirms utility spell. Original detailed PS table confirms blank."),
      s("manual","https://secure.cdn.us.playstation.com/manuals/classic/games/revelations-persona-manual-en.pdf#page=8" if original else "https://www.manualzz.com/doc/22933881/atlus-shin-megami-tensei--persona-manual","Partial","Official-era manual supports cards/equipped Persona rank/own SP/Return mechanics. Original Japan scope independently established; US Revelations cut Snow Queen content, see Atlus-localization interview https://www.gamedeveloper.com/game-platforms/interview-atlus-talks-translating-i-shin-megami-tensei-persona-i-for-psp. No game run."),
    ]
    return rows

def build(raw,edition):
    p=PROFILES[edition];original=edition=="p1-ps1";ref=raw["reference"];d=raw["demon-data"];en=raw["enemy-data"];skills=raw["skill-data"];cfg=raw["comp-config"];sp=raw["special-recipes"];tot=raw["fusion-prereqs"]
    require(ref["edition"]==edition,"Cross-port reference")
    require(tuple(cfg["races"])==ARCANA+ORDERS+("Karma","Fiend","Meta") and tuple(cfg["presistElems"])==RAW_PHYS and tuple(cfg["mresistElems"])==RAW_MAGIC and cfg["resistCodes"]==RAW_CODES and cfg["learnRanks"]==[0,3,4,5,7,8],"Changed P1 profile")
    require(len(d)==100 and set(ref["roster"])==set(d) and {v["race"] for v in d.values()}==set(ARCANA),"Changed own roster")
    require(len(en)==152 and set(ref["enemies"])==set(en),"Changed own enemies")
    require(len(tot)==40 and set(ref["totems"])==set(tot) and len(sp)==14 and {n for n,parts in sp.items() if not parts}==ACCIDENTS,"Changed Totem or accident facts")
    require(set(tot)<=d.keys() and set(sp)<=d.keys(),"Foreign fixed target")
    cards=[];used=set()
    for name,row in sorted(en.items()):
        jr=ref["enemies"][name]
        require(jr["order"]==row["race"] and jr["level"]==row["lvl"] and bool(jr["ja"]),"Enemy identity mismatch")
        if row["race"] not in ORDERS:continue
        require(bool(row["eager"]) and all(k in skills for k in row.get("transfers",[])),"Invalid obtainable card")
        transfers=row.get("transfers",[]);used.update(transfers)
        cards.append(dict(name=name,name_ja=jr["ja"],order=row["race"],level=row["lvl"],transfers=transfers,areas=row["areas"],source_id=edition+"-cards"))
    require(len(cards)==142 and len(used)==100,"Unexpected actual Spell Card pool")
    card_names={c["name"] for c in cards}
    totems=[]
    for name,item in sorted(tot.items()):
        jr=ref["totems"][name];parts=sp.get(name)
        require(jr["level"]==d[name]["lvl"] and jr["arcana"]==d[name]["race"] and bool(jr["item_ja"]),"Totem identity mismatch")
        if parts:require(len(parts)==2 and len(set(parts))==2 and set(parts)<=card_names and set(jr["ingredients"])==set(parts),"Fixed pair mismatch "+name)
        else:require("ingredients" not in jr,"Unexpected generic Totem pair")
        totems.append(dict(result=name,item=item,ingredients=parts,source_id=edition+"-totems"))
    require(sum(v["ingredients"] is not None for v in totems)==11 and all(v["ingredients"]!=[] for v in totems),"Fixed pair count")
    party=raw["party-affinity"];members=party["party"]
    require(members==["Naoya","Maki","Mark","Nanjo","Brown","Elly","Ayase","Yukino","Reiji"] and set(party["table"])==set(ARCANA),"Changed compatibility profile")
    entities=[];native=set();links=0
    for name,row in sorted(d.items()):
        jr=ref["roster"][name];require(jr["arcana"]==row["race"] and jr["level"]==row["lvl"],"Foreign Persona identity")
        require(len(row["skills"])==len(RANKS) and len(row["presists"])==len(row["mresists"])==14 and set(row["presists"]+row["mresists"])<=CODES.keys(),"Invalid source row")
        stats=row["stats"].copy();atks=row["atks"].copy();condition="";cids=[];sid=edition+"-personae"
        if name in PSP_UTILITY or name in {"Ogun","Succubus","Yamaoka"}:sid=edition+"-overlay"
        if original and name=="Ogun":require(stats[0]==18,"Unexpected Ogun pin");stats[0]=13
        if original and name in {"Succubus","Yamaoka"}:
            expected={"Succubus":(37,27),"Yamaoka":(30,20)}[name];require(atks[0]==expected[0],"Unexpected SP pin");atks[0]=expected[1]
        require(stats==jr["stats"] and atks==[jr["base_sp"],jr["magic_attack"],jr["magic_defense"]],"Independent stat discrepancy "+name)
        learned={}
        for rank,skill in zip(RANKS,row["skills"],strict=True):
            if skill=="-":continue
            if original and PSP_UTILITY.get(name)==(skill,rank):continue
            require(skill in skills and skill not in learned,"Unknown or repeated native skill")
            learned[skill]=rank
        if name=="Verdandi":sid=edition+"-verdandi";require(learned["Media"]==1 and learned["Recarm"]==3,"Conflicting rank choice")
        if name=="Urd":sid=edition+"-urd"
        if name in PSP_UTILITY:
            skill,rank=PSP_UTILITY[name];require((skill not in learned) if original else learned.get(skill)==rank,"Incorrect utility overlay")
        links+=len(learned);used.update(learned);native.update(learned)
        compatibility=row.get("party",party["table"][row["race"]])
        require(len(compatibility)==9 and set(compatibility)<=set("xwsn"),"Invalid compatibility")
        mask=row.get("inherits");require(mask is None or (len(mask)==9 and set(mask)<=set("o-")),"Invalid reference mask")
        if name in ACCIDENTS:
            condition="Fool accident-only candidate; no guaranteed card pair.";cids=[edition+"-accidents"]
        elif name in tot:
            condition="Requires "+tot[name]+". "+("Exact fixed two-card pair." if name in sp else "Use this exact item with a verified ordinary card pair whose result Arcana matches the target.");cids=[edition+"-totems"]
        e=dict(name=name,arcana=row["race"],level=row["lvl"],stats=stats,elems=list(row["presists"]+row["mresists"]),skills=learned,
               trait="",bonus_traits=[],inherits="",area="",floor="",dlc=False,special=False,treasure=False,condition=condition,condition_source_ids=cids,
               source_id=sid,name_ja=jr["ja"],name_ja_source_id=edition+"-ja",
               p1=dict(base_sp=atks[0],magic_attack=atks[1],magic_defense=atks[2],rank_growth=row["growth"],
                       party_affinity=dict(zip(members,compatibility,strict=True)),return_item=row["drop"],subtype=ELEMENTS[row["subtype"]],inheritance_mask=mask))
        entities.append(e)
    require(len(used)==p["skills"] and len(native)==p["native"] and links==p["links"],"Unexpected skill coverage")
    require(sum(r["p1"]["inheritance_mask"] is not None for r in entities)==75,"Unexpected mask count")
    skill_rows=[]
    for name in sorted(used):
        row=skills[name]
        effect=", ".join(([str(row["power"])+" power"] if row.get("power") else [])+([str(row["effect"])] if row.get("effect") else []))
        skill_rows.append(dict(name=name,element=ELEMENTS[row["element"]],effect=effect,cost="Varies (Persona SP)",unique="",transferable=False,source_id=edition+"-skills"))
    fusion=raw["fusion-chart"];require(tuple(fusion["races"])==ORDERS,"Wrong Order chart")
    chart={n:{} for n in ORDERS}
    for i,order in enumerate(ORDERS):
        require(len(fusion["table"][i])==len(ORDERS)-i and fusion["table"][i][0]=="-","Invalid upper chart geometry")
        for j,value in enumerate(fusion["table"][i][1:],i+1):
            require(value in ARCANA and value!="Fool","Unknown result Arcana")
            other=ORDERS[j];chart[order][other]=value;chart[other][order]=value
    require(sum(map(len,chart.values()))==342,"Incomplete chart")
    metadata=dict(default_persona="Seimen Kongou",affinity_elements=list(AFFINITIES),affinity_codes=CODES,skill_elements=list(SCHOOLS),features=FEATURES,source_only=SOURCE_ONLY,
                  inheritance_scope="native_rank_only",source_id=edition+"-metadata",mechanics="spell_card_fusion",stat_elements=STATS,learned_skill_basis="rank",max_ingredients=0,
                  spell_cards_per_fusion=2,platform_coverage=dict(basis="shared_core_with_port_overlay",platform=p["platform"],port_specific_complete=False))
    rules=dict(source_id=edition+"-rules",metadata=metadata,spell_cards=cards,totems=totems,card_fusion=dict(chart=chart,ordinary_threshold="intersection_inclusive_strict",saturate=True,generic_totems="verified_ordinary_arcana",
         source_id=edition+"-chart",threshold_source_id=edition+"-threshold"))
    return dict(edition=edition,entities=entities,skills=skill_rows,specials=[],rules=rules,sources=provenance(edition))

def serialize(snapshot):return (json.dumps(snapshot,ensure_ascii=False,indent=2,sort_keys=True)+"\n").encode("utf8")
def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--edition",choices=PROFILES,required=True);parser.add_argument("--check",action="store_true");args=parser.parse_args()
    edition=args.edition;payload=serialize(build(inputs(edition),edition));dst=DIR/(edition+".json")
    if args.check:
        require(dst.read_bytes()==payload,"Snapshot differs from offline import")
    else:dst.write_bytes(payload)
    print(edition,digest(payload),len(payload),"bytes", "checked" if args.check else "saved")
if __name__=="__main__":main()
