"""Offline Persona 4 Golden candidate, not PS2 Persona 4 or another edition."""
import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

DIR = Path(__file__).resolve().parent
RAW = DIR / "raw_p4g"
TARGET = DIR / "p4g.json"
EDITION = "p4g"
IMPORTED = "2026-12-29"
REV = "3f1444fe8760c78ffe58a7c94e60a6a46bf5ef33"
REPO = "https://raw.githubusercontent.com/aqiu384/megaten-fusion-tool/" + REV + "/"
GUIDE = "https://omoteura.com/persona4/p4g/"
PLAYER_GUIDE = "https://privespa.org/p4g/manual/gousei.html"
AFF_GUIDE = "https://privespa.org/p4g/persona/kanilist.html"
ORIGINAL_WIKI = "https://w.atwiki.jp/persona4_g/pages/43.html"
RECIPE_GUIDE = "https://game-kouryaku.info/persona4g/persona.html"
REQUIRED = {"comp-config.json", "golden-demon-data.json", "skill-data.json", "golden-skill-data.json",
            "golden-fusion-chart.json", "special-recipes.json", "inheritance-types.json", "golden-demon-unlocks.json",
            "skill-effects.json", "LICENSE.md"}
REFERENCES = {"p4g_reference.json": "da6020780ac0b7e21cdf5e9a67de4d189b6587df1d9a9aa631e60e53f3f84494",
              "p4g_reference_recipes.json": "8155fb029d513f1316346953714d6ae1a13b77682482a84763214e2c8b235530"}
AFFINITIES = ("phys", "fire", "ice", "electric", "wind", "light", "dark", "almighty")
SCHOOLS = (*AFFINITIES, "ailment", "healing", "support", "passive")
ELEMENTS = dict(zip(("phy", "fir", "ice", "ele", "win", "lig", "dar", "alm", "ail", "rec", "sup", "pas"), SCHOOLS, strict=True))
AFFINITY = {"-": "-", "w": "wk", "s": "rs", "n": "nu", "r": "rp", "d": "ab", "S": "s50"}
AFFINITY_CODES = {"-": "neutral", "wk": "weak", "rs": "resist", "nu": "null", "rp": "repel", "ab": "drain", "s50": "neutral_50"}
ARCANA = ("Fool", "Magician", "Priestess", "Empress", "Emperor", "Hierophant", "Lovers", "Chariot", "Justice", "Hermit", "Fortune", "Strength", "Hanged", "Death", "Temperance", "Devil", "Tower", "Star", "Moon", "Sun", "Judgement", "Aeon", "Jester")
INHERIT_TYPES = ("phys", "fire", "ice", "elec", "wind", "light", "dark", "almighty", "ailment", "recovery", "support")
FEATURES = {"traits": False, "treasures": False, "skill_cards": False, "heart_items": False, "theurgy": False,
            "fusion_forecast": False, "accidents": False}
WORLD = "Izanagi-no-Okami"
WORLD_FIXED = {"Izanagi", "Sandman", "Nata Taishi", "Girimehkala", "Norn", "Okuninushi", "Orthrus", "Kartikeya", "Mithra", "Tzitzimitl", "Cu Chulainn", "Legion"}
CONFLICT_SUPPORT = {
    "Pyro Jack": "https://privespa.org/p4g/persona/3201.html and https://appmedia.jp/p4g/76402522 support the selected entire stat vector; Kamigame gives agility 23 and is not used to resolve that field.",
    "Kohryu": AFF_GUIDE + " supports Light null and Dark displayed neutral, not Omoteura's reverse pair. The hidden Dark S coefficient is from the pinned numeric source only.",
    "Shiisaa": "https://kamigame.jp/p4g/page/226138651858355667.html supports Light displayed neutral and Dark weak. The hidden Light S coefficient is from the pinned numeric source only.",
}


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
    manifest = json.loads((DIR / "checksums_p4g.json").read_text(encoding="utf-8"))
    require(manifest.keys() == REQUIRED, "Unexpected Golden input manifest")
    raw = {}
    for path, digest in manifest.items():
        file = RAW / path
        require(file.resolve().is_relative_to(RAW.resolve()), "Invalid Golden input path")
        b = file.read_bytes()
        require(hashlib.sha256(b).hexdigest() == digest, f"Unexpected bytes in {path}")
        if path.endswith(".json"):
            raw[file.stem] = json.loads(b)
        else:
            require(b"public domain" in b, "Unexpected Golden source license")
    for path, digest in REFERENCES.items():
        b = (DIR / path).read_bytes()
        require(hashlib.sha256(b).hexdigest() == digest, f"Unexpected reference bytes in {path}")
        ref = json.loads(b)
        require(ref["edition"] == EDITION, f"Foreign Golden reference {path}")
        raw[Path(path).stem] = ref
    return raw


