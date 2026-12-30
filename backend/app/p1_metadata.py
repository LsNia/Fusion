"""Exact original Japanese PS1 and PSP Persona 1 Spell Card profiles.

The two platform overlays share source-confirmed base identities, not a
generic Persona fusion engine. Fingerprints bind only deterministic operands,
Totem requirements, chart, and Persona rank pools; source notes remain editable.
"""
import hashlib
import json
from collections.abc import Mapping

P1_EDITIONS = ("p1-ps1", "p1-psp")
P1_AFFINITY_ELEMENTS = (
    "one_hand_sword", "two_hand_sword", "spear", "axe", "whip", "thrown", "arrow", "fist",
    "handgun", "machine_gun", "shotgun", "rifle", "technique", "rush",
    "fire", "ice", "wind", "earth", "electric", "nuclear", "blast", "gravity",
    "expel", "miracle", "death", "curse", "nerve", "almighty",
)
P1_AFFINITY_CODES = {
    "X": "weak_300", "x": "weak_200", "W": "weak_175", "w": "weak_150", "V": "weak_125",
    "-": "neutral_100", "T": "resist_75", "s": "resist_50", "S": "resist_25",
    "n": "null", "R": "repel_50", "r": "repel_100", "Q": "repel_200",
    "D": "drain_50", "d": "drain_100",
}
P1_SKILL_ELEMENTS = (*P1_AFFINITY_ELEMENTS, "occult", "bless", "prayer", "special", "normal")
P1_STAT_ELEMENTS = ("strength", "vitality", "dexterity", "agility", "luck")
P1_NATIVE_RANKS = frozenset({1, 3, 4, 5, 7, 8})
P1_FEATURES = {
    "traits": False, "treasures": False, "skill_cards": False, "heart_items": False,
    "theurgy": False, "spell_card_fusion": True, "negotiation": False, "inheritance": False,
    "accidents": False, "gems": False, "return_items": False,
}
P1_SOURCE_ONLY = ("negotiation", "inheritance", "accidents", "gems", "return_items", "port_specific_rules")
P1_ORDER_NAMES = frozenset({
    "Night", "Yoma", "Fairy", "Divine", "Fallen", "Snake", "Drake", "Flight",
    "Raptor", "Beast", "Wilder", "Femme", "Brute", "Jirae", "Jaki", "Haunt", "Spirit", "Grave", "Foul",
})
P1_ARCANA = frozenset({
    "Fool", "Magician", "Priestess", "Empress", "Emperor", "Hierophant",
    "Lovers", "Chariot", "Strength", "Hermit", "Fortune", "Justice", "Hanged",
    "Death", "Temperance", "Devil", "Tower", "Star", "Moon", "Sun", "Judgement", "World",
})
P1_ACCIDENT_NAMES = frozenset({"Kamakura Gongorou", "Narukami", "Tenjiku Tokubei"})
P1_FIXED_NAMES = frozenset({
    "Garuda", "Ildanach", "Indra", "Kali", "Lucifer", "Pallas Athena", "Shiva",
    "Shokuin", "Skuld", "Vishnu", "Vohu Manah",
})
P1_PARTY = frozenset({"Naoya", "Maki", "Mark", "Nanjo", "Brown", "Elly", "Ayase", "Yukino", "Reiji"})

