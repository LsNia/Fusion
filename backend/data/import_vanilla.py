"""Build the separate 2016 Persona 5 (PS3/PS4) candidate offline; never execute JS."""

import argparse
import ast
import hashlib
import json
import re
from pathlib import Path

DIR = Path(__file__).resolve().parent
RAW = DIR / "raw_p5"
TARGET = DIR / "p5.json"
EDITION = "p5"
IMPORTED = "2026-12-28"
CHIN = "chinhodado/persona5_calculator/802422dad1f5b9eee441e594e738aceaeb9e5a85"
AQIU = "aqiu384/megaten-fusion-tool/3f1444fe8760c78ffe58a7c94e60a6a46bf5ef33"
GROUP_GUIDE = "https://omoteura.com/persona5/fusion-persona-special.html"
RULE_GUIDE = "https://omoteura.com/persona5/fusion-persona-rule.html"
CHART_GUIDE = "https://omoteura.com/persona5/fusion-persona-table.html"
SKILL_GUIDE = "https://megatenwiki.com/wiki/Skills_in_Persona_5"
REQUIRED = {
    "Data5.js", "PersonaData.js", "SkillData.js", "LICENSE",
    "aqiu/demon-data.json", "aqiu/skill-data.json", "aqiu/fusion-chart.json",
    "aqiu/element-chart.json", "aqiu/special-recipes.json",
    "aqiu/demon-unlocks.json", "aqiu/fusion-prereqs.json",
    "aqiu/inheritance-types.json", "aqiu/LICENSE.md",
}
REFERENCES = {
    "p5_evidence.json": "2656022857710d5f37a82816773065cff5accfc178ad4cb0df65914a2dbb459c",
    "p5_reference.json": "461e8a523d90365451f320ae009f64f288a63c3beb19fbb47ed97cd69b03d30b",
    "p5_rule_reference.json": "01ea8da88b4aa7c38758518d23daf7afc4d30dd6c5d864218c4e6eecf4ca50da",
}
CATEGORIES = ("phys", "gun", "fire", "ice", "electric", "wind", "psy", "nuclear",
              "bless", "curse", "healing", "ailment")
AFFINITY = {"-": "-", "s": "rs", "w": "wk", "n": "nu", "r": "rp", "d": "ab"}
INHERITS = {"nuke": "Nuclear", "elec": "Electric", "phys": "Physical", "none": ""}
SKILL_TYPES = {"pas": "passive", "sup": "support", "ail": "ailment",
               "phy": "phys", "alm": "almighty", "ble": "bless", "cur": "curse",
               "fir": "fire", "ice": "ice", "ele": "electric", "rec": "healing",
               "gun": "gun", "win": "wind", "psy": "psy", "nuk": "nuclear"}
# Explicit names from the original edition; retain chinhodado's persona IDs.
NAMES = {"Arsene": "Arsène", "Asura": "Asura-Ou", "Koropokkuru": "Koropokguru"}
# Same donors/levels and effects or categories in the two sources. Use the
# aqiu skill label in this edition and preserve the alternate label.
SKILL_ALIASES = {
    "Dodge Physical": "Dodge Phys", "Evade Physical": "Evade Phys",
    "Devil Smile": "Evil Smile", "Makajamon": "Makajamaon",
    "Rat Fang": "Cornered Fang", "Rainy Play": "Climate Decorum",
    **{f"Absorb {element}": f"Drain {element}" for element in (
        "Bless", "Curse", "Elec", "Fire", "Ice", "Nuke", "Phys", "Psy", "Wind"
    )},
}
# Original guide and both pinned charts disagree only on these cells.
# The explicit original spwiki chart + guide support the correction for
# Strength; spwiki's reported in-game restriction supports the Chariot omission.
PAIR_DISPUTES = {
    ("Chariot", "Judgement"): "Hierophant",
    ("Strength", "Judgement"): "Fortune",
}
PAIR_CONFLICT = (
    "Omoteura original chart: Chariot + Judgement = Hierophant; "
    "Strength + Judgement = Fortune. Both pinned original charts omit both pairs. "
    "Original spwiki table and reverse lookup confirm Strength + Judgement = Fortune; "
    "its explicit in-game restriction confirms Chariot + Judgement has no result. "
    "Apply only the Strength correction; retain both source disagreements."
)
SPWIKI_CHART = "https://spwiki.net/persona5/wikis/393.html"
SPWIKI_EXAMPLES = "https://spwiki.net/persona5/wikis/207.html"
CHIN_ENGINE = "https://github.com/" + CHIN.replace("/802422", "/blob/802422") + "/src/FusionCalculator.ts"
AQIU_ENGINE = ("https://github.com/" + AQIU.replace("/3f1444", "/blob/3f1444") +
               "/src/app/compendium/fusions/smt-nonelem-fusions.ts")