def fusion_data(raw: dict) -> tuple[dict, list[dict]]:
    chart = raw["golden-fusion-chart"]
    ref = raw["p4g_reference"]
    require(tuple(chart["races"]) == ARCANA and len(chart["table"]) == 23, "Unexpected Golden chart identity")
    arc = {a: {a: a} for a in ARCANA}
    triangle = {a: {a: a} for a in ARCANA}
    typo = []
    for i, a in enumerate(ARCANA):
        row = chart["table"][i]
        require(len(row) == len(ARCANA) and row[i] == a, f"Invalid Golden chart row {a}")
        for j, b in enumerate(ARCANA):
            if i == j:
                continue
            result = row[j]
            # PersonaFusionChart.initCharts in pinned code: upper normal; lower triple.
            table = arc if i < j else triangle
            if result == "-":
                require(i < j, f"Unexpected prohibited Golden triple chart {a}/{b}")
                continue
            if result == "Hang":
                require(i < j and (a, b) == ("Empress", "Lovers") and ref["arcana"][a][b] == "Hanged", "Unverified Golden chart typo")
                typo.append((a, b))
                result = "Hanged"
            require(result in ARCANA, f"Invalid Golden chart result {result}")
            table[a][b] = table[b][a] = result
    require(typo == [("Empress", "Lovers")] and arc == ref["arcana"] and triangle == ref["triangle"], "Independent Golden chart mismatch")
    require(sum(map(len, arc.values())) == 511 and sum(map(len, triangle.values())) == 529, "Golden chart dimensions changed")
    config = raw["comp-config"]
    require(tuple(config["races"]) == (*ARCANA, "World") and tuple(ELEMENTS[e] for e in config["resistElems"]) == AFFINITIES and
            config["skillElems"] == ["ail", "rec", "sup", "spe", "pas"], "Golden profile mismatch")
    require((config["resistCodes"]["-"], config["resistCodes"]["S"], config["resistCodes"]["s"]) == (50100, 50050, 40050), "Golden neutral multiplier/resistance distinction changed")
    masks = raw["inheritance-types"]
    require(tuple(masks["inherits"]) == INHERIT_TYPES and masks["elems"] == ["phy", "fir", "ice", "ele", "win", "lig", "dar", "alm", "ail", "rec", "sup", "spe"], "Golden school mask identifiers changed")
    require(len(masks["ratios"]) == len(INHERIT_TYPES), "Golden inheritance ratio count changed")
    inheritance = {}
    for kind, ratios in zip(INHERIT_TYPES, masks["ratios"], strict=True):
        require(len(ratios) == len(masks["elems"]) and all(type(v) is int and v >= 0 for v in ratios), f"Invalid Golden mask {kind}")
        allowed = {ELEMENTS[e] for e, v in zip(masks["elems"], ratios, strict=True) if v and e != "spe"}
        inheritance[kind] = [e for e in SCHOOLS if e in allowed | {"passive"}]
    roster = raw["golden-demon-data"]
    require({p["inherits"] for p in roster.values()} == set(INHERIT_TYPES), "Golden used mask set changed")
    specials = []
    seen = set()
    require(len(raw["special-recipes"]) == 17 and set(raw["special-recipes"]) == set(ref["specials"]), "Golden fixed recipe count changed")
    for n, ingredients in raw["special-recipes"].items():
        key = frozenset(ingredients)
        require(n in roster and n not in key and key <= roster.keys() and len(key) == len(ingredients) and
                2 <= len(key) <= 12 and key not in seen and key == frozenset(ref["specials"][n]), f"Invalid Golden fixed recipe {n}")
        require((len(key) <= 6 or n == WORLD) and (WORLD not in key), f"Invalid Golden special operand {n}")
        seen.add(key)
        specials.append(dict(result=n, ingredients=ingredients, source_id="p4g-world" if n == WORLD else "p4g-special"))
    require(set(raw["special-recipes"][WORLD]) == WORLD_FIXED, "Golden World fixed set changed")
    require(Counter(len(s["ingredients"]) for s in specials) == {2:3, 3:1, 4:4, 5:4, 6:4, 12:1}, "Golden special recipe sizes changed")
    metadata = {"default_persona": "Izanagi", "affinity_elements": list(AFFINITIES), "affinity_codes": AFFINITY_CODES,
                "skill_elements": list(SCHOOLS), "features": FEATURES, "max_ingredients": 12,
                "inheritance_scope": "ordinary_native_donor", "source_only": ["skill_cards", "fusion_forecast", "accidents"],
                "source_id": "p4g-metadata"}
    return {"source_id": "p4g-rules", "arcana": arc, "triangle": triangle, "arcana_order": list(ARCANA),
            "treasure": {}, "inheritance": inheritance, "metadata": metadata}, specials


