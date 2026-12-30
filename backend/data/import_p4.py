"""Offline original Persona 4 (2008 PS2) candidate, never Golden fallback."""
import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

DIR = Path(__file__).resolve().parent
RAW = DIR / "raw_p4"
TARGET = DIR / "p4.json"
EDITION = "p4"
IMPORTED = "2026-12-29"
REV = "3f1444fe8760c78ffe58a7c94e60a6a46bf5ef33"
REPO = "https://raw.githubusercontent.com/aqiu384/megaten-fusion-tool/" + REV + "/"
OMOTEURA = "https://omoteura.com/persona4/"
WIKIDOT = "https://persona4.wikidot.com/"
ATWIKI_ROSTER = "https://w.atwiki.jp/persona4/pages/46.html"
ATWIKI_CHART = "https://w.atwiki.jp/persona4/pages/109.html"
ATWIKI_SPECIAL = "https://w.atwiki.jp/persona-4/pages/19.html"
PLAYER_INHERITANCE = "https://gamefaqs.gamespot.com/ps2/945498-shin-megami-tensei-persona-4/answers/61539-how-do-i-create-an-izanagi"
PLAYER_RANKS = "https://gamefaqs.gamespot.com/ps2/945498-shin-megami-tensei-persona-4/answers/62215-can-any-skill-be-transferred-through-fusion"
WORLD_GUIDE = "https://w.atwiki.jp/kwskp4/pages/70.html"
WORLD_PLAYER = "https://gamefaqs.gamespot.com/ps2/945498-shin-megami-tensei-persona-4/answers/32000-can-you-register-izanagi-no-okami-in-the-compendium"
REQUIRED = {"comp-config.json", "demon-data.json", "skill-data.json", "fusion-chart.json", "special-recipes.json",
            "demon-unlocks.json", "inheritance-types.json", "skill-effects.json", "LICENSE.md"}
REFERENCES = {"p4_reference.json": "3a94048ffd92797bf3db00b7843771fbbd8a2f98d9f45ca6f6413e711e545f40",
              "p4_reference_recipes.json": "a6ddf29cf9c67e5e094c777784deb06e93b8e7c9c2c4121a41320a6635b1dd7c"}
AFFINITIES = ("phys", "fire", "ice", "electric", "wind", "light", "dark", "almighty")
SCHOOLS = (*AFFINITIES, "ailment", "healing", "support", "passive")
ELEMENTS = dict(zip(("phy", "fir", "ice", "ele", "win", "lig", "dar", "alm", "ail", "rec", "sup", "pas"), SCHOOLS, strict=True))
AFFINITY = {"-": "-", "w": "wk", "s": "rs", "n": "nu", "r": "rp", "d": "ab", "S": "s50"}
AFFINITY_CODES = {"-": "neutral", "wk": "weak", "rs": "resist", "nu": "null", "rp": "repel", "ab": "drain", "s50": "neutral_50"}
ARCANA = ("Fool", "Magician", "Priestess", "Empress", "Emperor", "Hierophant", "Lovers", "Chariot", "Justice", "Hermit", "Fortune", "Strength", "Hanged", "Death", "Temperance", "Devil", "Tower", "Star", "Moon", "Sun", "Judgement")
INHERIT_TYPES = ("phys", "fire", "ice", "elec", "wind", "light", "dark", "almighty", "ailment", "recovery", "support")
FEATURES = {"traits": False, "treasures": False, "skill_cards": False, "heart_items": False, "theurgy": False,
            "fusion_forecast": False, "accidents": False, "randomized_inheritance": False}
