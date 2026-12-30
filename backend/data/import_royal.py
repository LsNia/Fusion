"""Build the versioned Royal snapshot without executing upstream code."""

import argparse
import ast
import hashlib
import json
import re
from pathlib import Path
from urllib.request import urlopen

DIR = Path(__file__).resolve().parent
RAW = DIR / "raw"
TARGET = DIR / "p5r.json"
IMPORTED = "2026-12-28"  # Import batch, not the date of the game release.
CHIN = "chinhodado/persona5_calculator/802422dad1f5b9eee441e594e738aceaeb9e5a85"
AQIU = "aqiu384/megaten-fusion-tool/3f1444fe8760c78ffe58a7c94e60a6a46bf5ef33"
GROUPS = "https://gamefaqs.gamespot.com/ps4/260936-persona-5-royal/faqs/78212/velvet-room"
JP_GUIDE = "https://omoteura.com/persona5/the-royal/persona-list-level.html"
JP_HERO = "https://p5r.jp/character/hero/"
JP_DLC = "https://p5r.jp/dlc/"
CATEGORIES = ("phys", "gun", "fire", "ice", "electric", "wind", "psy", "nuclear",
              "bless", "curse", "healing", "ailment")
INHERITS = {"nuke": "Nuclear", "elec": "Electric", "phys": "Physical"}
AFFINITY = {"-": "-", "s": "rs", "w": "wk", "n": "nu", "r": "rp", "d": "ab"}
SKILL_TYPES = {"tra": "trait", "pas": "passive", "sup": "support", "ail": "ailment",
               "phy": "phys", "alm": "almighty", "ble": "bless", "cur": "curse",
               "fir": "fire", "ice": "ice", "ele": "electric", "rec": "healing", "gun": "gun"}


def require(valid: bool, message: str) -> None:
    if not valid:
        raise ValueError(message)


def url(path: str) -> str:
    if path.startswith("aqiu/"):
        file = path.removeprefix("aqiu/")
        remote = AQIU + ("/" if file == "LICENSE.md" else "/src/app/p5/data/")
    else:
        file = path
        remote = CHIN + ("/" if file == "LICENSE" else "/data/")
    return "https://raw.githubusercontent.com/" + remote + file


def inputs(fetch: bool = False) -> dict:
    """Verify every file before parsing, including licenses. Fetch is opt-in."""
    hashes = json.loads((DIR / "checksums.json").read_text(encoding="utf-8"))
    data = {}
    for path, digest in hashes.items():
        local = RAW / path
        require(local.resolve().is_relative_to(RAW.resolve()), "Invalid input path")
        if fetch:
            with urlopen(url(path), timeout=30) as response:
                raw = response.read(2_000_000)
        else:
            raw = local.read_bytes()
        require(hashlib.sha256(raw).hexdigest() == digest, f"Unexpected bytes in {path}")
        if fetch and not local.exists():
            local.parent.mkdir(exist_ok=True, parents=True)
            local.write_bytes(raw)
        if path.endswith(".json"):
            data[local.stem] = json.loads(raw)
        elif path.endswith(".js"):
            # Each pinned file contains static declarations only. JSON for the
            # two large tables, literal lists/dicts for the small rule tables.
            for part in re.split(r"(?m)^var ", raw.decode("utf-8")):
                if not part.strip():
                    continue
                key, value = part.split(" = ", 1)
                require(key not in data and key.endswith("Royal"), f"Unexpected variable {key}")
                value = value.strip().removesuffix(";")
                if path == "Data5Royal.js":
                    value = re.sub(r"(?m)^\s*//.*$", "", value)
                    value = re.sub(r"([,{]\s*)(result|sources):", r"\1'\2':", value)
                    data[key] = ast.literal_eval(value)
                else:
                    data[key] = json.loads(value)
    return data


def source(key: str, file: str, status: str, notes: str, conflicts: str = "") -> dict:
    return {"id": key, "url": file if file.startswith("https://") else url(file), "imported": IMPORTED,
            "status": status, "notes": notes, "conflicts": conflicts}


def name(value: str) -> str:
    return "Arsène" if value == "Arsene" else value


def skill_name(value: str) -> str:
    return value.replace("Drain ", "Absorb ").replace("Gattling Blows", "Gatling Blows")


