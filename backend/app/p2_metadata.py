"""Separate, source-bound Persona 2 title-level profiles.

PS1 and PSP source comparisons are partial, not interchangeable port datasets.
The rules are Tarot acquisition requirements and rank links, never fusion charts.
"""
from collections import Counter
from collections.abc import Mapping

P2_EDITIONS = ("p2-is", "p2-ep")
P2_AFFINITY_ELEMENTS = (
    "slash", "gun", "strike", "thrust", "attack", "fire", "water", "wind",
    "earth", "ice", "electric", "nuclear", "light", "dark", "almighty", "nerve", "mind",
)
P2_AFFINITY_CODES = {
    "x": "weak_200", "w": "weak_150", "-": "neutral_100",
    "T": "resist_75", "s": "resist_50", "S": "resist_25",
    "n": "null", "R": "repel_50", "r": "repel_100", "d": "drain_100",
}
P2_SKILL_ELEMENTS = (*P2_AFFINITY_ELEMENTS, "almighty_special", "healing", "support", "ailment", "special")
P2_STAT_ELEMENTS = ("strength", "vitality", "dexterity", "agility", "luck")
P2_FEATURES = {
    "traits": False, "treasures": False, "skill_cards": False, "heart_items": False,
    "theurgy": False, "tarot_summoning": True, "mutations": False, "negotiation": False,
    "fusion_spells": False, "return_items": False, "rumors": False,
}
P2_SOURCE_ONLY = ("skill_cards", "fusion_spells", "mutations", "negotiation",
                  "return_items", "rumors", "port_specific_rules")
P2_PLATFORM_COVERAGE = {"basis": "title_reference", "crosschecked": ["ps1", "psp"], "port_specific_complete": False}
P2_MAJOR_ARCANA = frozenset({
    "Fool", "Magician", "Priestess", "Empress", "Emperor", "Hierophant",
    "Lovers", "Chariot", "Strength", "Hermit", "Fortune", "Justice", "Hanged",
    "Death", "Temperance", "Devil", "Tower", "Star", "Moon", "Sun", "Judgement", "World",
})
# Count the exact title-specific pinned catalog and positive Tarot methods.
# Two EP Tarot counts differ between separately documented PS1/PSP releases.
# Their numeric arithmetic is deliberately unavailable in this shared profile.
_P2_PROFILES = {
    "p2-is": {
        "default": "Vulcanus", "counts": (152, 193, 872, 171, 194, 105, 121),
        "minor": frozenset({"Wand", "Cup", "Sword", "Coin"}),
        "party": frozenset({"Tatsuya", "Eikichi", "Lisa", "Maya", "Yukino", "Jun"}),
        "exp": frozenset({"normal", "short", "early", "later", "long", "latest", "earliest"}),
        "unverified_tarot": frozenset(),
        "methods": {"tarot": 121, "story": 19, "mutation": 175},
    },
    "p2-ep": {
        "default": "Maia", "counts": (163, 208, 908, 182, 220, 113, 137),
        "minor": frozenset({"Rod", "Cup", "Sword", "Pentacle"}),
        "party": frozenset({"Maya", "Ulala", "Katsuya", "Baofu", "Nanjo", "Elly", "Tatsuya"}),
        "exp": frozenset({"normal", "short", "early", "late", "long", "latest", "earliest"}),
        "unverified_tarot": frozenset({"Nannar", "Satan"}),
        "methods": {"tarot": 137, "story": 8, "mutation": 103, "unknown": 2},
    },
}

_ENTITY_FIELDS = {
    "name", "arcana", "level", "stats", "elems", "skills", "trait", "bonus_traits",
    "inherits", "area", "floor", "dlc", "special", "treasure", "condition",
    "condition_source_ids", "source_id", "p2",
}
_SKILL_FIELDS = {"name", "element", "effect", "cost", "unique", "source_id", "transferable"}
_SOURCE_FIELDS = {"id", "url", "imported", "status", "notes", "conflicts"}
_DETAILS_FIELDS = {
    "base_sp", "physical_attack", "physical_defense", "magic_attack", "magic_defense",
    "rank_growth", "rank_exp", "traits", "party_affinity", "return_item",
    "subtype", "extra_skills", "unknown_power",
}
_METHOD_FIELDS = {
    "tarot": {"kind", "arcana", "count", "material_card", "condition", "source_id"},
    "story": {"kind", "condition", "source_id"},
    "mutation": {"kind", "from", "condition", "source_id"},
    "unknown": {"kind", "condition", "source_id"},
}