WORLD = "Izanagi-no-Okami"
WORLD_FIXED = {"Izanagi", "Sandman", "Nata Taishi", "Girimehkala", "Norn", "Okuninushi", "Orthrus", "Kartikeya", "Mithra", "Tzitzimitl", "Cu Chulainn", "Legion"}
UNVERIFIED_TRIANGLE = [["Emperor", "Tower"]]
LEARNED_CORRECTIONS = {
    "Fortuna": {"Auto-Sukukaja": (40, 39), "Wind Boost": (41, 40)},
    "Ishtar": {"Maziodyne": (73, 72)},
}
CORRECTION_SUPPORT = {
    "Fortuna": "Original PS2 Omoteura personalist11.html, 2009 GameFAQs PeTeRL90 https://gamefaqs.gamespot.com/ps2/945498-shin-megami-tensei-persona-4/faqs/55517 and Wikidot persona support Auto-Sukukaja39/Wind Boost40; original atwiki lists 40/40. Golden values 40/41 are not used in original.",
    "Ishtar": "Original PS2 player report https://gamefaqs.gamespot.com/boards/945498-shin-megami-tensei-persona-4/47348903?page=1 ; original PS2 build guide https://gamefaqs.gamespot.com/ps2/945498-shin-megami-tensei-persona-4/faqs/65252?print=1 and original atwiki/Wikidot explicitly Maziodyne72, not Golden73.",
}
OMOTEURA_STAT_DISAGREEMENTS = {"Kali", "Pyro Jack", "Samael"}
OMOTEURA_AFF_DISAGREEMENTS = {"Alraune", "Andras", "Ares", "Baal Zebul", "Girimehkala", "Kin-Ki", "Kohryu", "Loki", "Nozuchi", "Ose", "Raphael", "Seth", "Shiisaa", "Sui-Ki", "Throne", "Yamata-no-Orochi"}
OMOTEURA_LEARNED_DISAGREEMENTS = {"Attis", "Cu Sith", "Dominion", "Fortuna", "Hanuman", "Odin"}
WIKIDOT_AFF_DISAGREEMENTS = {"Yaksini", "Gabriel", "Eligor", "Niddhoggr", "Suparna"}
WIKIDOT_LEARNED_DISAGREEMENTS = {"Yaksini", "Ishtar", "Atavaka", "Fortuna", "Siegfried", "Satan"}


def require(valid: bool, message: str) -> None:
    if not valid:
        raise ValueError(message)


def source_url(path: str) -> str:
    return REPO + ("" if path == "LICENSE.md" else "src/app/compendium/data/" if path == "skill-effects.json" else "src/app/p4/data/") + path


def source(key: str, file: str, status: str, notes: str, conflicts: str = "") -> dict:
    require((status == "Conflicting") == bool(conflicts), f"Invalid conflict status for {key}")
    return {"id": key, "url": file if file.startswith("https://") else source_url(file),
            "imported": IMPORTED, "status": status, "notes": notes, "conflicts": conflicts}


def inputs() -> dict:
    manifest = json.loads((DIR / "checksums_p4.json").read_text(encoding="utf-8"))
    require(manifest.keys() == REQUIRED, "Unexpected original P4 input manifest")
    raw = {}
    for path, digest in manifest.items():
        file = RAW / path
        require(file.resolve().is_relative_to(RAW.resolve()), "Invalid original P4 input path")
        b = file.read_bytes()
        require(hashlib.sha256(b).hexdigest() == digest, f"Unexpected bytes in {path}")
        if path.endswith(".json"):
            raw[file.stem] = json.loads(b)
        else:
            require(b"public domain" in b, "Unexpected original P4 source license")
    for path, digest in REFERENCES.items():
        b = (DIR / path).read_bytes()
        require(hashlib.sha256(b).hexdigest() == digest, f"Unexpected reference bytes in {path}")
        ref = json.loads(b)
        require(ref["edition"] == EDITION, f"Foreign original P4 reference {path}")
        raw[Path(path).stem] = ref
    return raw