def entities(raw: dict, specials: list[dict], sources: list[dict]) -> list[dict]:
    roster = raw["golden-demon-data"]
    ref = raw["p4g_reference"]
    require(len(roster) == 205 and roster.keys() == ref["roster"].keys() and
            len({(p["race"], p["lvl"]) for p in roster.values()}) == 205, "Golden roster identity mismatch")
    require({n for n, p in roster.items() if p["race"] == "World"} == {WORLD}, "Golden World roster changed")
    blocks = {b["category"]: b for b in raw["golden-demon-unlocks"]}
    require({k: len(v["conditions"]) for k, v in blocks.items()} == {"Story Progression": 1, "Maxed Social Link": 23} and
            all(b["unlocked"] is True for b in blocks.values()), "Golden unlock assumptions changed")
    unlocks = {n: cond for block in blocks.values() for n, cond in block["conditions"].items()}
    require(unlocks == ref["unlocks"] and unlocks.keys() <= roster.keys(), "Golden source unlock comparison mismatch")
    fixed_names = {s["result"] for s in specials}
    rows = []
    disagreements = set()
    affinity_counts = Counter()
    for n, p in roster.items():
        guide = ref["roster"][n]
        require(p["race"] == guide["arcana"] and p["race"] in (*ARCANA, "World") and p["lvl"] == guide["level"] and
                type(p["lvl"]) is int and 1 <= p["lvl"] <= 93 and guide["name_ja"], f"Golden roster identity mismatch {n}")
        require(len(p["stats"]) == 5 and all(type(v) is int and 1 <= v <= 99 for v in p["stats"]) and
                len(p["resists"]) == 8 and set(p["resists"]) <= AFFINITY.keys() and p["resists"][-1] == "-" and
                all(v != "S" or i in (5, 6) for i, v in enumerate(p["resists"])) and p["inherits"] in INHERIT_TYPES,
                f"Invalid Golden base fields {n}")
        affinity_counts.update(p["resists"])
        learned = {}
        for k, lv in p["skills"].items():
            if lv in (0.1, 0.2, 0.3, 0.4):
                learned[k] = 0
            else:
                require(type(lv) is int and p["lvl"] < lv <= 99, f"Invalid Golden learned skill {n}/{k}")
                learned[k] = lv
        require((len(learned) == 12 if n == WORLD else 1 <= len(learned) <= 8), f"Invalid Golden ordinary learned count {n}")
        conflicts = []
        if p["stats"] != guide["stats"]:
            require(n == "Pyro Jack" and (p["stats"], guide["stats"]) == ([16,26,19,22,20], [16,29,19,22,20]), f"Unreviewed Golden stat conflict {n}")
            conflicts.append(f"Base stats Omoteura {guide['stats']} vs selected pinned aqiu {p['stats']}. A third guide Kamigame gives agility 23; two original Golden independent guides agree with selected full vector.")
        displayed = p["resists"][:7].replace("S", "-")
        if displayed != guide["resists"]:
            require((n, p["resists"], guide["resists"]) in {("Kohryu", "---r-nS-", "---r--n"), ("Shiisaa", "-wsn-Sw-", "-wsn-w-")}, f"Unreviewed Golden affinity conflict {n}")
            conflicts.append(f"Displayed seven affinities Omoteura {guide['resists']} vs selected pinned aqiu {displayed}; raw eight codes {p['resists']}. Uppercase S is a separate neutral coefficient, not ordinary resistance.")
        sid = "p4g-personae"
        if conflicts:
            disagreements.add(n)
            sid = "p4g-persona-" + n
            sources.append(source(sid, "golden-demon-data.json", "Conflicting", "Selected pinned Golden fields; retained independent conflicting values. " + CONFLICT_SUPPORT[n] + " Omoteura: " + GUIDE + "persona-list.html", "; ".join(conflicts)))
        condition = unlocks.get(n, "")
        if n == WORLD:
            require(p["lvl"] == 91 and p["inherits"] == "almighty" and p["stats"] == [80]*5 and p["resists"] == "sssssSS-" and n in fixed_names, "Golden World source fields changed")
            condition = "New Game Plus after loading True Ending clear data"
            sid = "p4g-world"
        conds = ["p4g-world" if n == WORLD else "p4g-unlocks"] if n in unlocks else []
        rows.append(dict(name=n, name_ja=guide["name_ja"], name_ja_source_id="p4g-ja", arcana=p["race"],
                         level=p["lvl"], stats=p["stats"], elems=[AFFINITY[v] for v in p["resists"]], skills=learned,
                         trait="", bonus_traits=[], inherits=p["inherits"], area="", floor="", dlc=False,
                         special=n in fixed_names, treasure=False, condition=condition, condition_source_ids=conds, source_id=sid))
    require(disagreements == set(CONFLICT_SUPPORT), "Golden source disagreement roster changed")
    require(affinity_counts == {"-":836, "S":241, "w":202, "n":164, "s":102, "r":60, "d":35}, "Golden affinity counts changed")
    require(sum(len(p["skills"]) for p in rows) == 1398, "Golden learned link count changed")
    return sorted(rows, key=lambda e: (e["level"], e["name"]))