OVERFLOW_CONFLICT = (
    "Pinned chinhodado fuseNormal returns no result above the highest eligible "
    "rank; pinned aqiu findBin selects the highest eligible rank. "
    "Original spwiki examples Vishnu (83) + Yoshitsune (79) = Mother Harlot (80) "
    "and Belial (68) + Lakshmi (69) = Bishamonten (67), plus a 2016 PS4 build "
    "Zaou-Gongen (80) + Sandalphon (75) = Futsunushi (76), support saturation. "
    "Use the latter policy; no independent execution on game hardware."
)


def require(valid: bool, message: str) -> None:
    if not valid:
        raise ValueError(message)


def name(value: str) -> str:
    return NAMES.get(value, value)


def arcana(value: str) -> str:
    return "Hanged" if value == "Hanged Man" else value


def skill_name(value: str) -> str:
    return SKILL_ALIASES.get(value, value)


def source_url(path: str) -> str:
    if path.startswith("aqiu/"):
        file = path.removeprefix("aqiu/")
        remote = AQIU + ("/" if file == "LICENSE.md" else "/src/app/p5/data/")
    else:
        file = path
        remote = CHIN + ("/" if file == "LICENSE" else "/data/")
    return "https://raw.githubusercontent.com/" + remote + file


def inputs() -> dict:
    hashes = json.loads((DIR / "checksums_p5.json").read_text(encoding="utf-8"))
    require(hashes.keys() == REQUIRED, "Unexpected P5 input manifest")
    data = {}
    for path, digest in hashes.items():
        local = RAW / path
        require(local.resolve().is_relative_to(RAW.resolve()), "Invalid P5 input path")
        raw = local.read_bytes()
        require(hashlib.sha256(raw).hexdigest() == digest, f"Unexpected bytes in {path}")
        if path.endswith(".json"):
            data[local.stem] = json.loads(raw)
        elif path == "Data5.js":
            for part in re.split(r"(?m)^\s*var ", raw.decode("utf-8")):
                if not part.strip():
                    continue
                key, value = part.split(" = ", 1)
                require(key not in data and key in {
                    "rarePersonae", "rareCombos", "arcana2Combos", "specialCombos",
                    "dlcPersona", "inheritanceChart",
                }, f"Unexpected P5 rule declaration {key}")
                value = re.sub(r"(?m)^\s*//.*$", "", value).strip().removesuffix(";")
                data[key] = ast.literal_eval(value)
        elif path in {"PersonaData.js", "SkillData.js"}:
            # One leading attribution comment and one known static declaration.
            text = raw.decode("utf-8")
            key, value = text.split("var ", 1)[1].split(" = ", 1)
            require(key == ("personaMap" if path == "PersonaData.js" else "skillMap"),
                    "Unexpected P5 catalogue declaration")
            value = value.strip().removesuffix(";")
            if path == "SkillData.js":
                # Four upstream unquoted fuse keys, not arbitrary Javascript.
                require(len(re.findall(r"(?m)^\s*fuse:", value)) == 4,
                        "Unexpected unquoted P5 skill fields")
                value = re.sub(r'(?m)^(\s*)fuse:', r'\1"fuse":', value)
            data[key] = json.loads(value)
    for path, digest in REFERENCES.items():
        raw = (DIR / path).read_bytes()
        require(hashlib.sha256(raw).hexdigest() == digest, f"Unexpected reference bytes in {path}")
        ref = json.loads(raw)
        require(ref["edition"] == EDITION, f"Foreign reference {path}")
        data[Path(path).stem] = ref
    return data


def source(key: str, file: str, status: str, notes: str, conflicts: str = "") -> dict:
    require((status == "Conflicting") == bool(conflicts), f"Invalid conflict status for {key}")
    return {"id": key, "url": file if file.startswith("https://") else source_url(file),
            "imported": IMPORTED, "status": status, "notes": notes, "conflicts": conflicts}