def fusion_data(raw: dict) -> tuple[dict, list[dict]]:
    chart = raw["fusion-chart"]
    ref = raw["p4_reference"]
    require(tuple(chart["races"]) == ARCANA and len(chart["table"]) == 21, "Unexpected original P4 chart identity")
    arc = {a: {a: a} for a in ARCANA}
    triangle = {a: {a: a} for a in ARCANA}
    for i, a in enumerate(ARCANA):
        row = chart["table"][i]
        require(len(row) == len(ARCANA) and row[i] == a, f"Invalid original P4 chart row {a}")
        for j, b in enumerate(ARCANA):
            if i == j:
                continue
            result = row[j]
            table = arc if i < j else triangle
            if result == "-":
                require(i < j, f"Unexpected prohibited original P4 triple chart {a}/{b}")
                continue
            require(result in ARCANA, f"Invalid original P4 chart result {result}")
            table[a][b] = table[b][a] = result
    chart_ref = ref["charts"]
    require(arc == chart_ref["omoteura_arcana"], "Independent original P4 normal chart mismatch")
    def differences(a, b):
        return {(x, y, a[x].get(y), b[x].get(y)) for x in ARCANA for y in ARCANA if a[x].get(y) != b[x].get(y)}
    require(differences(arc, chart_ref["wikidot_arcana"]) == {("Empress", "Lovers", "Hanged", "Justice")}, "Unreviewed PS2 Wikidot normal chart divergence")
    def both(rows):
        return {part for a,b,v,w in rows for part in ((a,b,v,w),(b,a,v,w))}
    require(differences(triangle, chart_ref["omoteura_triangle"]) == both({
        ("Hermit","Hanged","Death","Strength"),("Emperor","Tower","Chariot","Priestess"),
        ("Judgement","Magician","Sun","Magician"),("Judgement","Star","Lovers","Star")}), "Unreviewed original PS2 Omoteura triple chart divergence")
    require(differences(triangle, chart_ref["wikidot_triangle"]) == both({("Fool","Emperor","Hermit","Empress"), ("Lovers","Sun","Emperor","Justice")}), "Unreviewed original PS2 Wikidot triangle chart divergence")
    # Original 2009 ATWiki and Omoteura agree, and independent Wikidot concrete
    # Kali recipe distinguishes Hermit/Hanged Strength from raw Death.
    triangle["Hermit"]["Hanged"] = triangle["Hanged"]["Hermit"] = "Strength"
    # The Emperor/Tower source disagreement remains explicit and non-executable.
    require(sum(map(len, arc.values())) == 423 and sum(map(len, triangle.values())) == 441, "Original P4 chart dimensions changed")
    config = raw["comp-config"]
    require(tuple(config["races"]) == (*ARCANA, "Aeon", "Jester", "World") and tuple(ELEMENTS[e] for e in config["resistElems"]) == AFFINITIES and
            config["skillElems"] == ["ail", "rec", "sup", "spe", "pas"], "Original P4 shared config mismatch")
    require((config["resistCodes"]["-"], config["resistCodes"]["S"], config["resistCodes"]["s"]) == (50100, 50050, 40050), "Original P4 neutral multiplier/resistance distinction changed")
    masks = raw["inheritance-types"]
    require(tuple(masks["inherits"]) == INHERIT_TYPES and masks["elems"] == ["phy", "fir", "ice", "ele", "win", "lig", "dar", "alm", "ail", "rec", "sup", "spe"], "Original P4 school mask identifiers changed")
    require(len(masks["ratios"]) == len(INHERIT_TYPES), "Original P4 inheritance ratio count changed")
    inheritance = {}
    for kind, ratios in zip(INHERIT_TYPES, masks["ratios"], strict=True):
        require(len(ratios) == len(masks["elems"]) and all(type(v) is int and v >= 0 for v in ratios), f"Invalid original P4 mask {kind}")
        allowed = {ELEMENTS[e] for e, v in zip(masks["elems"], ratios, strict=True) if v and e != "spe"}
        inheritance[kind] = [e for e in SCHOOLS if e in allowed | {"passive"}]
    roster = raw["demon-data"]
    require({p["inherits"] for p in roster.values()} == set(INHERIT_TYPES), "Original P4 used mask set changed")
    specials = []
    seen = set()
    require(len(raw["special-recipes"]) == 17 and set(raw["special-recipes"]) == set(ref["specials"]), "Original P4 fixed recipe count changed")
    for n, ingredients in raw["special-recipes"].items():
        key = frozenset(ingredients)
        require(n in roster and n not in key and key <= roster.keys() and len(key) == len(ingredients) and
                2 <= len(key) <= 12 and key not in seen and key == frozenset(ref["specials"][n]), f"Invalid original P4 fixed recipe {n}")
        require((len(key) <= 6 or n == WORLD) and (WORLD not in key), f"Invalid original P4 special operand {n}")
        seen.add(key)
        specials.append(dict(result=n, ingredients=ingredients, source_id="p4-world" if n == WORLD else "p4-special"))
    require(set(raw["special-recipes"][WORLD]) == WORLD_FIXED, "Original P4 World fixed set changed")
    require(Counter(len(s["ingredients"]) for s in specials) == {2:3, 3:1, 4:4, 5:4, 6:4, 12:1}, "Original P4 special recipe sizes changed")
    metadata = {"default_persona": "Izanagi", "affinity_elements": list(AFFINITIES), "affinity_codes": AFFINITY_CODES,
                "skill_elements": list(SCHOOLS), "features": FEATURES, "max_ingredients": 12,
                "inheritance_scope": "ordinary_native_donor", "source_only": ["fusion_forecast", "accidents", "randomized_inheritance"],
                "source_id": "p4-metadata"}
    return {"source_id": "p4-rules", "arcana": arc, "triangle": triangle, "arcana_order": list(ARCANA),
            "unverified_triangle": UNVERIFIED_TRIANGLE, "treasure": {}, "inheritance": inheritance, "metadata": metadata}, specials