def fusion_data(raw: dict) -> tuple[dict, list[dict]]:
    # Check every unordered pair against a separate triangular chart. Diagonal
    # entries use the same-arcana formula instead of that chart's dash marker.
    chart = raw["roy-fusion-chart"]
    arcana = {race: {} for race in chart["races"]}
    for pair in raw["arcana2CombosRoyal"]:
        a, b = pair["source"]
        require(b not in arcana[a] and pair["result"] in arcana, f"Invalid pair {a}/{b}")
        arcana[a][b] = arcana[b][a] = pair["result"]
    for i, (a, row) in enumerate(zip(chart["races"], chart["table"], strict=True)):
        require(len(row) == i + 1, f"Bad row for {a}")
        for j, value in enumerate(row):
            b = chart["races"][j]
            require(arcana[a].get(b, "-") == (a if a == b else value), f"Pair conflict {a}/{b}")

    treasure = {a: dict(zip(raw["rarePersonaeRoyal"], values, strict=True))
                for a, values in raw["rareCombosRoyal"].items()}
    reference = raw["roy-element-chart"]
    require(treasure == {a: dict(zip(reference["elems"], values, strict=True))
                         for a, values in zip(reference["races"], reference["table"], strict=True)},
            "Treasure chart conflict")

    inheritance = {}
    for category, row in raw["inheritanceChartRoyal"].items():
        require(set(row) <= {"✓", "✘"}, f"Invalid inheritance mark for {category}")
        inheritance[category] = [element for element, flag in zip(CATEGORIES, row, strict=True)
                                 if flag == "✓"] + ["support", "passive", "almighty"]
    # aqiu places ailment before healing, unlike the first table.
    reference = raw["inheritance-types"]
    elements = [*CATEGORIES[:10], "ailment", "healing"]
    for key, row in zip(reference["inherits"], reference["ratios"], strict=True):
        if key in {"none", "support"}:
            continue
        category = INHERITS.get(key, key.title())
        allowed = {e for e, val in zip(elements, row, strict=True) if val == "o"}
        require(set(inheritance[category]) & set(elements) == allowed, f"Mismatch for {category}")

    specials = [{"result": r["result"], "ingredients": r["sources"], "source_id": "royal-special"}
                for r in raw["specialCombosRoyal"]]
    require({r["result"]: sorted(r["ingredients"]) for r in specials} ==
            {n: sorted(map(name, parts)) for n, parts in raw["roy-special-recipes"].items() if parts},
            "Special recipe mismatch")
    return {"source_id": "royal-rules", "arcana": arcana, "treasure": treasure,
            "inheritance": inheritance}, specials


def cost_text(cost: int) -> str:
    if cost == 0:
        return ""
    if cost < 100:
        return f"{cost}% HP"
    require(cost % 100 == 0, "Invalid cost")
    return f"{cost // 100} SP"


def skills(raw: dict, sources: list[dict]) -> list[dict]:
    comparison = {skill_name(s["a"][0]): s for s in raw["roy-skill-data"].values()}
    result = []
    for n, info in raw["skillMapRoyal"].items():
        element = info["element"]
        unique = info.get("unique", "").replace("Satanel", "Satanael")
        cost = cost_text(info.get("cost", 0))
        sid = "royal-skills"
        if n in comparison:
            secondary = comparison[n]
            coded = secondary["b"][1]
            other_cost = cost_text((coded - 1000) * 100 if coded >= 1000 else coded)
            other_type = SKILL_TYPES[secondary["a"][1]]
            if (cost, element) != (other_cost, other_type):
                sid = f"skill-{n}"
                sources.append(source(sid, "SkillDataRoyal.js", "Conflicting",
                                      "Royal skill reference retains chinhodado's cost and category.",
                                      f"{n}: {cost or 'unspecified'} {element} vs "
                                      f"{other_cost} {other_type} in aqiu-skills."))
        result.append({"name": n, "element": element, "effect": info["effect"], "cost": cost,
                       "unique": unique, "source_id": sid,
                       "transferable": bool(info.get("personas")) and not unique and element != "trait"})
    return result