def _text(value: object, limit: int | None = None) -> bool:
    return isinstance(value, str) and bool(value.strip()) and (limit is None or len(value) <= limit)


def _optional_text(value: object, limit: int | None = None) -> bool:
    return value is None or _text(value, limit)


def validate_p2_metadata(edition: str, metadata: object, *, entity_names: set[str] | None = None,
                         source_ids: set[str] | None = None) -> dict:
    default = _P2_PROFILES[edition]["default"]
    source_id = f"{edition}-metadata"
    expected = {
        "default_persona": default, "affinity_elements": list(P2_AFFINITY_ELEMENTS),
        "affinity_codes": P2_AFFINITY_CODES, "skill_elements": list(P2_SKILL_ELEMENTS),
        "features": P2_FEATURES, "source_only": list(P2_SOURCE_ONLY),
        "inheritance_scope": "native_rank_only", "source_id": source_id,
        "max_ingredients": 0, "mechanics": "tarot_summoning",
        "stat_elements": list(P2_STAT_ELEMENTS), "learned_skill_basis": "rank",
        "platform_coverage": P2_PLATFORM_COVERAGE,
    }
    if (not isinstance(metadata, dict) or metadata != expected
            or type(metadata["max_ingredients"]) is not int
            or any(type(value) is not bool for value in metadata["features"].values())
            or metadata["platform_coverage"]["port_specific_complete"] is not False):
        raise ValueError(f"Invalid {edition} Tarot summoning metadata")
    if entity_names is not None and default not in entity_names:
        raise ValueError(f"Missing {edition} default Persona")
    if source_ids is not None and source_id not in source_ids:
        raise ValueError(f"Missing {edition} metadata source")
    return metadata


def validate_p2_runtime_rules(edition: str, rules: object, *,
                              entity_arcanas: Mapping[str, str] | None = None,
                              source_ids: set[str] | None = None) -> None:
    """Verify typed methods and, when available, their own-edition references."""
    profile = _P2_PROFILES[edition]
    if (not isinstance(rules, dict)
            or set(rules) not in ({"metadata", "summoning"}, {"source_id", "metadata", "summoning"})):
        raise ValueError(f"Invalid {edition} Tarot summoning rules")
    validate_p2_metadata(edition, rules["metadata"],
                         entity_names=set(entity_arcanas) if entity_arcanas is not None else None,
                         source_ids=source_ids)
    methods = rules["summoning"]
    if (not isinstance(methods, dict) or len(methods) != profile["counts"][0]
            or profile["default"] not in methods or any(not _text(name, 120) for name in methods)
            or entity_arcanas is not None and (
                methods.keys() != entity_arcanas.keys()
                or set(entity_arcanas.values()) != P2_MAJOR_ARCANA | profile["minor"]
            )):
        raise ValueError(f"Invalid {edition} summoning targets")
    if not profile["unverified_tarot"] <= methods.keys():
        raise ValueError(f"Missing {edition} explicitly uncertain Tarot targets")
    method_counts = Counter()
    for target, rows in methods.items():
        if not isinstance(rows, list) or not rows:
            raise ValueError(f"Missing {edition} summoning methods")
        known_tarot, unknown = False, False
        seen = set()
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError(f"Invalid {edition} summoning method")
            kind = row.get("kind")
            if (not isinstance(kind, str) or kind not in _METHOD_FIELDS
                    or set(row) != _METHOD_FIELDS[kind]
                    or not _text(row["source_id"], 80)
                    or source_ids is not None and row["source_id"] not in source_ids):
                raise ValueError(f"Invalid {edition} summoning method/source")
            method_counts[kind] += 1
            if kind == "tarot":
                if (known_tarot or not isinstance(row["arcana"], str)
                        or row["arcana"] not in P2_MAJOR_ARCANA
                        or entity_arcanas is not None and row["arcana"] != entity_arcanas[target]
                        or type(row["count"]) is not int or not 1 <= row["count"] <= 999
                        or not _optional_text(row["material_card"], 120)
                        or not _optional_text(row["condition"])):
                    raise ValueError(f"Invalid {edition} Tarot requirement")
                known_tarot = True
            elif kind == "mutation":
                if (not _text(row["from"], 120) or row["from"] == target
                        or row["from"] not in methods or not _optional_text(row["condition"])):
                    raise ValueError(f"Invalid {edition} mutation candidate")
            else:
                if not _text(row["condition"]):
                    raise ValueError(f"Missing {edition} acquisition condition")
                unknown |= kind == "unknown"
            signature = tuple(sorted(row.items()))
            if signature in seen:
                raise ValueError(f"Duplicate {edition} acquisition method")
            seen.add(signature)
        if target in profile["unverified_tarot"] and (known_tarot or not unknown):
            raise ValueError(f"Unverified {edition} Tarot cost must not be used")
    if dict(method_counts) != profile["methods"]:
        raise ValueError(f"Invalid {edition} acquisition method counts")