def entities(raw: dict, specials: list[dict], sources: list[dict]) -> list[dict]:
    roster = raw["demon-data"]
    ref = raw["p4_reference"]
    jp, en = ref["roster_omoteura"], ref["roster_wikidot"]
    require(len(roster) == 187 and roster.keys() == en.keys() and set(roster)-jp.keys() == {WORLD} and
            len({(p["race"], p["lvl"]) for p in roster.values()}) == 187, "Original P4 roster identity mismatch")
    require({n for n, p in roster.items() if p["race"] == "World"} == {WORLD}, "Original P4 World roster changed")
    blocks = {b["category"]: b for b in raw["demon-unlocks"]}
    require({k: len(v["conditions"]) for k, v in blocks.items()} == {"Story Progression": 1, "Maxed Social Link": 21} and
            all(b["unlocked"] is True for b in blocks.values()), "Original P4 unlock assumptions changed")
    unlocks = {n: cond for block in blocks.values() for n, cond in block["conditions"].items()}
    require(unlocks == ref["unlocks"] and unlocks.keys() <= roster.keys(), "Original P4 independent unlock mismatch")
    require(ref["skill_aliases"] == {"Poisonous Skewer":"Poison Skewer", "Null Silence":"Null Mute", "Resist Silence":"Resist Mute"}, "Original P4 reference skill aliases changed")
    require(ref["name_ja_variants"] == {"Yomotsu-Shikome":"ヨモツシコメ", "Flauros":"フラロウス", "Pazuzu":"パズス"}, "Original P4 Japanese variant facts changed")
    fixed_names = {s["result"] for s in specials}
    rows = []
    observed = defaultdict(set)
    affinity_counts = Counter()
    for n, p in roster.items():
        g, j = en[n], jp.get(n)
        require(p["race"] == g["arcana"] and p["race"] in (*ARCANA, "World") and p["lvl"] == g["level"] and
                type(p["lvl"]) is int and 1 <= p["lvl"] <= 93 and g["name_ja"], f"Original P4 roster identity mismatch {n}")
        require(j is None or j["arcana"] == g["arcana"] and j["level"] == g["level"], f"Original P4 guide identity mismatch {n}")
        require(len(p["stats"]) == 5 and all(type(v) is int and 1 <= v <= 99 for v in p["stats"]) and
                len(p["resists"]) == 8 and set(p["resists"]) <= AFFINITY.keys() and p["resists"][-1] == "-" and
                all(v != "S" or i in (5,6) for i,v in enumerate(p["resists"])) and p["inherits"] in INHERIT_TYPES,
                f"Invalid original P4 base fields {n}")
        require(g["inherits"] == ("none" if n == WORLD else p["inherits"]), f"Original P4 inheritance reference mismatch {n}")
        affinity_counts.update(p["resists"])
        learned = {}
        for k, lv in p["skills"].items():
            if lv in (0.1, 0.2, 0.3, 0.4):
                learned[k] = 0
            else:
                require(type(lv) is int and p["lvl"] < lv <= 99, f"Invalid original P4 learned skill {n}/{k}")
                learned[k] = lv
        require((len(learned) == 12 if n == WORLD else 1 <= len(learned) <= 8), f"Invalid original P4 native skill count {n}")
        conflicts = []
        if j and p["stats"] != j["stats"]:
            observed["omoteura_stat"].add(n)
            conflicts.append(f"Base stats Omoteura {j['stats']} vs selected pinned aqiu {p['stats']}. Selected exact PS2 vector independently corroborated by original ATWiki roster.")
        displayed = p["resists"][:7].replace("S", "-")
        if j and displayed != j["resists"]:
            observed["omoteura_aff"].add(n)
            conflicts.append(f"Seven displayed affinities Omoteura {j['resists']} vs pinned {displayed} (raw {p['resists']}); selected displayed values corroborated by original ATWiki and Wikidot. Hidden S coefficient not independently measured.")
        if displayed != g["resists"]:
            observed["wikidot_aff"].add(n)
            conflicts.append(f"Seven displayed affinities Wikidot {g['resists']} vs pinned {displayed} (raw {p['resists']}); selected displayed values corroborated by original Japanese guide/ATWiki.")
        if j and sorted(learned.values()) != sorted(j["learned_ja"].values()):
            observed["omoteura_learned"].add(n)
            conflicts.append(f"Original Omoteura learned-level multiset {sorted(j['learned_ja'].values())} vs pinned {sorted(learned.values())}; exact Japanese guide links {j['learned_ja']}, pinned English {learned}.")
        if learned != g["learned"]:
            observed["wikidot_learned"].add(n)
            conflicts.append(f"Original Wikidot learned map (three documented aliases normalized) {g['learned']} vs pinned {learned}.")
        if n in LEARNED_CORRECTIONS:
            for k, (old, new) in LEARNED_CORRECTIONS[n].items():
                require(learned[k] == old and g["learned"][k] == new, f"Unreviewed original P4 level correction {n}/{k}")
                learned[k] = new
            require(learned == g["learned"], f"Original P4 corrected learned map mismatch {n}")
            conflicts.append("Selected PS2-only correction: " + CORRECTION_SUPPORT[n])
        sid = "p4-personae"
        if conflicts:
            sid = "p4-persona-" + n
            note = "Original PS2 source disagreement retained. Independent original ATWiki " + ATWIKI_ROSTER + "; Wikidot " + WIKIDOT + "persona; Omoteura " + OMOTEURA + f"personalist{ARCANA.index(p['race'])+1:02d}.html. "
            if n in LEARNED_CORRECTIONS:
                note += CORRECTION_SUPPORT[n]
            else:
                note += "Selected pinned fields independently corroborated by original PS2 ATWiki, not Golden data. Guide skill omissions/level mistakes remain explicit."
            sources.append(source(sid, "demon-data.json", "Conflicting", note, "; ".join(conflicts)))
        condition = unlocks.get(n, "")
        if n == WORLD:
            require(p["lvl"] == 91 and p["inherits"] == "almighty" and p["stats"] == [80]*5 and p["resists"] == "sssssSS-" and n in fixed_names and learned == g["learned"], "Original P4 World source fields changed")
            condition = "New Game Plus after loading True Ending clear data; special fusion unlocked July 12"
            sid = "p4-world"
        conds = ["p4-world" if n == WORLD else "p4-unlocks"] if n in unlocks else []
        rows.append(dict(name=n, name_ja=g["name_ja"], name_ja_source_id="p4-ja", arcana=p["race"],
                         level=p["lvl"], stats=p["stats"], elems=[AFFINITY[v] for v in p["resists"]], skills=learned,
                         trait="", bonus_traits=[], inherits=p["inherits"], area="", floor="", dlc=False,
                         special=n in fixed_names, treasure=False, condition=condition, condition_source_ids=conds, source_id=sid))
    require(observed == {"omoteura_stat":OMOTEURA_STAT_DISAGREEMENTS, "omoteura_aff":OMOTEURA_AFF_DISAGREEMENTS,
                         "omoteura_learned":OMOTEURA_LEARNED_DISAGREEMENTS, "wikidot_aff":WIKIDOT_AFF_DISAGREEMENTS,
                         "wikidot_learned":WIKIDOT_LEARNED_DISAGREEMENTS}, "Original P4 source disagreement sets changed")
    require(affinity_counts == {"-":744, "S":241, "w":184, "n":149, "s":84, "r":60, "d":34} and
            sum(p["resists"][5] == "S" for p in roster.values()) == 124 and sum(p["resists"][6] == "S" for p in roster.values()) == 117, "Original P4 affinity counts changed")
    require(sum(len(p["skills"]) for p in rows) == 1276, "Original P4 learned link count changed")
    return sorted(rows, key=lambda e: (e["level"], e["name"]))


