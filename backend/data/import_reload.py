"""Offline Persona 3 Reload (main story 2024) candidate; no Episode Aigis."""
import argparse
import hashlib
import json
from collections import defaultdict
from pathlib import Path

DIR = Path(__file__).resolve().parent
RAW = DIR / "raw_p3r"
TARGET = DIR / "p3r.json"
EDITION = "p3r"
IMPORTED = "2026-12-29"
REV = "3f1444fe8760c78ffe58a7c94e60a6a46bf5ef33"
REPO = "https://raw.githubusercontent.com/aqiu384/megaten-fusion-tool/" + REV + "/"
GUIDE = "https://w.atwiki.jp/wiki10_persona3/pages/427.html"
CHART = "https://w.atwiki.jp/wiki10_persona3/pages/424.html"
INHERIT_GUIDE = "https://w.atwiki.jp/wiki10_persona3/pages/450.html"
SKILL_GUIDE = "https://w.atwiki.jp/wiki10_persona3/pages/461.html"
GAME_GUIDE = "https://www.gameludens.com/p3re/4171/"
STEAM_GUIDE = "https://steamcommunity.com/sharedfiles/filedetails/?id=3210082034"
RECIPE_GUIDE = "https://www.powerpyx.com/persona-3-reload-full-persona-compendium-guide/"
AEGIS = "https://p3re.jp/en/expansion/"
REQUIRED = {"comp-config.json", "demon-data.json", "skill-data.json", "fusion-chart.json",
            "special-recipes.json", "demon-unlocks.json", "skill-effects.json", "LICENSE.md"}