def _validate_details(edition: str, details: object, source_ids: set[str], skill_names: set[str]) -> list[dict]:
    profile = _P2_PROFILES[edition]
    if not isinstance(details, dict) or set(details) != _DETAILS_FIELDS:
        raise ValueError(f"Invalid {edition} Persona detail fields")
    if (any(type(details[key]) is not int or not 1 <= details[key] <= 999
            for key in ("base_sp", "physical_attack", "physical_defense", "magic_attack", "magic_defense"))
            or not _text(details["rank_growth"], 80)
            or not isinstance(details["rank_exp"], str) or details["rank_exp"] not in profile["exp"]
            or not _optional_text(details["return_item"], 120)
            or details["subtype"] not in (None, "fire", "water", "earth", "wind")):
        raise ValueError(f"Invalid {edition} Persona detail values")
    unknown = details["unknown_power"]
    if (edition == "p2-is" and unknown is not None
            or edition == "p2-ep" and unknown not in ("atk", "rec", "def", "sup", "rev", "spe")):
        raise ValueError(f"Invalid {edition} raw power category")
    traits, party = details["traits"], details["party_affinity"]
    if (not isinstance(traits, list) or not traits or any(not _text(trait, 80) for trait in traits)
            or len(set(traits)) != len(traits) or not isinstance(party, dict)
            or set(party) != profile["party"] or any(grade not in ("x", "w", "-", "s", "n") for grade in party.values())):
        raise ValueError(f"Invalid {edition} Persona traits or compatibility")
    extras = details["extra_skills"]
    if not isinstance(extras, list):
        raise ValueError(f"Invalid {edition} extra skills")
    seen = set()
    for row in extras:
        if (not isinstance(row, dict) or set(row) != {"name", "kind", "source_id"}
                or not _text(row["name"], 120) or row["name"] not in skill_names
                or row["kind"] not in ("mutation", "rumor", "fusion_spell")
                or not _text(row["source_id"], 80) or row["source_id"] not in source_ids
                or (row["name"], row["kind"]) in seen):
            raise ValueError(f"Invalid {edition} extra skill reference")
        seen.add((row["name"], row["kind"]))
    return extras