# Canonical JSON SHA-256 independent of source notes and row order. Both
# platform tables were independently matched to these shared identities;
# retain explicit per-platform contracts rather than an edition fallback.
_P1_PROFILES = {
    "p1-ps1": {
        "platform": "ps1", "counts": (100, 203, 519),
        "chart": "2ee6c31bb179c1eeb5140065f51f3f9ba931b59164feabe512e3417fd10e5377",
        "cards": "278cc251c09a73eb655f4d40d30501e765e44609eefda913509b0bb0cd7c3a0b",
        "totems": "6871ff7b015f1fb72b3d238ecbc4c5520f6175ad9c589c9e904e775b6aebe020",
        "entities": "6a6d26f9433be1e1bc1de757d68a2d32bd635cdaa617a22fcfc08e3d28901d3e",
    },
    "p1-psp": {
        "platform": "psp", "counts": (100, 205, 526),
        "chart": "2ee6c31bb179c1eeb5140065f51f3f9ba931b59164feabe512e3417fd10e5377",
        "cards": "278cc251c09a73eb655f4d40d30501e765e44609eefda913509b0bb0cd7c3a0b",
        "totems": "6871ff7b015f1fb72b3d238ecbc4c5520f6175ad9c589c9e904e775b6aebe020",
        "entities": "6a6d26f9433be1e1bc1de757d68a2d32bd635cdaa617a22fcfc08e3d28901d3e",
    },
}
_DEFAULT_PERSONA = "Seimen Kongou"
_ENTITY_FIELDS = {
    "name", "arcana", "level", "stats", "elems", "skills", "trait", "bonus_traits",
    "inherits", "area", "floor", "dlc", "special", "treasure", "condition",
    "condition_source_ids", "source_id", "p1",
}
_SKILL_FIELDS = {"name", "element", "effect", "cost", "unique", "source_id", "transferable"}
_SOURCE_FIELDS = {"id", "url", "imported", "status", "notes", "conflicts"}
_DETAILS_FIELDS = {
    "base_sp", "magic_attack", "magic_defense", "rank_growth", "party_affinity",
    "return_item", "subtype", "inheritance_mask",
}
_CARD_FIELDS = {"name", "name_ja", "order", "level", "transfers", "areas", "source_id"}
_TOTEM_FIELDS = {"result", "item", "ingredients", "source_id"}
_RULE_FIELDS = {"metadata", "spell_cards", "totems", "card_fusion"}
_FUSION_FIELDS = {"chart", "ordinary_threshold", "saturate", "generic_totems", "source_id", "threshold_source_id"}


def _text(value: object, limit: int | None = None) -> bool:
    return isinstance(value, str) and bool(value.strip()) and (limit is None or len(value) <= limit)


def _optional_text(value: object, limit: int | None = None) -> bool:
    return value is None or _text(value, limit)


def _labels(value: object, limit: int = 120) -> bool:
    return isinstance(value, list) and all(_text(label, limit) for label in value)


def _digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode("utf-8")).hexdigest()


def validate_p1_metadata(edition: str, metadata: object, *, entity_names: set[str] | None = None,
                         source_ids: set[str] | None = None) -> dict:
    platform = _P1_PROFILES[edition]["platform"]
    source_id = f"{edition}-metadata"
    expected = {
        "default_persona": _DEFAULT_PERSONA, "affinity_elements": list(P1_AFFINITY_ELEMENTS),
        "affinity_codes": P1_AFFINITY_CODES, "skill_elements": list(P1_SKILL_ELEMENTS),
        "features": P1_FEATURES, "source_only": list(P1_SOURCE_ONLY),
        "inheritance_scope": "native_rank_only", "source_id": source_id,
        "max_ingredients": 0, "spell_cards_per_fusion": 2, "mechanics": "spell_card_fusion",
        "stat_elements": list(P1_STAT_ELEMENTS), "learned_skill_basis": "rank",
        "platform_coverage": {"basis": "shared_core_with_port_overlay", "platform": platform,
                              "port_specific_complete": False},
    }
    if (not isinstance(metadata, dict) or metadata != expected
            or type(metadata["max_ingredients"]) is not int
            or type(metadata["spell_cards_per_fusion"]) is not int
            or any(type(value) is not bool for value in metadata["features"].values())
            or metadata["platform_coverage"]["port_specific_complete"] is not False):
        raise ValueError(f"Invalid {edition} Spell Card metadata")
    if entity_names is not None and _DEFAULT_PERSONA not in entity_names:
        raise ValueError(f"Missing {edition} default Persona")
    if source_ids is not None and source_id not in source_ids:
        raise ValueError(f"Missing {edition} metadata source")
    return metadata