REFERENCES = {
    "p3r_reference.json": "78d86353abebebfa8499d7dea50d8b1ff86bc11ecc4455dea9165eddafeaae6b",
    "p3r_reference_recipes.json": "7add2691f4beabb82b5e6eb88e1a08f659acb45461d4dd613ce2687105e54d70",
}
AFFINITIES = ("slash", "strike", "pierce", "fire", "ice", "electric", "wind", "light", "dark", "almighty")
SCHOOLS = (*AFFINITIES, "ailment", "healing", "support", "passive")
ELEMENTS = dict(zip(("sla", "str", "pie", "fir", "ice", "ele", "win", "lig", "dar", "alm", "ail", "rec", "sup", "pas"), SCHOOLS, strict=True))
AFFINITY = {"-": "-", "w": "wk", "s": "rs", "n": "nu", "r": "rp", "d": "ab"}
AFFINITY_CODES = {"-": "neutral", "wk": "weak", "rs": "resist", "nu": "null", "rp": "repel", "ab": "drain"}
INHERIT_MASKS = {"ailment", "almighty", "darkA", "elecA", "elecB", "elecD", "elecL", "fireA", "fireB", "fireD", "fireL", "iceA", "iceB", "iceD", "iceL", "lidarkA", "lightA", "lightB", "pierceA", "pierceB", "recovery", "slashA", "slashB", "strikeA", "strikeB", "windA", "windB", "windD", "windL"}
ARCANA = ("Fool", "Magician", "Priestess", "Empress", "Emperor", "Hierophant", "Lovers", "Chariot", "Justice", "Hermit", "Fortune", "Strength", "Hanged", "Death", "Temperance", "Devil", "Tower", "Star", "Moon", "Sun", "Judgement", "Aeon")
THEURGY = {
    "Armageddon": {"Helel", "Satan"}, "Best Friends": {"Decarabia", "Forneus"},
    "Cadenza": {"Apsaras", "Orpheus"}, "Jack Brothers": {"Jack Frost", "Jack-o'-Lantern"},
    "King and I": {"Black Frost", "King Frost"}, "Scarlet Havoc": {"Mithras", "Siegfried"},
    "Trickster": {"Loki", "Susano-o"},
}
NON_NATIVE = {"Almighty Amp", "Magic Mastery", "Weakness Amp", "Weakness Boost"}
DLC_PACK_IDS = {"Persona 5 Set 1": "p3r-dlc-p5-1", "Persona 5 Set 2": "p3r-dlc-p5-2", "Persona 4 Set": "p3r-dlc-p4"}
DLC_PACK_LABELS = {"Persona 5 Set 1": "Persona 5 Royal Persona Set 1", "Persona 5 Set 2": "Persona 5 Royal Persona Set 2", "Persona 4 Set": "Persona 4 Golden Persona Set"}
STAT_SUPPORT = {
    "Anat": "https://gameludens.com/tool/p3r/en/personas/Anat/",
    "Incubus": "https://gameludens.com/tool/p3r/en/personas/Incubus/",
    "Titania": "https://gameludens.com/tool/p3r/en/personas/Titania/",
    "Kurama Tengu": "https://samurai-gamers.com/persona-3-reload/p3re-hermit-arcana-compendium/",
    "Leanan Sidhe": "https://samurai-gamers.com/persona-3-reload/p3re-empress-arcana-compendium/",
    "Orthrus": "https://samurai-gamers.com/persona-3-reload/p3re-hanged-man-arcana-compendium/",
    "Siegfried": "https://samurai-gamers.com/persona-3-reload/p3re-strength-arcana-compendium/",
    "Metatron": "https://samurai-gamers.com/persona-3-reload/p3re-aeon-arcana-compendium/",
}
AFFINITY_SUPPORT = {
    "Black Frost", "Hua Po", "Kikuri-Hime", "Kurama Tengu", "Lamia", "Lucifer", "Odin",
    "Rakshasa", "Sandalphon", "Take-Minakata", "Yamata-no-Orochi",
}
AFFINITY_SUPPORT_URL = "https://kamigame.jp/p3r/page/298472929165860746.html"
LEARNED_SUPPORT = {
    "Black Frost": ("Agidyne 38", "https://www.gameludens.com/p3re/1842/"),
    "Ganesha": ("learned levels 52, 54, 55, 57", "https://kamigame.jp/p3r/page/299232401018621991.html"),
    "Kikuri-Hime": ("Mediarahan 67", "https://kamigame.jp/p3r/page/299232399642891714.html"),
    "Lakshmi": ("Soul Link 74", "https://kamigame.jp/p3r/page/299232397780603901.html"),
    "Mara": ("learned levels 76, 78, 80, 82", "https://kamigame.jp/p3r/page/299232399592560066.html"),
    "Milady": ("Tentarafoo 38", "https://www.gameludens.com/p3re/3792/"),
    "Mokoi": ("Evil Smile 23", "https://kamigame.jp/p3r/page/299232399340884989.html"),
    "Orpheus": ("Tarunda 5", "https://kamigame.jp/p3r/page/299232391019385375.html"),
}
MECHANICS_CONFLICT = (
    "Original Gameludens guide speculates about averaging ordinal ranks in same-arcana fusion. "
    "Pinned aqiu and original-player guide instead use base levels. PowerPyx original example "
    "Garuda (64) + Helel (88) = Saturnus (76), and Gameludens' own Nekomata (3) + "
    "Futsunushi (74) = Orobas (39), support the latter. Different-arcana high-threshold "
    "saturation is corroborated by Saturnus (76) + Odin (74) = Daisoujou (59), "
    "Metatron (87) + Asura (85) = Alilat (84), and Mara (75) + Futsunushi (74) = Thor (64). "
    "This is original Reload source evidence, not an execution on game hardware."
)


def require(valid: bool, message: str) -> None:
    if not valid:
        raise ValueError(message)


def source_url(path: str) -> str:
    return REPO + ("" if path == "LICENSE.md" else "src/app/compendium/data/" if path == "skill-effects.json" else "src/app/p3r/data/") + path


def source(key: str, file: str, status: str, notes: str, conflicts: str = "") -> dict:
    require((status == "Conflicting") == bool(conflicts), f"Invalid conflict status for {key}")
    return {"id": key, "url": file if file.startswith("https://") else source_url(file),
            "imported": IMPORTED, "status": status, "notes": notes, "conflicts": conflicts}