def entities(raw: dict, specials: list[dict], sources: list[dict]) -> list[dict]:
    first = raw["personaMapRoyal"]
    second = {name(n): data for n, data in raw["roy-demon-data"].items()}
    require(first.keys() == second.keys(), "Roster mismatch")
    japanese = json.loads((DIR / "names_ja.json").read_text(encoding="utf-8"))
    require(japanese.keys() == first.keys() and len(set(japanese.values())) == len(first),
            "Missing or duplicate Japanese label")
    dlc = {n for group in raw["dlcPersonaRoyal"] for n in group}
    groups = {r["result"]: len(r["ingredients"]) for r in specials}
    unlocks = {n: text for block in raw["roy-demon-unlocks"]
               for names, text in block["conditions"].items() for n in names.split(",")}
    require(unlocks.keys() <= first.keys(), "Unknown unlock target")
    require(set(raw["rarePersonaeRoyal"]) == set(raw["roy-fusion-prereqs"]), "Unknown treasure")
    result = []
    for n, p in first.items():
        q = second[n]
        treasure = n in raw["rarePersonaeRoyal"]
        require((p["level"], p["arcana"], p["stats"], p["trait"]) ==
                (q["lvl"], q["race"], q["stats"], q["trait"]), f"Core data mismatch for {n}")
        require((treasure, n in dlc, n in groups) ==
                (p.get("rare", False), p.get("dlc", False), p.get("special", False)),
                f"Flag mismatch for {n}")
        if p.get("max"):
            require(unlocks[n] == p["arcana"] + " Rank 10", f"Rank mismatch for {n}")
        require(p["trait"] in raw["skillMapRoyal"], f"Missing trait for {n}")

        condition = []
        conditions_from = []
        if n in unlocks:
            condition.append(unlocks[n])
            conditions_from.append("royal-unlocks")
        if n in raw["roy-fusion-prereqs"]:
            condition.append(raw["roy-fusion-prereqs"][n])
            conditions_from.append("royal-recruit")
        if groups.get(n, 0) >= 3:
            condition.append("Strength Rank 8" if groups[n] > 3 else "Strength Rank 1")
            conditions_from.append("royal-group")
        if p.get("note") and n != "Satanael":
            condition.append(p["note"].replace("1/12", "January 12"))
            conditions_from.append("royal-personae")

        # Treasure demons contribute 3 trait options outside the 8 skill slots.
        extras = [s for s in p["skills"] if raw["skillMapRoyal"][s]["element"] == "trait"]
        require(len(extras) == (3 if treasure else 0), f"Wrong trait count for {n}")
        learned = {skill_name(k): int(lvl) for k, lvl in q["skills"].items()
                   if skill_name(k) not in extras}
        require(learned.keys() | set(extras) == p["skills"].keys(), f"Skill list mismatch for {n}")
        require(len(learned) <= 8 and all(v == 0 or p["level"] < v <= 99 for v in learned.values()),
                f"Invalid skill levels for {n}")
        for skill, level in p["skills"].items():
            require(raw["skillMapRoyal"][skill]["personas"][n] == level,
                    f"Broken skill reference {n}/{skill}")

        inherit = "" if treasure else INHERITS.get(q["inherits"], q["inherits"].title())
        elems = [AFFINITY[symbol] for symbol in q["resists"]]
        conflicts = [f"{s} Lv {p['skills'][s]} vs {v}" for s, v in learned.items() if p["skills"][s] != v]
        conflicts += [f"{e}: {a} vs {b}" for e, a, b in zip(CATEGORIES[:10], p["elems"], elems,
                                                            strict=True) if a != b]
        if inherit != p.get("inherits", ""):
            conflicts.append(f"Inheritance {p['inherits']} vs {inherit}")
        sid = "royal-personae"
        if conflicts:
            sid = f"persona-{n}"
            sources.append(source(sid, "aqiu/roy-demon-data.json", "Conflicting",
                                  "chinhodado vs aqiu384. Uses the latter's Royal table.",
                                  n + ": " + ", ".join(conflicts)))
        label_source = "royal-ja"
        if n == "Arsène":
            label_source = "royal-ja-hero"
        elif n in {"Orpheus F Picaro", "Izanagi-no-Okami", "Izanagi-no-Okami Picaro"}:
            label_source = "royal-ja-dlc"
        result.append({
            "name": n, "arcana": p["arcana"], "level": p["level"], "stats": p["stats"],
            "name_ja": japanese[n], "name_ja_source_id": label_source,
            "elems": elems, "skills": learned, "trait": p["trait"], "bonus_traits": extras,
            "inherits": inherit, "area": p.get("area", ""), "floor": p.get("floor", ""),
            "dlc": n in dlc, "special": n in groups, "treasure": treasure,
            "condition": ". ".join(condition), "condition_source_ids": conditions_from, "source_id": sid,
        })
    return sorted(result, key=lambda e: (e["level"], e["name"]))