def review_links(review: dict, ids: list[str]) -> str:
    return "; ".join(f"{sid}: {review['sources'][sid]['url']}" for sid in ids)


def persona_review(raw: dict, n: str, stats: list, elems: list, learned: dict,
                   inherit: str) -> str:
    review = raw["p5_evidence"]
    fields = review["persona"].get(n)
    if not fields:
        return ""
    for field, value in (("stats", stats), ("elems", elems), ("inherits", inherit)):
        require(field not in fields or fields[field] == value,
                f"Independent P5 review mismatch {n}: {field}")
    require(all(learned.get(k) == v for k, v in fields.get("skills", {}).items()),
            f"Independent P5 learned skill review mismatch {n}")
    supported = [f"{field}={value}" for field, value in fields.items() if field != "source_ids"]
    return (" Independent original P5 evidence supports " + ", ".join(supported) +
            ". " + review_links(review, fields["source_ids"]) +
            ". The source disagreement is retained; not a game-hardware test.")


def fusion_data(raw: dict) -> tuple[dict, list[dict]]:
    chart = raw["fusion-chart"]
    arc = {race: {} for race in chart["races"]}
    require(len(arc) == 21, "Unexpected original P5 arcana count")
    for pair in raw["arcana2Combos"]:
        a, b = map(arcana, pair["source"])
        result = arcana(pair["result"])
        require(b not in arc[a] and result in arc, f"Invalid pair {a}/{b}")
        arc[a][b] = arc[b][a] = result
    for i, (a, row) in enumerate(zip(chart["races"], chart["table"], strict=True)):
        require(len(row) == i + 1, f"Bad row for {a}")
        for j, value in enumerate(row):
            b = chart["races"][j]
            require(arc[a].get(b, "-") == (a if a == b else value), f"Pair conflict {a}/{b}")
    reference = raw["p5_rule_reference"]
    disputes = {(a, b): reference["arcana"][a].get(b) for a in arc for b in arc
                if arc[a].get(b) != reference["arcana"][a].get(b)}
    expected = {**PAIR_DISPUTES, **{(b, a): v for (a, b), v in PAIR_DISPUTES.items()}}
    require(disputes == expected and all(b not in arc[a] for a, b in disputes),
            "Changed independent P5 arcana discrepancies")
    # Original 2016 spwiki (table and reverse Fortune list) and Omoteura
    # agree about Strength. Chariot remains prohibited according to spwiki.
    arc["Strength"]["Judgement"] = arc["Judgement"]["Strength"] = "Fortune"

    treasure = {arcana(a): dict(zip(raw["rarePersonae"], values, strict=True))
                for a, values in raw["rareCombos"].items()}
    secondary = raw["element-chart"]
    require(treasure == {a: dict(zip(secondary["elems"], values, strict=True))
                         for a, values in zip(secondary["races"], secondary["table"], strict=True)}
            == reference["treasure"], "P5 treasure shift conflict")
    require(len(raw["rarePersonae"]) == 8 and "Orichalcum" not in raw["rarePersonae"],
            "Unexpected P5 treasure list")

    inheritance = {}
    for category, row in raw["inheritanceChart"].items():
        require(set(row) <= {"✓", "✘"}, f"Invalid P5 inheritance mark for {category}")
        inheritance[category] = [element for element, flag in zip(CATEGORIES, row, strict=True)
                                 if flag == "✓"] + ["support", "passive", "almighty"]
    secondary = raw["inheritance-types"]
    elements = [*CATEGORIES[:10], "ailment", "healing"]
    for key, row in zip(secondary["inherits"], secondary["ratios"], strict=True):
        if key in {"none", "support"}:
            continue
        category = INHERITS.get(key, key.title())
        allowed = {e for e, val in zip(elements, row, strict=True) if val == "o"}
        require(set(inheritance[category]) & set(elements) == allowed,
                f"P5 inheritance mismatch for {category}")
    specials = [{"result": r["result"], "ingredients": r["sources"], "source_id": "p5-special"}
                for r in raw["specialCombos"]]
    require({r["result"]: sorted(r["ingredients"]) for r in specials} ==
            {name(n): sorted(map(name, parts)) for n, parts in raw["special-recipes"].items() if parts}
            == reference["specials"], "P5 special ingredient mismatch")
    return {"source_id": "p5-rules", "arcana": arc, "treasure": treasure,
            "inheritance": inheritance}, specials