def inputs() -> dict:
    hashes = json.loads((DIR / "checksums_p3r.json").read_text(encoding="utf-8"))
    require(hashes.keys() == REQUIRED, "Unexpected P3R input manifest")
    raw = {}
    for path, digest in hashes.items():
        file = RAW / path
        require(file.resolve().is_relative_to(RAW.resolve()), "Invalid P3R input path")
        b = file.read_bytes()
        require(hashlib.sha256(b).hexdigest() == digest, f"Unexpected bytes in {path}")
        if path.endswith(".json"):
            raw[file.stem] = json.loads(b)
        else:
            require(b"public domain" in b, "Unexpected P3R source license")
    for path, digest in REFERENCES.items():
        b = (DIR / path).read_bytes()
        require(hashlib.sha256(b).hexdigest() == digest, f"Unexpected reference bytes in {path}")
        ref = json.loads(b)
        require(ref["edition"] == EDITION, f"Foreign reference {path}")
        raw[Path(path).stem] = ref
    return raw


def ordinary_learned(row: dict) -> dict:
    learned = {}
    for n, value in row["skills"].items():
        if value == 5217:  # Reload protagonist Theurgy pair unlock, not a learned skill.
            continue
        if value in (0.1, 0.2, 0.3, 0.4):
            learned[n] = 0
        else:
            require(type(value) is int and row["lvl"] < value <= 99,
                    f"Invalid P3R ordinary learned level {n}: {value}")
            learned[n] = value
    require(1 <= len(learned) <= 8, "Invalid P3R ordinary learned skill count")
    return learned


def fusion_data(raw: dict) -> tuple[dict, list[dict]]:
    chart = raw["fusion-chart"]
    require(tuple(chart["races"]) == ARCANA and len(chart["table"]) == 22, "Unexpected P3R arcana set")
    arc = {a: {a: a} for a in ARCANA}
    for i, a in enumerate(ARCANA):
        row = chart["table"][i]
        require(len(row) == i + 1 and row[-1] == "-", f"Invalid P3R chart row {a}")
        for j, b in enumerate(ARCANA[:i]):
            result = row[j]
            if result == "-":
                require({a, b} == {"Death", "Aeon"}, f"Unexpected prohibited P3R pair {a}/{b}")
                continue
            require(result in arc, f"Invalid P3R result arcana {result}")
            arc[a][b] = arc[b][a] = result
    require(arc == raw["p3r_reference"]["arcana"] and sum(map(len, arc.values())) == 482,
            "P3R independent chart mismatch")
    config = raw["comp-config"]
    require(tuple(ELEMENTS[x] for x in config["resistElems"]) == AFFINITIES and
            config["inheritElems"] == ["sla", "str", "pie", "fir", "ice", "ele", "win", "lig", "dar", "ail", "rec", "sup"],
            "P3R school order mismatch")
    require(config["skillElems"] == ["ail", "rec", "sup", "spe", "pas"], "Unexpected P3R skill categories")
    used = {row["inherits"] for row in raw["demon-data"].values()}
    require(used == INHERIT_MASKS and set(config["inheritTypes"]) == used | {"none", "darkB", "lidarkB"},
            "P3R inheritance type mismatch")
    inheritance = {}
    for kind, mask in config["inheritTypes"].items():
        require(len(mask) == 12 and set(mask) <= {"0", "1"}, f"Invalid P3R mask {kind}")
        if kind in used:
            allowed = {ELEMENTS[e] for e, v in zip(config["inheritElems"], mask, strict=True) if v == "1"}
            inheritance[kind] = [e for e in SCHOOLS if e in allowed | {"passive", "almighty"}]
    specials = []
    seen = set()
    roster = raw["demon-data"]
    require(len(raw["special-recipes"]) == 22, "Unexpected P3R fixed recipe count")
    for n, ingredients in raw["special-recipes"].items():
        key = frozenset(ingredients)
        require(n in roster and n not in key and key <= roster.keys() and
                len(key) == len(ingredients) and 2 <= len(key) <= 6 and key not in seen,
                f"Invalid P3R fixed recipe {n}")
        seen.add(key)
        sid = {"Arsene": "p3r-special-arsene", "Satanael": "p3r-special-satanael"}.get(n, "p3r-special")
        specials.append(dict(result=n, ingredients=ingredients, source_id=sid))
    metadata = {
        "default_persona": "Orpheus", "affinity_elements": list(AFFINITIES),
        "affinity_codes": AFFINITY_CODES, "skill_elements": list(SCHOOLS),
        "features": {"traits": False, "treasures": False, "skill_cards": False, "heart_items": False, "theurgy": False},
        "inheritance_scope": "ordinary_native_donor",
        "source_only": ["heart_items", "skill_cards", "theurgy"], "source_id": "p3r-metadata",
    }
    return {"source_id": "p3r-rules", "arcana": arc, "treasure": {}, "inheritance": inheritance, "metadata": metadata}, specials