def build(raw: dict) -> dict:
    sources = [
        source("royal-personae", "PersonaDataRoyal.js", "Partial",
               "Modified for Velvet Compendium from chinhodado, Apache 2.0, Copyright 2013, "
               "Anthony Lieuallen. Royal roster cross-checked against aqiu-personae. "
               "Areas and floors have not been independently checked."),
        source("royal-ja", JP_GUIDE, "Partial",
               "Japanese names checked by base level and all five stats against the Royal guide."),
        source("royal-ja-hero", JP_HERO, "Verified",
               "Japanese name confirmed on the official Royal protagonist page and in the guide."),
        source("royal-ja-dlc", JP_DLC, "Verified",
               "Japanese name confirmed on the official Royal DLC page and in the guide."),
        source("aqiu-personae", "aqiu/roy-demon-data.json", "Partial",
               "aqiu384, public domain. Royal affinities, skill levels and inheritance classes."),
        source("royal-skills", "SkillDataRoyal.js", "Partial",
               "chinhodado, Apache 2.0. Includes traits and non-player skills. Costs normalized."),
        source("aqiu-skills", "aqiu/roy-skill-data.json", "Partial",
               "aqiu384, public domain. Royal changes only. Used for cost comparison."),
        source("royal-rules", "Data5Royal.js", "Partial",
               "chinhodado, Apache 2.0. Royal arcana, treasure and inheritance tables checked "
               "against aqiu charts. Boundary behavior checked separately."),
        source("royal-special", "Data5Royal.js", "Verified",
               "24 Royal ingredient sets agree with aqiu-special. Conditions listed separately."),
        source("aqiu-special", "aqiu/roy-special-recipes.json", "Verified",
               "aqiu384. All nonempty ingredient sets compared against royal-special."),
        source("royal-unlocks", "aqiu/roy-demon-unlocks.json", "Partial",
               "Story, Confidant and DLC requirements. Assumes all content is unlocked."),
        source("royal-recruit", "aqiu/roy-fusion-prereqs.json", "Partial",
               "Treasure recruitment. Listed locations are not exhaustive."),
        source("royal-group", GROUPS, "Partial",
               "Group Guillotine requires Strength Rank 1. Four or more require Rank 8."),
        source("aqiu-pairs", "aqiu/roy-fusion-chart.json", "Verified",
               "Off-diagonal Royal arcana pairs checked against royal-rules."),
        source("aqiu-ranks", "aqiu/roy-element-chart.json", "Verified",
               "216 signed shifts checked against royal-rules."),
        source("aqiu-inheritance", "aqiu/inheritance-types.json", "Verified",
               "12 shared categories compared after normalizing column order."),
    ]
    rules, specials = fusion_data(raw)
    roster = entities(raw, specials, sources)
    skill_list = skills(raw, sources)
    return {"edition": "p5r", "entities": roster, "skills": skill_list, "sources": sources,
            "specials": specials, "rules": rules}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="compare without rewriting p5r.json")
    parser.add_argument("--fetch", action="store_true", help="check remote inputs and fill missing files")
    args = parser.parse_args()
    snapshot = build(inputs(args.fetch))
    content = json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n"
    if args.check:
        require(TARGET.read_text(encoding="utf-8") == content, "Outdated p5r.json")
    else:
        TARGET.write_text(content, encoding="utf-8", newline="\n")
    for section in ("entities", "skills", "specials"):
        print(f"{section}: {len(snapshot[section])}")
    print("Conflicting records:", sum(s["status"] == "Conflicting" for s in snapshot["sources"]))