def cost_text(cost: int, from_aqiu: bool = False) -> str:
    require(isinstance(cost, int) and cost >= 0, "Invalid P5 skill cost")
    if from_aqiu:
        return f"{cost - 1000} SP" if cost >= 1000 else (f"{cost}% HP" if cost else "")
    if cost < 100:
        return f"{cost}% HP" if cost else ""
    require(cost % 100 == 0, "Invalid P5 SP cost")
    return f"{cost // 100} SP"


def entities(raw: dict, specials: list[dict], sources: list[dict]) -> list[dict]:
    first = raw["personaMap"]
    second = {name(n): p for n, p in raw["demon-data"].items()}
    require(first.keys() == second.keys() and len(first) == 210, "P5 roster mismatch")
    dlc = {n for group in raw["dlcPersona"] for n in group}
    requirement_blocks = raw["demon-unlocks"]
    unlocks = {name(n): text for block in requirement_blocks
               for names, text in block["conditions"].items() for n in names.split(",")}
    secondary_dlc = {name(n) for block in requirement_blocks if block["category"] == "Downloadable Content"
                     for names in block["conditions"] for n in names.split(",")}
    require(dlc == secondary_dlc and len(dlc) == 18, "Original P5 DLC mismatch")
    require(unlocks.keys() <= first.keys(), "Unknown P5 unlock target")
    require(set(raw["rarePersonae"]) == set(raw["fusion-prereqs"]), "Unknown P5 treasure")
    groups = {r["result"]: len(r["ingredients"]) for r in specials}
    ref = raw["p5_reference"]
    require(set(ref["base"]) == first.keys() - dlc and ref["dlc_names"].keys() == dlc,
            "P5 Japanese label coverage mismatch")
    review = raw["p5_evidence"]
    original_group_ranks = raw["p5_rule_reference"]["strength_rank"]
    group_ranks = review["strength_rank"]
    require(group_ranks == dict(original_group_ranks, Lucifer=5) and
            group_ranks.keys() <= groups.keys(), "Unexpected P5 group rank target")
    require({n for n, count in groups.items() if count >= 3 and n not in group_ranks} ==
            set(review["unknown_group_ranks"]) | {"Satanael"},
            "Unexpected P5 unknown group rank target")
    skillmap = raw["skillMap"]
    known_skills = {s["a"][0] for s in raw["skill-data"].values()}
    result = []
    for n, p in first.items():
        q = second[n]
        treasure = n in raw["rarePersonae"]
        require((p["level"], arcana(p["arcana"])) == (q["lvl"], q["race"]),
                f"Core P5 level/arcana mismatch for {n}")
        require((treasure, n in dlc, n in groups) ==
                (p.get("rare", False), p.get("dlc", False), p.get("special", False)),
                f"P5 flag mismatch for {n}")
        if p.get("max"):
            require(unlocks.get(n) == q["race"] + " Rank 10", f"P5 rank mismatch for {n}")
        condition, condition_sources = [], []
        if n in unlocks:
            condition.append(unlocks[n])
            condition_sources.append("p5-unlocks")
        if treasure:
            condition.append(raw["fusion-prereqs"][n])
            condition_sources.append("p5-recruit")
        if n in group_ranks:
            condition.append(f"Strength Rank {group_ranks[n]}")
            condition_sources.append("p5-group")
            if n == "Lucifer":
                condition_sources.extend(review["lucifer_condition_source_ids"])
        elif n == "Satanael":
            condition.append("Strength Confidant enabled; Group Guillotine unlocked "
                             "(exact Booster rank not independently verified; max-Strength "
                             "abilities can carry over into New Game+)")
            condition_sources.extend(["p5-group", *review["satanael_condition_source_ids"]])
        elif groups.get(n, 0) >= 3:
            condition.append("Group Guillotine unlocked (exact Booster rank not independently verified)")
            condition_sources.append("p5-group")

        learned = {skill: int(level) for skill, level in q["skills"].items()}
        require(learned.keys() <= known_skills and len(learned) <= 8
                and all(v == 0 or q["lvl"] < v <= 99 for v in learned.values()),
                f"Invalid P5 skills for {n}")
        primary_learned = {skill_name(k): v for k, v in p["skills"].items()}
        require(primary_learned.keys() <= known_skills and all(k in skillmap for k in p["skills"]),
                f"Unknown primary P5 skill for {n}")
        inherit = INHERITS.get(q["inherits"], q["inherits"].title())
        elems = [AFFINITY[symbol] for symbol in q["resists"]]
        conflicts = []
        if p["stats"] != q["stats"]:
            conflicts.append(f"Stats chinhodado {p['stats']} vs aqiu {q['stats']}")
        if p["elems"] != elems:
            conflicts.append(f"Affinities chinhodado {p['elems']} vs aqiu {elems}")
        if p.get("inherits", "") != inherit:
            conflicts.append(f"Inheritance chinhodado {p.get('inherits', '')} vs aqiu {inherit}")
        for skill in sorted(primary_learned.keys() | learned.keys()):
            old, new = primary_learned.get(skill), learned.get(skill)
            if old != new:
                conflicts.append(f"{skill}: chinhodado level {old} vs aqiu level {new}")
        for skill, level in p["skills"].items():
            donor = skillmap[skill].get("personas", {}).get(n)
            if donor != level:
                conflicts.append(f"chinhodado internal donor mismatch {skill}: {level} vs {donor}")
        if n in ref["base"]:
            guide = ref["base"][n]
            require((guide["level"], guide["arcana"]) == (q["lvl"], q["race"]),
                    f"Independent P5 level/arcana mismatch for {n}")
            if guide["stats"] != q["stats"]:
                conflicts.append(f"Stats Omoteura {guide['stats']} vs aqiu {q['stats']}")
            if guide["elems"] != elems:
                conflicts.append(f"Affinities Omoteura {guide['elems']} vs aqiu {elems}")
            ja = guide["name_ja"]
            ja_source = "p5-ja"
        else:
            ja = ref["dlc_names"][n]
            ja_source = "p5-ja-dlc"
        sid = "p5-personae"
        support = persona_review(raw, n, q["stats"], elems, learned, inherit)
        require(not support or conflicts, f"Reviewed P5 discrepancy lost for {n}")
        if conflicts:
            sid = f"p5-persona-{n}"
            sources.append(source(sid, "aqiu/demon-data.json", "Conflicting",
                                  "Original P5 values retain aqiu; discrepancies with the other "
                                  "pinned source and original Japanese guide remain visible." + support,
                                  "; ".join(conflicts)))
        result.append({
            "name": n, "name_ja": ja, "name_ja_source_id": ja_source,
            "arcana": q["race"], "level": q["lvl"], "stats": q["stats"], "elems": elems,
            "skills": learned, "trait": "", "bonus_traits": [], "inherits": inherit,
            "area": p.get("area", ""), "floor": p.get("floor", ""),
            "dlc": n in dlc, "special": n in groups, "treasure": treasure,
            "condition": ". ".join(condition), "condition_source_ids": condition_sources,
            "source_id": sid,
        })
    return sorted(result, key=lambda e: (e["level"], e["name"]))