def validate_example_recipes(raw: dict, rules: dict, specials: list[dict], dlc: set[str]) -> None:
    """Independent factual comparison, not a second API engine or player-state simulation."""
    ref = raw["p3r_reference_recipes"]
    roster = raw["demon-data"]
    fixed = {frozenset(s["ingredients"]): s["result"] for s in specials}
    fixed_results = set(fixed.values())
    require(set(ref["recipes"]) == roster.keys() - dlc and len(ref["recipes"]) == 173, "P3R independent recipe coverage mismatch")
    for n, row in ref["dlc_special_references"].items():
        require(fixed.get(frozenset(row["ingredients"])) == n, f"P3R DLC fixed recipe mismatch {n}")
    require(sum(n in fixed_results for n in ref["recipes"]) == 20, "P3R base fixed recipe reference mismatch")

    def evaluate(parts: list[str], enabled: set[str]) -> str | None:
        key = frozenset(parts)
        require(len(key) == len(parts) and key <= enabled, "Invalid reference P3R ingredient set")
        if key in fixed and fixed[key] in enabled:
            return fixed[key]
        if len(parts) != 2:
            return None
        a, b = (roster[n] for n in parts)
        race = rules["arcana"][a["race"]].get(b["race"])
        candidates = sorted((row["lvl"], n) for n, row in roster.items()
                            if n in enabled and n not in key and n not in fixed_results and row["race"] == race)
        if not candidates:
            return None
        threshold = (a["lvl"] + b["lvl"]) // 2 + 1
        if a["race"] == b["race"]:
            return next((n for lv, n in reversed(candidates) if lv <= threshold), None)
        return next((n for lv, n in candidates if lv >= threshold), candidates[-1][1])

    base = set(roster) - dlc
    all_enabled = set(roster)
    observed = {}
    for n, parts in ref["recipes"].items():
        require(evaluate(parts, base) == n, f"Independent P3R base recipe mismatch {n}")
        actual = evaluate(parts, all_enabled)
        if actual != n:
            observed[n] = actual
    require(observed == ref["computed_all_dlc_differences"] and len(observed) == 10,
            "P3R all-DLC reference difference changed")