def validate_p1_runtime_rules(edition: str, rules: object, *,
                              entity_core: Mapping[str, tuple[str, int]] | None = None,
                              skill_names: set[str] | None = None,
                              source_ids: set[str] | None = None) -> None:
    """Fail closed on foreign/altered formula operands, requirements or rules."""
    profile = _P1_PROFILES[edition]
    if not isinstance(rules, dict) or set(rules) not in (_RULE_FIELDS, _RULE_FIELDS | {"source_id"}):
        raise ValueError(f"Invalid {edition} Spell Card rules")
    validate_p1_metadata(edition, rules["metadata"],
                         entity_names=set(entity_core) if entity_core is not None else None,
                         source_ids=source_ids)
    if entity_core is not None:
        if (len(entity_core) != profile["counts"][0]
                or any(not _text(name, 120) or not isinstance(row, tuple) or len(row) != 2
                       or not isinstance(row[0], str) or row[0] not in P1_ARCANA
                       or type(row[1]) is not int or not 1 <= row[1] <= 99
                       for name, row in entity_core.items())
                or {row[0] for row in entity_core.values()} != P1_ARCANA
                or {name for name, row in entity_core.items() if row[0] == "Fool"} != P1_ACCIDENT_NAMES
                or _digest(sorted((name, arcana, level) for name, (arcana, level) in entity_core.items())) != profile["entities"]):
            raise ValueError(f"Invalid {edition} source-bound Persona rank pools")

    cards = rules["spell_cards"]
    if not isinstance(cards, list) or len(cards) != 142:
        raise ValueError(f"Invalid {edition} Spell Card count")
    card_names, orders, transfer_names = set(), set(), set()
    for row in cards:
        if (not isinstance(row, dict) or set(row) != _CARD_FIELDS
                or not _text(row["name"], 120) or row["name"] in card_names
                or not _text(row["name_ja"], 120)
                or not isinstance(row["order"], str) or row["order"] not in P1_ORDER_NAMES
                or type(row["level"]) is not int or not 1 <= row["level"] <= 99
                or not _labels(row["transfers"]) or not _labels(row["areas"]) or not row["areas"]
                or row["source_id"] != f"{edition}-cards"
                or source_ids is not None and row["source_id"] not in source_ids):
            raise ValueError(f"Invalid {edition} Spell Card data/source")
        card_names.add(row["name"])
        orders.add(row["order"])
        transfer_names.update(row["transfers"])
    if (orders != P1_ORDER_NAMES
            or skill_names is not None and not transfer_names <= skill_names
            or _digest(sorted((row["name"], row["order"], row["level"]) for row in cards)) != profile["cards"]):
        raise ValueError(f"Invalid {edition} source-bound Spell Card operands")

    totems = rules["totems"]
    if not isinstance(totems, list) or len(totems) != 40:
        raise ValueError(f"Invalid {edition} Totem count")
    items, targets, fixed = set(), set(), set()
    for row in totems:
        if (not isinstance(row, dict) or set(row) != _TOTEM_FIELDS
                or not _text(row["result"], 120) or row["result"] in targets or row["result"] in P1_ACCIDENT_NAMES
                or entity_core is not None and row["result"] not in entity_core
                or not _text(row["item"], 120) or row["item"] in items
                or row["source_id"] != f"{edition}-totems"
                or source_ids is not None and row["source_id"] not in source_ids):
            raise ValueError(f"Invalid {edition} Totem target/item/source")
        ingredients = row["ingredients"]
        if ingredients is not None:
            if (not _labels(ingredients) or len(ingredients) != 2 or len(set(ingredients)) != 2
                    or not set(ingredients) <= card_names or row["result"] not in P1_FIXED_NAMES):
                raise ValueError(f"Invalid {edition} two-card Totem requirement")
            fixed.add(row["result"])
        targets.add(row["result"])
        items.add(row["item"])
    if (fixed != P1_FIXED_NAMES
            or _digest(sorted((row["result"], row["item"], row["ingredients"]) for row in totems)) != profile["totems"]):
        raise ValueError(f"Invalid {edition} source-bound Totem requirements")
    if entity_core is not None:
        pools = {arcana: set() for arcana in P1_ARCANA - {"Fool"}}
        for name, (arcana, level) in entity_core.items():
            if name in targets | P1_ACCIDENT_NAMES:
                continue
            if level in pools[arcana]:
                raise ValueError(f"Duplicate {edition} ordinary rank")
            pools[arcana].add(level)
        if any(not levels for levels in pools.values()) or sum(map(len, pools.values())) != 57:
            raise ValueError(f"Invalid {edition} ordinary rank pools")

    fusion = rules["card_fusion"]
    if (not isinstance(fusion, dict) or set(fusion) != _FUSION_FIELDS
            or fusion["ordinary_threshold"] != "intersection_inclusive_strict" or fusion["saturate"] is not True
            or fusion["generic_totems"] != "verified_ordinary_arcana"
            or fusion["source_id"] != f"{edition}-chart" or fusion["threshold_source_id"] != f"{edition}-threshold"
            or source_ids is not None and not {fusion["source_id"], fusion["threshold_source_id"]} <= source_ids):
        raise ValueError(f"Invalid {edition} conservative Spell Card formula marker")
    chart = fusion["chart"]
    if (not isinstance(chart, dict) or set(chart) != P1_ORDER_NAMES
            or any(not isinstance(others, dict) or set(others) != P1_ORDER_NAMES - {order}
                   for order, others in chart.items())
            or any(not isinstance(arcana, str) or arcana not in P1_ARCANA - {"Fool"}
                   or chart[other][order] != arcana
                   for order, others in chart.items() for other, arcana in others.items())
            or _digest(chart) != profile["chart"]):
        raise ValueError(f"Invalid {edition} source-bound Order chart")