def validate_p2_content(edition: str, data: dict, skill_names: set[str]) -> None:
    """Reject misplaced modern fields, ranks, unknown data or foreign sources before seed."""
    if set(data) != {"edition", "entities", "skills", "sources", "specials", "rules"} or data["edition"] != edition:
        raise ValueError(f"Unexpected {edition} snapshot fields")
    if data["specials"] != []:
        raise ValueError(f"{edition} does not have Persona fusion recipes")
    if any(set(row) != _SOURCE_FIELDS for row in data["sources"]):
        raise ValueError(f"Unexpected {edition} source fields")
    source_ids = {row["id"] for row in data["sources"]}
    profile = _P2_PROFILES[edition]
    if (len(data["entities"]), len(data["skills"])) != profile["counts"][:2]:
        raise ValueError(f"Invalid {edition} roster or skill count")

    ranks, extra_count = 0, 0
    native_names, extra_names = set(), set()
    entity_arcanas = {}
    for entry in data["entities"]:
        if set(entry) not in (_ENTITY_FIELDS, _ENTITY_FIELDS | {"name_ja", "name_ja_source_id"}):
            raise ValueError(f"Unexpected {edition} entity fields")
        if (not _text(entry["name"], 120) or entry["name"] in entity_arcanas
                or not isinstance(entry["arcana"], str)
                or entry["arcana"] not in P2_MAJOR_ARCANA | profile["minor"]
                or type(entry["level"]) is not int or not 1 <= entry["level"] <= 99
                or not isinstance(entry["stats"], list) or len(entry["stats"]) != 5
                or any(type(value) is not int or not 1 <= value <= 99 for value in entry["stats"])
                or not isinstance(entry["elems"], list) or len(entry["elems"]) != len(P2_AFFINITY_ELEMENTS)
                or any(not isinstance(code, str) or code not in P2_AFFINITY_CODES for code in entry["elems"])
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
        entity_arcanas[entry["name"]] = entry["arcana"]
        learned = entry["skills"]
        if (not isinstance(learned, dict) or not learned or not learned.keys() <= skill_names
                or any(type(rank) is not int or not 1 <= rank <= 8 for rank in learned.values())
                or len(set(learned.values())) != len(learned)):
            raise ValueError(f"Invalid {edition} native rank links")
        native_names.update(learned)
        ranks += len(learned)
        extras = _validate_details(edition, entry["p2"], source_ids, skill_names)
        extra_names.update(row["name"] for row in extras)
        extra_count += len(extras)
    if (ranks, len(native_names), extra_count, len(extra_names)) != profile["counts"][2:6]:
        raise ValueError(f"Invalid {edition} native or extra skill link counts")
    if skill_names != native_names | extra_names:
        raise ValueError(f"Unreferenced {edition} skill")
    for row in data["skills"]:
        if (set(row) != _SKILL_FIELDS or not _text(row["name"], 120)
                or row["element"] not in P2_SKILL_ELEMENTS or not isinstance(row["effect"], str)
                or row["cost"] not in ("Varies (Persona SP)", "Fusion spell")
                or row["transferable"] is not False or row["unique"] != ""
                or not _text(row["source_id"], 80) or row["source_id"] not in source_ids):
            raise ValueError(f"Invalid {edition} rank skill")
    rules = data["rules"]
    if (not isinstance(rules, dict) or set(rules) != {"source_id", "metadata", "summoning"}
            or not _text(rules["source_id"], 80) or rules["source_id"] not in source_ids):
        raise ValueError(f"Missing {edition} rules source")
    validate_p2_runtime_rules(edition, rules, entity_arcanas=entity_arcanas, source_ids=source_ids)


def validate_is_metadata(metadata: object, **references) -> dict:
    return validate_p2_metadata("p2-is", metadata, **references)


def validate_ep_metadata(metadata: object, **references) -> dict:
    return validate_p2_metadata("p2-ep", metadata, **references)


def validate_is_content(data: dict, skill_names: set[str]) -> None:
    validate_p2_content("p2-is", data, skill_names)


def validate_ep_content(data: dict, skill_names: set[str]) -> None:
    validate_p2_content("p2-ep", data, skill_names)


def validate_is_runtime_rules(rules: object) -> None:
    validate_p2_runtime_rules("p2-is", rules)


def validate_ep_runtime_rules(rules: object) -> None:
    validate_p2_runtime_rules("p2-ep", rules)