def entities(raw: dict, specials: list[dict], sources: list[dict]) -> tuple[list[dict], set[str]]:
    roster = raw["demon-data"]
    ref = raw["p3r_reference"]
    require(roster.keys() == ref["roster"].keys() and len(roster) == 194 and
            len({(p["race"], p["lvl"]) for p in roster.values()}) == 194, "P3R roster identity mismatch")
    blocks = {b["category"]: b for b in raw["demon-unlocks"]}
    require({k: len(v["conditions"]) for k, v in blocks.items()} ==
            {"Story Progression": 10, "Maxed Social Link": 23, "Maxed Teammate Link": 6, "Downloadable Content": 21},
            "P3R unlock block mismatch")
    require(all(b["unlocked"] == (k != "Downloadable Content") for k, b in blocks.items()), "P3R source unlock labels changed")
    unlocks = {n: condition for b in blocks.values() for n, condition in b["conditions"].items()}
    require(len(unlocks) == 60 and unlocks.keys() <= roster.keys(), "P3R unlock source mismatch")
    dlc = set(blocks["Downloadable Content"]["conditions"])
    pack = {n: label for label, row in ref["official_dlc"].items() for n in row["members"]}
    require(dlc == pack.keys() == {n for n, p in ref["roster"].items() if p["dlc"]} and len(dlc) == 21,
            "P3R official DLC membership mismatch")
    special_names = {s["result"] for s in specials}
    theurgy = defaultdict(set)
    skill_names = {s["a"][0] for s in raw["skill-data"].values()}
    rows = []
    for n, p in roster.items():
        guide = ref["roster"][n]
        require(p["race"] == guide["arcana"] and p["race"] in ARCANA and
                type(p["lvl"]) is int and 1 <= p["lvl"] <= 91 and guide["name_ja"], f"P3R identity mismatch {n}")
        require(len(p["stats"]) == 5 and all(type(v) is int and 1 <= v <= 99 for v in p["stats"]) and
                len(p["resists"]) == len(AFFINITIES) and set(p["resists"]) <= AFFINITY.keys() and
                p["resists"][-1] == "-" and p["inherits"] in INHERIT_MASKS, f"Invalid P3R base fields {n}")
        require(p["skills"].keys() <= skill_names, f"Missing P3R skill row {n}")
        for k, lv in p["skills"].items():
            if lv == 5217:
                theurgy[k].add(n)
        if "heart" in p or "heartlvl" in p:
            require(isinstance(p.get("heart"), str) and p["heart"] and type(p.get("heartlvl")) is int and
                    p["lvl"] < p["heartlvl"] <= 99, f"Invalid P3R source-only Heart metadata {n}")
        learned = ordinary_learned(p)
        elems = [AFFINITY[v] for v in p["resists"]]
        conflicts = []
        if p["lvl"] != guide["level"]:
            require(n == "Thanatos" and (p["lvl"], guide["level"]) == (78, 79), f"Unexpected independent P3R base level discrepancy {n}")
            conflicts.append(f"Base level atwiki {guide['level']} vs pinned aqiu {p['lvl']}; original Gameludens and Kamigame support 78")
        if p["stats"] != guide["stats"]:
            conflicts.append(f"Base stats atwiki {guide['stats']} vs pinned aqiu {p['stats']}")
        if elems[:9] != guide["elems"]:
            conflicts.append(f"Nine non-Almighty affinities atwiki {guide['elems']} vs pinned aqiu {elems[:9]}")
        if sorted(learned.values()) != sorted(guide["learned_ja"].values()):
            conflicts.append(f"Learned level multiset atwiki {sorted(guide['learned_ja'].values())} vs pinned aqiu {sorted(learned.values())}; selected EN skills {learned}; atwiki JA skill labels {guide['learned_ja']}")
        cond_sources = ["p3r-unlocks"] if n in unlocks else []
        condition = unlocks.get(n, "")
        if n in dlc:
            condition = "DLC: " + DLC_PACK_LABELS[pack[n]]
            cond_sources.append(DLC_PACK_IDS[pack[n]])
        sid = "p3r-personae"
        if conflicts:
            sid = "p3r-persona-" + n
            detail = "Pinned main story values retained; independent Japanese table discrepancy remains visible. " + GUIDE
            if n in STAT_SUPPORT:
                detail += "; the selected five base stats are independently corroborated by the main-story Reload table " + STAT_SUPPORT[n]
            if n in AFFINITY_SUPPORT:
                detail += "; the disputed selected affinity values match the independent main-story Reload roster " + AFFINITY_SUPPORT_URL
            if n in LEARNED_SUPPORT:
                value, url = LEARNED_SUPPORT[n]
                detail += "; selected disputed learned data " + value + " independently supported by " + url
            if n == "Thanatos":
                detail += "; level 78 confirmed also by https://www.gameludens.com/p3re/3058/ and https://kamigame.jp/p3r/page/299232403031872031.html"
            if n == "Orpheus":
                detail += "; Tarunda 5 also supported by https://www.escapistmagazine.com/best-early-game-personas-in-persona-3-reload/ and https://gameludens.com/tool/p3r/en/personas/Orpheus/"
            if n == "Milady":
                detail += "; additional original main-story reference https://gamefaqs.gamespot.com/ps5/410283-persona-3-reload/faqs/81117/persona-compendium"
            sources.append(source(sid, "demon-data.json", "Conflicting", detail, "; ".join(conflicts)))
        rows.append(dict(name=n, name_ja=guide["name_ja"], name_ja_source_id="p3r-ja", arcana=p["race"],
                         level=p["lvl"], stats=p["stats"], elems=elems, skills=learned,
                         trait="", bonus_traits=[], inherits=p["inherits"], area="", floor="", dlc=n in dlc,
                         special=n in special_names, treasure=False, condition=condition,
                         condition_source_ids=cond_sources, source_id=sid))
    require(theurgy == THEURGY and sum(len(r["skills"]) for r in rows) == 1302, "P3R ordinary skills/Theurgy boundary mismatch")
    require(sum("heart" in p for p in roster.values()) == 75, "P3R source-only Heart coverage changed")
    return sorted(rows, key=lambda e: (e["level"], e["name"])), dlc