def number_text(value: int | float) -> str:
    return format(value, "g") if isinstance(value, float) else str(value)


def effect_text(row: dict, templates: dict) -> str:
    # Licensed aqiu shared skillRowToEffect; Original P4 costTypes[0] is 2<<10, hence sqrt power.
    rank, cost, power, min_hits, max_hits, acc, crit, mod = row["b"]
    effect, cond, card = row["c"]
    cond_str = templates[cond[3:]] if cond.startswith("FMT") else cond
    mod_str = number_text(mod if mod < 1000 else (int(mod) - 1000) / 100)
    pieces = [f"√{power} pwr" if power else "",
              f"{min_hits}-{max_hits} hits" if min_hits != max_hits else f"{max_hits} hits" if max_hits >= 2 else "",
              f"{acc}% acc" if acc and not 90 <= acc <= 110 else "",
              f"{crit}% crit" if crit > 5 else "",
              "" if cond == "-" else cond_str.replace("$1", mod_str).replace("$2", effect)]
    out = ", ".join(x for x in pieces if x)
    require("$1" not in out and "$2" not in out and "FMT" not in out, f"Original P4 effect unresolved {row['a'][0]}")
    out = out[:1].upper() + out[1:] if not out.startswith("x") else out
    target = row["a"][2]
    return (target + ": " + out) if target != "-" and out else out or (target if target != "-" else "")