def number_text(value: int | float) -> str:
    return format(value, "g") if isinstance(value, float) else str(value)


def effect_text(row: dict, templates: dict) -> str:
    # Licensed aqiu shared skillRowToEffect; P4 costTypes[0] is 2<<10, hence sqrt power.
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
    require("$1" not in out and "$2" not in out and "FMT" not in out, f"Golden effect unresolved {row['a'][0]}")
    out = out[:1].upper() + out[1:] if not out.startswith("x") else out
    target = row["a"][2]
    return (target + ": " + out) if target != "-" and out else out or (target if target != "-" else "")


def skill_rows(raw: dict, roster: list[dict]) -> list[dict]:
    base, overrides = raw["skill-data"], raw["golden-skill-data"]
    # Pinned P4 module loads shared table then Golden overrides by original skill ID.
    # Never substitute a PS2 persona's roster or its skill links.
    require(len(base) == 467 and len(overrides) == 53 and overrides.keys() <= base.keys() and
            all(overrides[k]["a"][0] == base[k]["a"][0] for k in overrides), "Golden skill overrides changed")
    merged = base | overrides
    catalog = {s["a"][0]: (i, s) for i, s in merged.items()}
    require(len(catalog) == len(merged) == 467, "Golden raw skill identities changed")
    donors = defaultdict(set)
    for p in roster:
        for n in p["skills"]:
            donors[n].add(p["name"])
    require(len(donors) == 277 and donors.keys() <= catalog.keys(), "Golden native skill labels changed")
    require(sum(v["c"][2] != "-" for v in merged.values()) == 205 and
            sum(catalog[n][1]["c"][2] != "-" for n in donors) == 205, "Golden source-only skill card coverage changed")
    result = []
    for n, natural in sorted(donors.items()):
        i, row = catalog[n]
        require(len(row["a"]) == 3 and len(row["b"]) == 8 and len(row["c"]) == 3 and row["a"][1] in ELEMENTS and
                type(row["b"][0]) in (int, float) and 0 <= row["b"][0] <= 8 and row["b"][0] * 2 == int(row["b"][0] * 2) and
                type(row["b"][1]) is int and 0 <= row["b"][1] < 2000 and row["b"][1] != 1000, f"Invalid Golden native skill {n}")
        rank, cost = row["b"][:2]
        transferable = rank != 0
        unique = next(iter(natural)) if not transferable and len(natural) == 1 and row["c"][2] == "-" else ""
        cost_text = f"{cost - 1000} SP" if cost > 1000 else f"{cost}% HP" if cost else ""
        result.append(dict(name=n, element=ELEMENTS[row["a"][1]], effect=effect_text(row, raw["skill-effects"]),
                           cost=cost_text, unique=unique, transferable=transferable, source_id="p4g-golden-skills" if i in overrides else "p4g-shared-skills"))
    require(sum(s["transferable"] for s in result) == 263 and sum(bool(s["unique"]) for s in result) == 10,
            "Golden ordinary transfer flags changed")
    return result