def number_text(value: int | float) -> str:
    return format(value, "g") if isinstance(value, float) else str(value)


def effect_text(row: dict, templates: dict) -> str:
    # Licensed aqiu pq2/models/skill-importer.ts, skillRowToEffect.
    # Numeric shorthand and source templates, not invented game descriptions.
    rank, cost, power, min_hits, max_hits, acc, crit, mod = row["b"]
    effect, cond, card = row["c"]
    cond_str = templates[cond[3:]] if cond.startswith("FMT") else cond
    mod_str = number_text(mod if mod < 1000 else (mod - 1000) / 100)
    pieces = [f"\u221a{power} pwr" if power else "",
              f"{min_hits}-{max_hits} hits" if min_hits != max_hits else f"{max_hits} hits" if max_hits >= 2 else "",
              f"{acc}% acc" if acc and not 90 <= acc <= 110 else "",
              f"{crit}% crit" if crit > 5 else "",
              "" if cond == "-" else cond_str.replace("$1", mod_str).replace("$2", effect)]
    description = ", ".join(x for x in pieces if x)
    require("$1" not in description and "$2" not in description and "FMT" not in description, f"P3R effect unresolved {row['a'][0]}")
    description = description[:1].upper() + description[1:] if not description.startswith("x") else description
    target = row["a"][2]
    return (target + ": " + description) if target != "-" and description else description or (target if target != "-" else "")


def skill_rows(raw: dict, roster: list[dict], sources: list[dict]) -> list[dict]:
    catalog = {s["a"][0]: s for s in raw["skill-data"].values()}
    require(len(catalog) == len(raw["skill-data"]) == 602, "P3R raw skill identity mismatch")
    donors = defaultdict(set)
    for p in roster:
        for n in p["skills"]:
            donors[n].add(p["name"])
    require(len(donors) == 333 and donors.keys() <= catalog.keys(), "P3R ordinary natural-donor skill coverage mismatch")
    nonnative = {n for n, s in catalog.items() if s["c"][2] != "-" and n not in donors and s["b"][1] != 2001}
    require(nonnative == NON_NATIVE, "P3R source-only nonnative acquisition list changed")
    require(sum(catalog[n]["c"][2].startswith("Sword ") for n in donors) == 229, "P3R source-only native skill-card coverage changed")
    result = []
    for n, natural in sorted(donors.items()):
        row = catalog[n]
        require(len(row["a"]) == 3 and len(row["b"]) == 8 and len(row["c"]) == 3 and row["a"][1] in ELEMENTS and
                type(row["b"][0]) is int and 0 <= row["b"][0] <= 9 and
                type(row["b"][1]) is int and 0 <= row["b"][1] < 2000, f"Invalid P3R ordinary skill {n}")
        rank, cost = row["b"][:2]
        # Pinned Reload compendium.module maps rank 0 to 99; skill-importer marks >89 unique.
        # Assert individual owner only when rank0 has a sole natural donor and no other acquisition.
        transferable = rank != 0
        unique = next(iter(natural)) if not transferable and len(natural) == 1 and row["c"][2] == "-" else ""
        cost_text = f"{cost - 1000} SP" if cost >= 1000 else f"{cost}% HP" if cost else ""
        sid = "p3r-skills"
        if n == "Power Slash":
            require(cost_text == "7% HP", "P3R Power Slash source cost changed")
            sid = "p3r-skill-Power Slash"
            sources.append(source(sid, "skill-data.json", "Conflicting",
                                  "Selected original Reload cost corroborated by https://www.gameludens.com/p3re/3267/ and https://kamigame.jp/p3r/page/303547714027659746.html. Other skill costs not fully independently reviewed.",
                                  "Power Slash cost atwiki 8% HP vs pinned aqiu 7% HP; selected 7% supported by independent original guides. " + SKILL_GUIDE))
        result.append(dict(name=n, element=ELEMENTS[row["a"][1]], effect=effect_text(row, raw["skill-effects"]),
                           cost=cost_text, unique=unique, transferable=transferable, source_id=sid))
    require(sum(s["transferable"] for s in result) == 306 and sum(bool(s["unique"]) for s in result) == 26,
            "P3R ordinary transfer flags changed")
    return result