def skill_rows(raw: dict, roster: list[dict]) -> list[dict]:
    base = raw["skill-data"]
    catalog = {s["a"][0]: s for s in base.values()}
    require(len(catalog) == len(base) == 467, "Original P4 raw skill identity changed")
    donors = defaultdict(set)
    for p in roster:
        for n in p["skills"]:
            donors[n].add(p["name"])
    require(len(donors) == 275 and donors.keys() <= catalog.keys(), "Original P4 native skill labels changed")
    costs = raw["p4_reference"]["attack_costs_wikidot"]
    require(len(costs) == 117 and costs.keys() <= donors.keys() and all(catalog[n]["b"][1] == v for n,v in costs.items()), "Independent original P4 attack skill cost mismatch")
    result = []
    for n, natural in sorted(donors.items()):
        row = catalog[n]
        require(len(row["a"]) == 3 and len(row["b"]) == 8 and len(row["c"]) == 3 and row["a"][1] in ELEMENTS and
                type(row["b"][0]) in (int,float) and 0 <= row["b"][0] <= 8 and row["b"][0]*2 == int(row["b"][0]*2) and
                type(row["b"][1]) is int and 0 <= row["b"][1] < 2000 and row["b"][1] != 1000, f"Invalid original P4 native skill {n}")
        rank, cost = row["b"][:2]
        transferable = rank != 0
        # Original PS2 has no skill cards. Shared source c[2] labels belong to a
        # later game's acquisition mechanic; never grant a PS2 card path.
        unique = next(iter(natural)) if not transferable and len(natural) == 1 else ""
        cost_text = f"{cost-1000} SP" if cost > 1000 else f"{cost}% HP" if cost else ""
        result.append(dict(name=n, element=ELEMENTS[row["a"][1]], effect=effect_text(row, raw["skill-effects"]),
                           cost=cost_text, unique=unique, transferable=transferable, source_id="p4-skills"))
    require(sum(s["transferable"] for s in result) == 261 and sum(bool(s["unique"]) for s in result) == 11,
            "Original P4 native transfer flags changed")
    return result


def validate_recipe_reference(raw: dict, specials: list[dict]) -> None:
    ref = raw["p4_reference_recipes"]
    roster = raw["demon-data"]
    fixed = {s["result"]: frozenset(s["ingredients"]) for s in specials}
    require(len(ref["specials"]) == 17 and {n:frozenset(v) for n,v in ref["specials"].items()} == fixed, "Original P4 independent fixed reference mismatch")
    examples = ref["examples"]
    require(len(examples) == 16, "Original P4 independent concrete reference count changed")
    for e in examples:
        require(e["result"] in roster and len(e["ingredients"]) in (2,3) and len(set(e["ingredients"])) == len(e["ingredients"]) and
                e["result"] not in e["ingredients"] and set(e["ingredients"]) <= roster.keys() and e["source_url"].startswith("https://"), "Invalid original P4 concrete recipe reference")
        if "current_levels" in e:
            require(len(e["current_levels"]) == len(e["ingredients"]) == 3 and all(type(lv) is int and roster[n]["lvl"] <= lv <= 99 for n,lv in zip(e["ingredients"],e["current_levels"],strict=True)), "Invalid original P4 current-level reference")