def validate_recipe_reference(raw: dict, specials: list[dict]) -> None:
    ref = raw["p4g_reference_recipes"]
    roster = raw["golden-demon-data"]
    recipes = ref["recipes"]
    require(len(recipes) == 205 and recipes.keys() == roster.keys(), "Golden independent recipe coverage changed")
    fixed = {s["result"]: frozenset(s["ingredients"]) for s in specials}
    require(all(frozenset(recipes[n]) == parts for n, parts in fixed.items()), "Independent Golden fixed recipe mismatch")
    require(all(len(parts) == len(set(parts)) and set(parts) <= roster.keys() and n not in parts for n, parts in recipes.items()), "Invalid Golden independent recipe operand")
    require(ref["source_level_conflicts"] == [{"target": "Lucifer", "ingredient": "Anubis", "guide_level": 64, "canonical_level": 59}], "Unreviewed Golden recipe reference level discrepancy")
    require(ref["source_spelling_variants"] == {"Parvati": "パールバディ"}, "Unreviewed Golden recipe reference spelling")
    # Candidate adapter tests evaluate these actual facts independently, including 47 ordinary triples.
    counts = Counter(len(parts) for n, parts in recipes.items() if n not in fixed)
    require(counts == {2:141, 3:47}, "Independent Golden ordinary recipe coverage changed")