def build(raw: dict) -> dict:
    ref = raw["p3r_reference"]
    recipes_ref = raw["p3r_reference_recipes"]
    sources = [
        source("p3r-personae", "demon-data.json", "Partial", "Pinned P3 Reload main story 194 player personas, not party/enemies or Episode Aigis. Independent original Japanese facts compared; known conflicts receive individual records."),
        source("p3r-ja", ref["roster_url"], "Verified", "194 Japanese original Reload names matched by canonical arcana/base level except Thanatos explicitly adjudicated using original Gameludens and Kamigame level 78. Loki and Seiten Taisei have separate game identities by arcana; keep source IDs/EN canonical names. Not a complete translation of skills."),
        source("p3r-reference-roster", GUIDE, "Partial", "Independent original Reload 194 name/stat/nine-affinity/learned-level rows. Eight base-stat rows, eleven affinity rows, eight learned-level multisets and one base-level row differ from pinned source; retained as per-persona Conflicting entries, not silently corrected. Separate original sources support selected disputed values for all these rows; see their individual source notes, not a game-hardware test."),
        source("p3r-metadata", "comp-config.json", "Verified", "Original Reload ten ordered affinities and fourteen ordinary school identifiers. Almighty intrinsic neutral in all 194 source rows. No trait/treasure behavior. Heart items, cards and Theurgy are source-only and not modeled."),
        source("p3r-skills", "skill-data.json", "Partial", "602 raw labels include party/enemy/Theurgy and other acquisition methods. Only 333 natural ordinary player skills with 1302 learned links. Rank0 is converted to 99 in pinned Reload module and marked nontransferable; 306 ranks 1-9 transferable, 26 sole-owner signature labels, Heaven's Blade multiple natural donors and mutation only additional acquisition. Pinned renderer effect templates and exact original costs; skill card/mutation/compendium rewards not simulated. Independent mechanics guide: " + INHERIT_GUIDE),
        source("p3r-skill-effects", "skill-effects.json", "Partial", "Licensed pinned aqiu generic effect templates rendered using its skillRowToEffect numeric shorthand; not copied in-game text. Direct source renderer: " + REPO + "src/app/pq2/models/skill-importer.ts"),
        source("p3r-skill-ranks", REPO + "src/app/p3r/compendium.module.ts", "Partial", "Original Reload config normalizes rank0 to99; pinned skill importer marks rank>89 unique. Original guide " + INHERIT_GUIDE + " corroborates nontransferable signatures, card bypass and mutation. Native donor constraints only; not all feasible in-game ways to get a skill."),
        source("p3r-inheritance", "comp-config.json", "Partial", "29 used original Reload masks out of 32 source-defined, exact twelve mask school dimensions, passive and Almighty generally eligible subject to per-skill rank/individual restrictions. Original Reload inheritance table cross-check: " + INHERIT_GUIDE + ". No exact slot/player-state or mutation model."),
        source("p3r-chart", ref["chart_url"], "Verified", "All 231 unordered off-diagonal cells of original Reload chart matched pinned table, including Death x Aeon impossible. Same-arcana calculation separately source-reviewed."),
        source("p3r-rules", "fusion-chart.json", "Conflicting", "Main story Reload chart, no treasure mechanics; same-arcana base-level descending and different-arcana ascending/saturation corroborated by original sources. All 21 DLC and all content unlocked assumed; fixed recipes precede normal fusion. Independent sources " + RECIPE_GUIDE + "; " + GAME_GUIDE + "; " + STEAM_GUIDE, MECHANICS_CONFLICT),
        source("p3r-mechanics-powerpyx", recipes_ref["source_url"], "Verified", "2024 main story guide provides 173 concrete no-DLC recipes, all matched offline, including 20 fixed sets. 163/173 also match all-DLC model; ten explicitly recorded DLC-dependent differences. Distinguishing same-arcana and high-threshold examples, not own hardware test."),
        source("p3r-mechanics-guide", GAME_GUIDE, "Conflicting", "Original Reload guide includes screenshot examples for normal and same-arcana fusions and a rank-index hypothesis. Its own calculator and original examples instead support level arithmetic where distinguishable.", MECHANICS_CONFLICT),
        source("p3r-mechanics-player", STEAM_GUIDE, "Partial", "Original 2024 player guide explains base-level formula, descending same-arcana selection excluding ingredients and fixed results; Slime + Legion -> Orpheus. No general triple fusion; exact player-state and slots not modeled."),
        source("p3r-special", "special-recipes.json", "Verified", "22 original Reload fixed sets; twenty non-DLC sets match independent 2024 PowerPyx guide, two DLC fixed sets separately corroborated by Gameludens. No general three-persona rule."),
        source("p3r-special-arsene", recipes_ref["dlc_special_references"]["Arsene"]["url"], "Verified", "Original Reload DLC Arsene fixed three-ingredient set and DLC condition separately corroborated."),
        source("p3r-special-satanael", recipes_ref["dlc_special_references"]["Satanael"]["url"], "Verified", "Original Reload DLC Satanael fixed six-ingredient set and DLC condition separately corroborated."),
        source("p3r-unlocks", "demon-unlocks.json", "Partial", "10 original story requirements, 23 max Social Link conditions, 6 max teammate linked episodes, 21 DLC. Actual save state not read; all unlocked/all DLC assumption. Publisher pack labels normalize the raw Izanagi 'Persona 4 Set 1' spelling to the official single set."),
        source("p3r-dlc-overview", ref["official_dlc_overview"], "Verified", "Official Atlus three original main story Persona DLC packs, separate from Episode Aigis."),
        source("p3r-source-only", "demon-data.json", "Partial", "75 Heart item source records, seven protagonist Theurgy pair unlocks (14 raw 5217 links; excluded from ordinary learned skills). Skill cards, skill mutations and compendium completion rewards retained in raw sources only. Not a guarantee of other acquisition routes. Original skill source " + SKILL_GUIDE + "; separate expansion " + AEGIS),
    ]
    for label, pack in ref["official_dlc"].items():
        sources.append(source(DLC_PACK_IDS[label], pack["url"], "Verified", f"Official publisher store lists {len(pack['members'])} Persona names in {DLC_PACK_LABELS[label]}; canonical source IDs retained (Arsene, DLC Loki A and Seiten Taisei A). No purchase or save-state claims."))
    rules, specials = fusion_data(raw)
    roster, dlc = entities(raw, specials, sources)
    skills = skill_rows(raw, roster, sources)
    validate_example_recipes(raw, rules, specials, dlc)
    require(len({s["id"] for s in sources}) == len(sources), "Duplicate P3R source ID")
    return dict(edition=EDITION, entities=roster, skills=skills, specials=specials, sources=sources, rules=rules)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="compare without rewriting p3r.json")
    args = parser.parse_args()
    snapshot = build(inputs())
    content = json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n"
    if args.check:
        require(TARGET.read_text(encoding="utf-8") == content, "Outdated p3r.json")
    else:
        TARGET.write_text(content, encoding="utf-8", newline="\n")
    for section in ("entities", "skills", "specials", "sources"):
        print(f"{section}: {len(snapshot[section])}")
    print("Conflicting records:", sum(s["status"] == "Conflicting" for s in snapshot["sources"]))