def build(raw: dict) -> dict:
    ref = raw["p4_reference"]
    sources = [
        source("p4-personae", "demon-data.json", "Partial", "187 original PS2 player personas, not Golden roster or party/enemy data. Exact original module selects only demon-data and skill-data, not Golden overrides. Full independent Wikidot original names/levels/native skills and 186 original Omoteura Japanese base stats/displayed affinities compared. Per-persona conflicts retained; two original learned-level corrections independently supported. " + REPO + "src/app/p4/compendium.module.ts"),
        source("p4-ja", ref["source_urls"]["wikidot-roster"], "Partial", "187 original PS2 Japanese persona names matched by unique arcana/base level. Omoteura 186 excludes World and differs in three JA spellings Yomotsu-Shikome, Flauros, Pazuzu; Wikidot original spellings corroborated by original ATWiki roster. Twelve English spelling aliases in independent source resolved by canonical unique arcana/level; no ID changes or invented localization. " + ATWIKI_ROSTER),
        source("p4-reference-omoteura", OMOTEURA + "personalist01.html", "Partial", "21 original PS2 Arcana pages explicitly not Golden, all 186 non-World levels matched; three stat, sixteen displayed affinity and six learned-level multiset rows differ from raw pin. Individual conflicts visible. Original ATWiki corroborates selected fields except reviewed original skill corrections. Exact URLs/response SHAs in p4_reference.json."),
        source("p4-reference-wikidot", WIKIDOT + "persona", "Partial", "187/187 original PS2 arcana/base levels identified; 182/187 displayed affinity rows and 181/187 exact ordinary natural skill maps match pinned after three explicit skill-label aliases. 186 non-World inheritance masks match, World has no inheritance. Per-persona discrepancies retained, two PS2-only level corrections. No full independent audit of exact effects or all costs."),
        source("p4-metadata", "comp-config.json", "Verified", "Eight original PS2 ordered affinities and twelve ordinary skill categories, same source config shared with Golden but own original roster. 241 S cells (124 Light,117 Dark): S=50050 and -=50100 share neutral category5, lowercase s=40050 distinct resistance. s50 neutral_50 multiplier 50 vs 100; not generic resistance or absolute instant-kill probability. Original module has no skill cards or manual inheritance; randomized inheritance eligibility only, no simulation. " + REPO + "src/app/pq2/models/compendium.ts"),
        source("p4-skills", "skill-data.json", "Partial", "467 shared raw labels; original P4 uses no Golden overrides. 275 ordinary native player labels and 1276 native links (corrected Fortuna and Ishtar PS2 learned levels only). 117 original independent attack HP/SP costs match exactly: " + WIKIDOT + "skill. Other costs/effects pinned, not independently exhaustive. Original PS2 hasSkillCards=false; 204 shared native card donor labels are not original acquisition evidence and are excluded."),
        source("p4-skill-effects", "skill-effects.json", "Partial", "Licensed pinned effect template renderer with PS2 sqrt-power shorthand and actual raw numerical costs; not copied in-game text. " + REPO + "src/app/pq2/models/skill-importer.ts"),
        source("p4-skill-ranks", REPO + "src/app/p4/compendium.module.ts", "Verified", "14 rank0 original nontransferable skill names explicitly corroborated by original PS2 player guide: " + PLAYER_RANKS + "; 261 ordinary transferable labels, 11 sole owners including Asura Unshaken Will; Heaven's Blade, Heat Riser and Debilitate multi-donor. No card bypass in original. Special mutation-only God's Judgment/Hell's Judgment not modeled native donor skills."),
        source("p4-inheritance", "inheritance-types.json", "Partial", "11 original PS2 masks, 186 non-World types independently matched Wikidot. Positive ratio eligibility and passive generally eligible subject to rank. Original PS2 reroll on material reselect: " + PLAYER_INHERITANCE + ". Randomized slots/weights not simulated; not guaranteed selectable skills, World native-only exception. " + WIKIDOT + "fusiontutor"),
        source("p4-normal-chart", "fusion-chart.json", "Conflicting", "Upper normal half per pinned PersonaFusionChart.initCharts; original Omoteura full normal 231/231 including diagonals, 423 symmetric cells and 9 prohibited unordered pairs. Original Wikidot normal table one asymmetric cell; evidence retained, selected pinned normal chart unchanged. " + OMOTEURA + "personaunion.html", "Wikidot Empress x Lovers forward Justice but reverse Hanged; original Omoteura both Hanged, consistent with pinned Hanged. No asymmetric chart in model."),
        source("p4-triangle-chart", "fusion-chart.json", "Conflicting", "Separate lower triple half (21 arcana, 441 cells). Original Omoteura 227/231, original 2009 ATWiki 229/231, original Wikidot 229/231 vs pin incl diagonals. Source-supported Hermit x Hanged symmetric Strength correction only, Emperor x Tower unresolved explicitly blocked. " + ATWIKI_CHART + "; " + OMOTEURA + "personaunion.html; " + WIKIDOT + "fusiontutor", "Hermit x Hanged pinned Death vs Omoteura and ATWiki Strength; original Wikidot concrete Kali <- Cu Chulainn46 + Gorgon34 + Yatsufusa49 (" + WIKIDOT + "fusion) distinguishes Strength, even though its chart says Death. Corrected Strength. Emperor x Tower pinned/Wikidot Chariot vs Omoteura/ATWiki Priestess: unresolved no claimed result; rules.unverified_triangle. Judgement x Magician pinned/ATWiki/Wikidot Sun vs Omoteura Magician; Judgement x Star pinned/ATWiki/Wikidot Lovers vs Omoteura Star, concrete Ishtar <- Trumpeter+Anubis+Kartikeya supports Lovers. Wikidot extra Fool x Emperor Empress and Lovers x Sun Justice vs pinned/Omoteura/ATWiki Hermit and Emperor; retain corroborated pinned values."),
        source("p4-rules", "fusion-chart.json", "Conflicting", "Original PS2 normal and triple arithmetic, all unlocks assumed; fixed sets first. Normal same-arc base cutoff floor(mean)+1 inclusive (Taotie+Abaddon -> Cu Chulainn and Niddhoggr+Lamia -> Hitokoto-Nushi confirmed original). Distinct normal upper-rank saturation supported four original Wikidot examples. Triple base cutoff floor(mean)+5, highest CURRENT-level ingredient leads, earlier arcana tie, no saturation, exclude every input. Direct triples require current level order; reverse/optimizer base order only. Original 16 concrete controls in p4_reference_recipes.json, not hardware. Original references " + OMOTEURA + "personaunion.html; " + WIKIDOT + "fusiontutor; " + WIKIDOT + "fusion; https://w.atwiki.jp/persona4/pages/115.html", "Emperor x Tower unresolved triangle cell (pinned/Wikidot Chariot vs Omoteura/ATWiki Priestess), no direct distinguishing PS2 confirmation; 3200 base-order combinations blocked as unverified, not impossible. Hermit x Hanged -> Strength source-backed correction affects 6089 patterns. Mixed triple source one-skip flaw: 56 patterns, 46 later eligible/10 none by excluding all inputs per original general rule; not direct tests of all 56. Original same-arc avg-only alternative disproven by 2010 PS2 Taotie+Abaddon->Cu Chulainn https://gamefaqs.gamespot.com/ps2/945498-shin-megami-tensei-persona-4/answers/115691-does-anyone-know-how-to-get-the-persona-chu-chulainn. No game hardware confirmation."),
        source("p4-recipes-reference", WIKIDOT + "fusion", "Partial", "16 concrete source-backed PS2 controls plus all 17 exact independently listed fixed recipes, including current-level lead and base-level cutoff, same-arc inclusive, normal saturation, corrected Hermit/Hanged and Judgement/Star. Exact per-example source and current levels in p4_reference_recipes.json. 2008 official guide Hariti actual example supports tie/level policy despite contradictory prose. Independent examples are not all possible recipes or own hardware verification."),
        source("p4-special", "special-recipes.json", "Verified", "All 17 exact original PS2 fixed material sets match original 2008 ATWiki table " + ATWIKI_SPECIAL + " (three dyads, one triple, four groups each of 4/5/6, one group12). Original group fusions after July12; all unlocks assumed. No arbitrary 4+ combinations."),
        source("p4-unlocks", "demon-unlocks.json", "Verified", "21 max Social Link conditions and original World True Ending clear data match 187 original Wikidot roster conditions. No Golden Aeon or Jester, no separate persona DLC. All unlocks assumed, actual save-state entitlement not read. " + WIKIDOT + "persona"),
        source("p4-world", WORLD_GUIDE, "Conflicting", "Original PS2 World Izanagi-no-Okami Lv91, true-ending clear data and NG+ after July12, exact twelve fixed ingredients. Original nonregistrable, not ingredient and cannot inherit skills, only twelve native skill links. Original player confirmation " + WORLD_PLAYER + "; 2008 original fixed set " + ATWIKI_SPECIAL + "; original Wikidot inheritance Null. Golden inheritance policy deliberately not used.", "Pinned raw inherits almighty has structural mask label; original PS2 Wikidot and player evidence say no skill inheritance, so raw schema label retained as provenance but engine excludes World from ordinary incoming inheritance, donor and material. World natural skills retained."),
        source("p4-source-only", PLAYER_INHERITANCE, "Partial", "Original PS2 randomized inheritance, fusion forecast, accidents and mutation not simulated. Skill card acquisition not available by original module; no Golden card claims. Native-source eligibility only, not guaranteed displayed skill slots, re-roll success, actual compendium prices or save state."),
    ]
    rules, specials = fusion_data(raw)
    roster = entities(raw, specials, sources)
    skills = skill_rows(raw, roster)
    validate_recipe_reference(raw, specials)
    require(len({s["id"] for s in sources}) == len(sources), "Duplicate original P4 source ID")
    return dict(edition=EDITION, entities=roster, skills=skills, specials=specials, sources=sources, rules=rules)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="compare without rewriting p4.json")
    args = parser.parse_args()
    snapshot = build(inputs())
    content = json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n"
    if args.check:
        require(TARGET.read_text(encoding="utf-8") == content, "Outdated p4.json")
    else:
        TARGET.write_text(content, encoding="utf-8", newline="\n")
    for section in ("entities", "skills", "specials", "sources"):
        print(f"{section}: {len(snapshot[section])}")
    print("Conflicting records:", sum(s["status"] == "Conflicting" for s in snapshot["sources"]))