def skills(raw: dict, roster: list[dict], sources: list[dict]) -> list[dict]:
    secondary = {s["a"][0]: s for s in raw["skill-data"].values()}
    require(len(secondary) == len(raw["skill-data"]), "Duplicate P5 secondary skill name")
    donor_levels = {}
    for row in roster:
        for skill, level in row["skills"].items():
            donor_levels.setdefault(skill, {})[row["name"]] = level
    donors = set(donor_levels)
    # Alternate spellings must represent the very same original skill.
    for old, normalized in SKILL_ALIASES.items():
        require(raw["skillMap"][old]["personas"] == donor_levels.get(normalized, {}),
                f"Unmatched P5 skill alias {old}")
    # Only the source with textual descriptions is used for the published skill
    # list; secondary-only entries with no player persona donor stay in raw.
    primary = {skill_name(n): (n, v) for n, v in raw["skillMap"].items()}
    require(len(primary) == len(raw["skillMap"]) and primary.keys() <= secondary.keys()
            and donors <= primary.keys(), "P5 normalized skills mismatch")
    review = raw["p5_evidence"]
    cost_review = review["skill_costs"]
    result = []
    for n, (old, p) in primary.items():
        q = secondary[n]
        element = SKILL_TYPES[q["a"][1]]
        cost = cost_text(q["b"][1], from_aqiu=True)
        unique = name(p.get("unique", ""))
        old_cost = cost_text(p.get("cost", 0))
        sid = "p5-skills"
        support = ""
        if n in cost_review["values"]:
            require(cost == cost_review["values"][n] and old_cost != cost,
                    f"Independent P5 disputed cost review mismatch {n}")
            support = (" Original P5 attack skill table corroborates " + cost + ". " +
                       review_links(review, [cost_review["source_id"]]) + ".")
        if (p["element"], old_cost) != (element, cost):
            sid = f"p5-skill-{n}"
            sources.append(source(sid, "aqiu/skill-data.json", "Conflicting",
                                  "Uses original aqiu cost/category, chinhodado effect summary." + support,
                                  f"Chinhodado {p['element']} {old_cost or 'unspecified'} "
                                  f"vs aqiu {element} {cost or 'unspecified'}"))
        data = {"name": n, "element": element, "effect": p["effect"], "cost": cost,
                "unique": unique, "source_id": sid,
                "transferable": n in donors and not unique}
        transfer_review = review["skill_transfer"].get(n)
        if transfer_review:
            require(sid == "p5-skills" and donor_levels[n] == transfer_review["donors"] and
                    all(data[k] == v for k, v in transfer_review["original"].items()),
                    f"Changed original P5 disputed transfer data {n}")
            sid = f"p5-skill-{n}"
            sources.append(source(sid, "SkillData.js", "Conflicting",
                                  "Edition-specific normal fusion eligibility; own game hardware "
                                  "not tested. Original source evidence: " +
                                  review_links(review, transfer_review["source_ids"]) + ".",
                                  transfer_review["conflicts"]))
            data.update(transfer_review["selected"], source_id=sid)
        if old != n:
            data["aliases"] = [old]
        result.append(data)
    return sorted(result, key=lambda s: s["name"])