def _validate_details(edition: str, details: object) -> bool:
    if not isinstance(details, dict) or set(details) != _DETAILS_FIELDS:
        raise ValueError(f"Invalid {edition} Persona detail fields")
    if (any(type(details[key]) is not int or not 1 <= details[key] <= 999
            for key in ("base_sp", "magic_attack", "magic_defense"))
            or not _text(details["rank_growth"], 80)
            or not _optional_text(details["return_item"], 120)
            or details["subtype"] not in P1_SKILL_ELEMENTS):
        raise ValueError(f"Invalid {edition} Persona detail values")
    mask, party = details["inheritance_mask"], details["party_affinity"]
    if (mask is not None and (not isinstance(mask, str) or len(mask) != 9 or not set(mask) <= {"o", "x", "-"})
            or not isinstance(party, dict) or set(party) != P1_PARTY
            or any(grade not in ("x", "w", "s", "n") for grade in party.values())):
        raise ValueError(f"Invalid {edition} raw mask or compatibility")
    return mask is not None


def validate_p1_content(edition: str, data: dict, skill_names: set[str]) -> None:
    """Validate own platform data, rank links and rule cross-references."""
    if set(data) != {"edition", "entities", "skills", "sources", "specials", "rules"} or data["edition"] != edition:
        raise ValueError(f"Unexpected {edition} snapshot fields")
    if data["specials"] != []:
        raise ValueError(f"{edition} does not have Persona fusion recipes")
    if any(set(row) != _SOURCE_FIELDS for row in data["sources"]):
        raise ValueError(f"Unexpected {edition} source fields")
    source_ids = {row["id"] for row in data["sources"]}
    profile = _P1_PROFILES[edition]
    if (len(data["entities"]), len(data["skills"])) != profile["counts"][:2]:
        raise ValueError(f"Invalid {edition} Persona or skill count")

    ranks, masks = 0, 0
    native_names = set()
    core = {}
    for entry in data["entities"]:
        if set(entry) not in (_ENTITY_FIELDS, _ENTITY_FIELDS | {"name_ja", "name_ja_source_id"}):
            raise ValueError(f"Unexpected {edition} entity fields")
        if (not _text(entry["name"], 120) or entry["name"] in core
                or not isinstance(entry["arcana"], str) or entry["arcana"] not in P1_ARCANA
                or type(entry["level"]) is not int or not 1 <= entry["level"] <= 99
                or not isinstance(entry["stats"], list) or len(entry["stats"]) != 5
                or any(type(value) is not int or not 1 <= value <= 99 for value in entry["stats"])
                or not isinstance(entry["elems"], list) or len(entry["elems"]) != len(P1_AFFINITY_ELEMENTS)
                or any(not isinstance(code, str) or code not in P1_AFFINITY_CODES for code in entry["elems"])
                or entry["trait"] != "" or entry["bonus_traits"] != [] or entry["inherits"] != ""
                or any(not isinstance(entry[field], str) for field in ("area", "floor", "condition"))
                or any(entry[field] is not False for field in ("dlc", "special", "treasure"))
                or not _text(entry["source_id"], 80) or entry["source_id"] not in source_ids
                or not isinstance(entry["condition_source_ids"], list)
                or any(not _text(ref, 80) or ref not in source_ids for ref in entry["condition_source_ids"])):
            raise ValueError(f"Invalid {edition} Persona data")
        if "name_ja" in entry and (not _text(entry["name_ja"], 120)
                                   or not _text(entry["name_ja_source_id"], 80)
                                   or entry["name_ja_source_id"] not in source_ids):
            raise ValueError(f"Invalid {edition} Japanese name source")
        core[entry["name"]] = (entry["arcana"], entry["level"])
        learned = entry["skills"]
        if (not isinstance(learned, dict) or not learned or not learned.keys() <= skill_names
                or any(type(rank) is not int or rank not in P1_NATIVE_RANKS for rank in learned.values())
                or len(set(learned.values())) != len(learned)):
            raise ValueError(f"Invalid {edition} native rank links")
        native_names.update(learned)
        ranks += len(learned)
        masks += _validate_details(edition, entry["p1"])
    if ranks != profile["counts"][2] or masks != 75:
        raise ValueError(f"Invalid {edition} native link or raw mask counts")
    for row in data["skills"]:
        if (set(row) != _SKILL_FIELDS or not _text(row["name"], 120)
                or row["element"] not in P1_SKILL_ELEMENTS or not isinstance(row["effect"], str)
                or row["cost"] != "Varies (Persona SP)"
                or row["transferable"] is not False or row["unique"] != ""
                or not _text(row["source_id"], 80) or row["source_id"] not in source_ids):
            raise ValueError(f"Invalid {edition} rank skill")
    rules = data["rules"]
    if (not isinstance(rules, dict) or set(rules) != _RULE_FIELDS | {"source_id"}
            or not _text(rules["source_id"], 80) or rules["source_id"] not in source_ids):
        raise ValueError(f"Missing {edition} rules source")
    validate_p1_runtime_rules(edition, rules, entity_core=core, skill_names=skill_names, source_ids=source_ids)
    transfers = {skill for card in rules["spell_cards"] for skill in card["transfers"]}
    if skill_names != native_names | transfers:
        raise ValueError(f"Unreferenced {edition} skill")


def validate_ps1_metadata(metadata: object, **references) -> dict:
    return validate_p1_metadata("p1-ps1", metadata, **references)


def validate_psp_metadata(metadata: object, **references) -> dict:
    return validate_p1_metadata("p1-psp", metadata, **references)


def validate_ps1_content(data: dict, skill_names: set[str]) -> None:
    validate_p1_content("p1-ps1", data, skill_names)


def validate_psp_content(data: dict, skill_names: set[str]) -> None:
    validate_p1_content("p1-psp", data, skill_names)


def validate_ps1_runtime_rules(rules: object) -> None:
    validate_p1_runtime_rules("p1-ps1", rules)


def validate_psp_runtime_rules(rules: object) -> None:
    validate_p1_runtime_rules("p1-psp", rules)