def build(raw: dict) -> dict:
    ref = raw["p4g_reference"]
    sources = [
        source("p4g-personae", "golden-demon-data.json", "Partial", "205 player personas from the full Golden roster, including Jester/Aeon and World. No PS2-roster fallback, party/enemy data or later game. Independent Golden roster compared; three per-persona conflicts retained and selected fields corroborated. Native learned links from pinned Golden source; not a full independent learned-skill/cost audit."),
        source("p4g-ja", ref["source_urls"]["roster"], "Verified", "205 Japanese Golden persona names matched by unique canonical arcana/base level. English canonical names remain stable. Jester includes the Hunger progression; no invented skill or localized canonical names."),
        source("p4g-reference-roster", ref["source_urls"]["roster"], "Partial", "All 205 Golden names and levels match pinned roster. 204/205 base stat vectors and 203/205 displayed seven-affinity rows match; Pyro Jack, Kohryu and Shiisaa conflicts individually attributable and selected values independently supported. Guide displays neutral for hidden S coefficient, not independent numeric confirmation."),
        source("p4g-metadata", "comp-config.json", "Verified", "Eight ordered Golden affinities, twelve ordinary skill categories; source uppercase S code 50050 and neutral minus 50100 share neutral category5, while lowercase s code40050 differs. Exactly 241 S cells in Light/Dark positions retained as s50 neutral_50. This is a relative source coefficient, not an absolute instant-kill chance or generic resistance. No traits, treasure, Heart or Theurgy mechanics. Skill cards, forecast and accidents source-only. Decoding source " + REPO + "src/app/pq2/models/compendium.ts"),
        source("p4g-shared-skills", "skill-data.json", "Partial", "Golden module loads shared P4/P4G skill table then 53 Golden overrides, by exact source ID. Only 277 native ordinary player labels from the Golden roster become Skill rows (1398 learned links across 205 personas), not all 467 source labels. Costs and effect shorthand derived from licensed source; no independent exhaustive skill cost or effect review."),
        source("p4g-golden-skills", "golden-skill-data.json", "Partial", "Exactly 53 Golden overrides on 467 shared raw labels; no vanilla override in the reverse direction. Filter to actual natural donor labels. Raw data retains nonmodeled card source. Golden source module " + REPO + "src/app/p4/compendium.module.ts"),
        source("p4g-skill-effects", "skill-effects.json", "Partial", "Licensed exact shared effect templates and Golden sqrt-power shorthand, not copied in-game flavor text. Source renderer " + REPO + "src/app/pq2/models/skill-importer.ts"),
        source("p4g-skill-ranks", REPO + "src/app/p4/compendium.module.ts", "Partial", "Golden native ranks include fractional positive values and rank0 restriction. 263 rank>0 labels ordinary transferable, 14 rank0 native-only via ordinary fusion. Ten unique owners; Heaven's Blade, Heat Riser and Debilitate multi-donor and Unshaken Will card acquisition not falsely given a unique owner. Independent original Golden nontransferable list and card caveat: " + PLAYER_GUIDE),
        source("p4g-inheritance", "inheritance-types.json", "Partial", "11 Golden inheritance masks; positive ratio allows the corresponding ordinary school, passive universally eligible subject to rank and signature constraints. Nonordinary spe excluded. Original Golden inheritance restrictions " + PLAYER_GUIDE + ". No exact slot count, forecast or card acquisition simulation."),
        source("p4g-normal-chart", "golden-fusion-chart.json", "Conflicting", "Upper triangle is normal per pinned PersonaFusionChart.initCharts. 275/276 unordered cells (including diagonals) match independent Golden Omoteura chart before correction; all match after one verified typo correction. Nine prohibited pairs absent; diagonal identity. " + ref["source_urls"]["arcana"], "Raw invalid result Hang on Empress x Lovers; both directions of independent Golden normal chart explicitly Hanged. Only this label correction applied."),
        source("p4g-triangle-chart", ref["source_urls"]["triangle"], "Verified", "All 276 unordered Golden triangle-chart cells (including diagonals) match lower pinned half; 529 directed/diagonal cells. Separate from normal chart. 23 chart arcana; World excluded."),
        source("p4g-rules", "golden-fusion-chart.json", "Conflicting", "Golden normal dyads, same-arcana, separate ordinary three-persona rules and exact fixed sets; all unlocks assumed. For ordinary triples actual current levels determine ordering of the highest ingredient; route planner enumerates base-order recipes only, and current-level variants require explicit current inputs. Independent Golden mechanics " + GUIDE + "mix01.html; " + ORIGINAL_WIKI + "; " + PLAYER_GUIDE + ". No actual game-hardware execution or arbitrary player-state guarantee. Three disputed cross-arcana self-output dyads excluded from direct/reverse/optimizer as unverified, not impossible; do not silently substitute another result.", "Pinned calculator and https://gameludens.com/tool/p4g/en/personas/Atavaka/ list Atavaka (72) as its own result with Chernobog (62), Seiten Taisei (68), or Magatsu-Izanagi (77) (cutoffs 68, 71, 75). Independent Golden mechanics guides do not settle this boundary and no direct game confirmation was obtained. No alternative Thor result claimed. Separate ordinary mixed-triple boundary: pinned per-triple-fusions.ts skips only the first matching ingredient when selecting the next rank, which can return a second input. Exclude all inputs, ascend to the next eligible rank, and return no eligible result if none remains (no triple saturation). Source-supported examples Ukobach + Nozuchi + Yamata-no-Orochi -> Alraune at https://p4g.gamekouryaku-no-ki.com/combine/164/t3?mat=136 ; Forneus + Nozuchi + Yamata-no-Orochi -> Alraune at https://p4g.gamekouryaku-no-ki.com/combine/164/t3?mat=82 ; Ukobach + Yamata-no-Orochi + Alraune -> Girimehkala at https://p4g.gamekouryaku-no-ki.com/combine/165/t3?mat=136 . Derived 62 mixed base-order patterns: 48 later eligible and 14 no eligible; three distinguishing positive guide cases corroborated, not 62 direct in-game tests."),
        source("p4g-recipes-reference", RECIPE_GUIDE, "Conflicting", "205 independent concrete Golden fusion examples: 17 fixed, 141 ordinary dyads, 47 ordinary triples. Candidate engine independently compared all 205 including base-order triple examples; not own hardware. Canonical unique arcana/base level locates ingredient names. Separate exact recipe reference includes source level/spelling variants.", "Lucifer ingredient Anubis listed Lv64 in independent guide, actual Judgement Lv59 agrees pinned and Omoteura. Guide spells Parvati differently; unique arcana/base level and special set identify same persona."),
        source("p4g-special", "special-recipes.json", "Verified", "All 17 exact Golden fixed recipe ingredient sets match " + ref["source_urls"]["specials"] + ". Three fixed dyads, one fixed triple, four groups each of 4/5/6, one group of 12. Fixed groups precede ordinary triple/dyad resolution; no arbitrary 4+ combinations."),
        source("p4g-unlocks", "golden-demon-unlocks.json", "Verified", "23 max Social Link conditions and 1 True Ending clear-data condition match original Golden special/unlock guide: " + ref["source_urls"]["specials"] + ". All unlocked scenario, not actual save-state entitlement. Persona roster does not assume separate DLC personas."),
        source("p4g-world", ref["source_urls"]["specials"], "Partial", "Golden Izanagi-no-Okami Lv91, twelve exact ingredients and loading True Ending clear data in New Game Plus. World has no normal/triple arcana chart and is not usable as fusion material or registrable; Golden can inherit compatible skills. Do not copy vanilla PS2 inheritance restriction. Cannot plan World as a donor ingredient. Native learned links retained. Golden inheritance explicitly supported by https://privespa.org/p4g/persona/9101.html ; nonregistration and material exclusion corroborated by https://appmedia.jp/p4g/76402936 and original 2020 Golden player guide https://steamcommunity.com/sharedfiles/filedetails/?id=2130464319."),
        source("p4g-source-only", PLAYER_GUIDE, "Partial", "205 native skill labels have card acquisition references retained in raw sources only; fusion forecast, accidents, mutation, skill card routes, compendium save/prices and additional acquisition pathways not simulated. Skill absence here is not an in-game impossibility claim."),
    ]
    rules, specials = fusion_data(raw)
    roster = entities(raw, specials, sources)
    skills = skill_rows(raw, roster)
    validate_recipe_reference(raw, specials)
    require(len({s["id"] for s in sources}) == len(sources), "Duplicate Golden source ID")
    return dict(edition=EDITION, entities=roster, skills=skills, specials=specials, sources=sources, rules=rules)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="compare without rewriting p4g.json")
    args = parser.parse_args()
    snapshot = build(inputs())
    content = json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n"
    if args.check:
        require(TARGET.read_text(encoding="utf-8") == content, "Outdated p4g.json")
    else:
        TARGET.write_text(content, encoding="utf-8", newline="\n")
    for section in ("entities", "skills", "specials", "sources"):
        print(f"{section}: {len(snapshot[section])}")
    print("Conflicting records:", sum(s["status"] == "Conflicting" for s in snapshot["sources"]))