def build(raw: dict) -> dict:
    ref = raw["p5_reference"]
    review = raw["p5_evidence"]
    sources = [
        source("p5-personae", "aqiu/demon-data.json", "Partial",
               "Original P5 only, aqiu public domain; roster, levels, stats, skills and "
               "affinities compared with chinhodado and the Japanese original guide. "
               "Locations/floors from chinhodado are not independently reviewed."),
        source("p5-chin-personae", "PersonaData.js", "Partial",
               "Apache 2.0, Copyright 2013 Anthony Lieuallen; upstream explicitly "
               "credits aqiu, so agreement is not independent."),
        source("p5-ja", ref["guide_url"], "Verified",
               "192 original non-DLC Japanese names matched by base level and stats, "
               "Hua Po identified by name and arcana despite a documented Luck discrepancy."),
        source("p5-ja-dlc", ref["dlc_url"], "Verified",
               "18 names in nine official PS3/PS4 Persona DLC pairs; not verification of stats. " +
               review_links(review, ["p5-review-dlc-en", "p5-review-dlc-jp"]) + "."),
        source("p5-skills", "SkillData.js", "Partial",
               "Chinhodado Apache 2.0, credits aqiu. Effects and unique labels from chinhodado; "
               "costs/types and normalized spellings from the original aqiu table; player "
               "donors taken from the chosen original roster. Two edition-specific disputed "
               "transfer flags and one description are reviewed separately (Black Viper, "
               "Unshaken Will). No Royal traits."),
        source("p5-aqiu-skills", "aqiu/skill-data.json", "Partial",
               "Public-domain original skill table includes NPC/navigation entries. "
               "Only the 358 normalized skills with source descriptions were imported."),
        source("p5-skill-labels", SKILL_GUIDE, "Partial",
               "Original P5 skill spellings/effects compared for Climate Decorum, "
               "Evil Smile, Makajamaon and Cornered Fang; no full independent skill review."),
        source("p5-rules", "Data5.js", "Conflicting",
               "Original P5 arcana, treasure and inheritance tables checked against "
               "aqiu and original independent guides; Strength + Judgement corrected, "
               "Chariot + Judgement kept unavailable. High-threshold policy separately "
               "cross-checked in p5-overflow.", PAIR_CONFLICT),
        source("p5-aqiu-pairs", "aqiu/fusion-chart.json", "Conflicting",
               "Both pinned original charts match; independent guide has disputed pairs.",
               PAIR_CONFLICT),
        source("p5-guide-chart", CHART_GUIDE, "Conflicting",
               "Original P5 Japanese chart compared in full with both pinned charts.",
               PAIR_CONFLICT),
        source("p5-spwiki-chart", SPWIKI_CHART, "Partial",
               "Original P5 table and reverse Fortune list confirm Strength + Judgement; "
               "the guide explicitly reports Chariot + Judgement prohibited despite the "
               "official manual. No direct game test by Velvet Compendium."),
        source("p5-overflow", AQIU_ENGINE, "Conflicting",
               "Original P5 branch references the shared aqiu findBin algorithm. "
               "Pinned chinhodado counterpart: " + CHIN_ENGINE + ". "
               "Independent examples: " + SPWIKI_EXAMPLES + "; " +
               review_links(review, ["p5-review-overflow-ps4"]) + ".", OVERFLOW_CONFLICT),
        source("p5-overflow-examples", SPWIKI_EXAMPLES, "Verified",
               "Original acquisition table lists two concrete overflow recipes; "
               "supports high-rank saturation, not every boundary case."),
        source("p5-treasure-chart", "aqiu/element-chart.json", "Verified",
               "All 168 signed original shifts agree with chinhodado and original guide."),
        source("p5-inheritance", "aqiu/inheritance-types.json", "Partial",
               "Twelve shared original inheritance classes match the first table. "
               "Independent original table review: 192/192 non-DLC types, all 18 DLC Almighty, "
               "and all 12 restriction masks match; exact transfer slots/player state remain "
               "limitations. " + review_links(review, ["p5-review-inheritance"]) + "."),
        source("p5-special", "Data5.js", "Verified",
               "21 original fixed ingredient sets agree with aqiu and original Japanese guide; "
               "conditions checked separately. " +
               review_links(review, ["p5-review-group-spwiki", "p5-review-group-toragame"]) + "."),
        source("p5-aqiu-special", "aqiu/special-recipes.json", "Verified",
               "All 21 nonempty fixed ingredient sets matched the other two sources."),
        source("p5-unlocks", "aqiu/demon-unlocks.json", "Partial",
               "Original story, Confidant and DLC requirements, presuming all content unlocked "
               "and all eighteen original DLC personas installed. No individual DLC or save-state "
               "simulation. " + review_links(review, ["p5-review-dlc-en", "p5-review-dlc-jp",
                                                     "p5-review-dlc-effect"]) + "."),
        source("p5-recruit", "aqiu/fusion-prereqs.json", "Partial",
               "Original treasure recruitment locations; not independently exhaustive."),
        source("p5-group", GROUP_GUIDE, "Partial",
               "Ten source-supported Strength ranks, including Seth rank 1, Michael/Throne "
               "rank 5 and Lucifer rank 5 plus Star rank 10. Precise Booster rank remains unknown "
               "for Bugs, Black Frost, Ongyo-Ki, Asura-Ou, Kohryu, Chi You and Metatron. Satanael's "
               "current rank is ambiguous because max-Strength abilities can carry over in NG+. "
               "Do not infer prerequisites from ingredient count. " +
               review_links(review, ["p5-review-group-ranks", "p5-review-lucifer",
                                     "p5-review-ngplus-strength", "p5-review-ngplus-carryover"]) + "."),
        source("p5-mechanics-guide", RULE_GUIDE, "Partial",
               "Original 2016 guide formula and examples. No direct in-game test; "
               "high-threshold case adjudicated separately from the original spwiki examples."),
    ]
    sources.extend(source(sid, record["url"], record["status"], record["notes"])
                   for sid, record in review["sources"].items())
    rules, specials = fusion_data(raw)
    roster = entities(raw, specials, sources)
    skill_list = skills(raw, roster, sources)
    require(len({s["id"] for s in sources}) == len(sources), "Duplicate P5 source ID")
    return {"edition": EDITION, "entities": roster, "skills": skill_list, "sources": sources,
            "specials": specials, "rules": rules}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="compare without rewriting p5.json")
    args = parser.parse_args()
    snapshot = build(inputs())
    content = json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n"
    if args.check:
        require(TARGET.read_text(encoding="utf-8") == content, "Outdated p5.json")
    else:
        TARGET.write_text(content, encoding="utf-8", newline="\n")
    for section in ("entities", "skills", "specials", "sources"):
        print(f"{section}: {len(snapshot[section])}")
    print("Conflicting records:", sum(s["status"] == "Conflicting" for s in snapshot["sources"]))
