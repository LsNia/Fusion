"""Exact Strikers collectible catalogue and verified fixed-recipe source guards."""
import hashlib
import json
from collections.abc import Mapping

STRIKERS_EDITION = "p5s"
STRIKERS_DEFAULT_PERSONA = "Arsene"
STRIKERS_AFFINITY_ELEMENTS = (
    "phys", "gun", "fire", "ice", "electric", "wind", "psy", "nuclear", "bless", "curse",
)
STRIKERS_AFFINITY_CODES = {
    "w": "weak_125", "-": "neutral_100", "s": "resist_50",
    "n": "null", "r": "repel_100", "d": "drain_100",
}
STRIKERS_SKILL_ELEMENTS = (*STRIKERS_AFFINITY_ELEMENTS, "almighty", "ailment", "healing", "support", "passive")
STRIKERS_STAT_ELEMENTS = ("strength", "magic", "endurance", "agility", "luck")
STRIKERS_FEATURES = {
    "traits": False, "treasures": False, "skill_cards": False, "heart_items": False,
    "theurgy": False, "strikers_fusion": True, "inheritance": False, "accidents": False,
    "persona_points": False, "accumulated_power": False, "combos": False,
}
STRIKERS_SOURCE_ONLY = (
    "skill_cards", "combos", "inheritance", "accidents", "persona_points", "accumulated_power",
    "party", "enemy_only", "jail_acquisition", "unlock_conditions",
)
STRIKERS_ARCANA = frozenset({
    "Fool", "Magician", "Priestess", "Empress", "Emperor", "Hierophant",
    "Lovers", "Chariot", "Justice", "Hermit", "Fortune", "Strength", "Hanged",
    "Death", "Temperance", "Devil", "Tower", "Star", "Moon", "Sun", "Judgement",
})
# Frozen independently adjudicated source corpus. These semantic hashes
# bind gameplay facts, not editable source notes or ordering of rows.
STRIKERS_RECIPE_COUNT = 352
STRIKERS_ACQUISITION_COUNT = 42
STRIKERS_RECIPE_DIGEST = "fcd9994b6a34bfcf14e176a6a11e949e42a91511b310b8e0cd3688e52027f782"
STRIKERS_ACQUISITION_DIGEST = "31fabeaf2c908b69589c3840cce402b2712169f6666ec597a6b999dfd6640d96"
STRIKERS_CORE_DIGEST = "cbbe3f2c4c24134da3b08475ebed7baa7a1ec46b855e436ad220550edb2d1081"

_ENTITY_FIELDS = {
    "name", "arcana", "level", "stats", "elems", "skills", "trait", "bonus_traits",
    "inherits", "area", "floor", "dlc", "special", "treasure", "condition",
    "condition_source_ids", "source_id", "p5s",
}
_SKILL_FIELDS = {"name", "element", "effect", "cost", "unique", "source_id", "transferable"}
_SOURCE_FIELDS = {"id", "url", "imported", "status", "notes", "conflicts"}
_RULE_FIELDS = {"metadata", "strikers_recipes", "strikers_acquisitions"}
_RECIPE_FIELDS = {"ingredients", "source_id"}
_INGREDIENT_FIELDS = {"name", "min_level"}
_ACQUISITION_FIELDS = {"area", "source_id"}


def _text(value: object, limit: int | None = None) -> bool:
    return isinstance(value, str) and bool(value.strip()) and (limit is None or len(value) <= limit)


def _own_source(value: object, sources: set[str] | None = None) -> bool:
    return _text(value, 80) and value.startswith("p5s-") and (sources is None or value in sources)


def _digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode("utf-8")).hexdigest()


def strikers_core_digest(core: Mapping[str, tuple[str, int]]) -> str:
    return _digest(sorted((name, arcana, level) for name, (arcana, level) in core.items()))


def strikers_recipe_digest(recipes: Mapping[str, list[dict]]) -> str:
    # Result selection is not inferred from a material-set lookup. Keep
    # every documented target, distinct named set and exact minimum levels.
    return _digest(sorted((target, tuple(sorted((i["name"], i["min_level"]) for i in row["ingredients"])))
                          for target, rows in recipes.items() for row in rows))


def strikers_acquisition_digest(acquisitions: Mapping[str, dict]) -> str:
    return _digest(sorted((name, row["area"]) for name, row in acquisitions.items()))


def validate_strikers_metadata(metadata: object, *, entity_names: set[str] | None = None,
                               source_ids: set[str] | None = None) -> dict:
    expected = {
        "default_persona": STRIKERS_DEFAULT_PERSONA,
        "affinity_elements": list(STRIKERS_AFFINITY_ELEMENTS),
        "affinity_codes": STRIKERS_AFFINITY_CODES,
        "skill_elements": list(STRIKERS_SKILL_ELEMENTS),
        "features": STRIKERS_FEATURES, "source_only": list(STRIKERS_SOURCE_ONLY),
        "inheritance_scope": "native_level_only", "source_id": "p5s-metadata",
        "mechanics": "strikers_fusion", "stat_elements": list(STRIKERS_STAT_ELEMENTS),
        "learned_skill_basis": "level", "max_ingredients": 0, "strikers_max_ingredients": 5,
    }
    if (not isinstance(metadata, dict) or metadata != expected
            or type(metadata["max_ingredients"]) is not int
            or type(metadata["strikers_max_ingredients"]) is not int
            or any(type(value) is not bool for value in metadata["features"].values())):
        raise ValueError("Invalid Strikers metadata")
    if entity_names is not None and STRIKERS_DEFAULT_PERSONA not in entity_names:
        raise ValueError("Missing Strikers default Persona")
    if source_ids is not None and "p5s-metadata" not in source_ids:
        raise ValueError("Missing Strikers metadata source")
    return metadata


def validate_strikers_runtime_rules(rules: object, *,
                                     entity_core: Mapping[str, tuple[str, int]] | None = None,
                                     source_ids: set[str] | None = None) -> None:
    """Check exact own-edition source facts without constructing a route graph."""
    if not isinstance(rules, dict) or set(rules) not in (_RULE_FIELDS, _RULE_FIELDS | {"source_id"}):
        raise ValueError("Invalid Strikers fixed recipe rules")
    validate_strikers_metadata(rules["metadata"],
                               entity_names=set(entity_core) if entity_core is not None else None,
                               source_ids=source_ids)
    if entity_core is not None:
        if (len(entity_core) != 67
                or any(not _text(name, 120) or not isinstance(row, tuple) or len(row) != 2
                       or not isinstance(row[0], str) or row[0] not in STRIKERS_ARCANA
                       or type(row[1]) is not int or not 1 <= row[1] <= 99
                       for name, row in entity_core.items())
                or {row[0] for row in entity_core.values()} != STRIKERS_ARCANA
                or strikers_core_digest(entity_core) != STRIKERS_CORE_DIGEST):
            raise ValueError("Invalid Strikers source-bound Persona roster")
    recipes = rules["strikers_recipes"]
    if (not isinstance(recipes, dict) or len(recipes) != 67 or STRIKERS_DEFAULT_PERSONA not in recipes
            or any(not _text(name, 120) for name in recipes)
            or entity_core is not None and recipes.keys() != entity_core.keys()):
        raise ValueError("Invalid Strikers fixed recipe targets")
    count = 0
    for target, rows in recipes.items():
        if not isinstance(rows, list):
            raise ValueError("Invalid Strikers fixed recipe rows")
        seen = set()
        for row in rows:
            if (not isinstance(row, dict) or set(row) != _RECIPE_FIELDS
                    or not _own_source(row["source_id"], source_ids)
                    or not isinstance(row["ingredients"], list) or not 2 <= len(row["ingredients"]) <= 5):
                raise ValueError("Invalid Strikers fixed recipe or source")
            names = set()
            for ingredient in row["ingredients"]:
                if (not isinstance(ingredient, dict) or set(ingredient) != _INGREDIENT_FIELDS
                        or not _text(ingredient["name"], 120) or ingredient["name"] not in recipes
                        or ingredient["name"] == target or ingredient["name"] in names
                        or type(ingredient["min_level"]) is not int or not 1 <= ingredient["min_level"] <= 99
                        or entity_core is not None and ingredient["min_level"] < entity_core[ingredient["name"]][1]):
                    raise ValueError("Invalid Strikers ingredient level requirement")
                names.add(ingredient["name"])
            key = frozenset(names)
            if key in seen:
                raise ValueError("Duplicate Strikers result recipe")
            seen.add(key)
            count += 1
    if count != STRIKERS_RECIPE_COUNT or strikers_recipe_digest(recipes) != STRIKERS_RECIPE_DIGEST:
        raise ValueError("Invalid Strikers source-bound fixed recipes")

    acquisitions = rules["strikers_acquisitions"]
    if (not isinstance(acquisitions, dict) or not acquisitions.keys() <= recipes.keys()
            or STRIKERS_DEFAULT_PERSONA not in acquisitions):
        raise ValueError("Invalid Strikers acquisition sources")
    for row in acquisitions.values():
        if (not isinstance(row, dict) or set(row) != _ACQUISITION_FIELDS
                or not _text(row["area"]) or not _own_source(row["source_id"], source_ids)):
            raise ValueError("Invalid Strikers acquisition source")
    if (len(acquisitions) != STRIKERS_ACQUISITION_COUNT
            or strikers_acquisition_digest(acquisitions) != STRIKERS_ACQUISITION_DIGEST):
        raise ValueError("Invalid Strikers source-bound acquisition list")


def validate_strikers_content(data: dict, skill_names: set[str]) -> None:
    if set(data) != {"edition", "entities", "skills", "sources", "specials", "rules"} or data["edition"] != STRIKERS_EDITION:
        raise ValueError("Unexpected Strikers snapshot fields")
    if data["specials"] != []:
        raise ValueError("Strikers fixed recipes cannot include standard special fusion recipes")
    if any(set(row) != _SOURCE_FIELDS or not _own_source(row["id"]) for row in data["sources"]):
        raise ValueError("Invalid Strikers source fields")
    source_ids = {row["id"] for row in data["sources"]}
    if len(data["entities"]) != 67 or len(data["skills"]) != 215:
        raise ValueError("Invalid Strikers Persona or skill count")

    ranks, combo_count = 0, 0
    native_names, combo_names = set(), set()
    core = {}
    for entry in data["entities"]:
        if set(entry) not in (_ENTITY_FIELDS, _ENTITY_FIELDS | {"name_ja", "name_ja_source_id"}):
            raise ValueError("Unexpected Strikers entity fields")
        if (not _text(entry["name"], 120) or entry["name"] in core
                or not isinstance(entry["arcana"], str) or entry["arcana"] not in STRIKERS_ARCANA
                or type(entry["level"]) is not int or not 1 <= entry["level"] <= 99
                or not isinstance(entry["stats"], list) or len(entry["stats"]) != 5
                or any(type(value) is not int or not 1 <= value <= 99 for value in entry["stats"])
                or not isinstance(entry["elems"], list) or len(entry["elems"]) != len(STRIKERS_AFFINITY_ELEMENTS)
                or any(not isinstance(code, str) or code not in STRIKERS_AFFINITY_CODES for code in entry["elems"])
                or entry["trait"] != "" or entry["bonus_traits"] != [] or entry["inherits"] != ""
                or any(not isinstance(entry[field], str) for field in ("area", "floor", "condition"))
                or any(entry[field] is not False for field in ("dlc", "special", "treasure"))
                or not _own_source(entry["source_id"], source_ids)
                or not isinstance(entry["condition_source_ids"], list)
                or any(not _own_source(ref, source_ids) for ref in entry["condition_source_ids"])):
            raise ValueError("Invalid Strikers Persona data")
        if "name_ja" in entry and (not _text(entry["name_ja"], 120)
                                   or not _own_source(entry["name_ja_source_id"], source_ids)):
            raise ValueError("Invalid Strikers Japanese name source")
        core[entry["name"]] = (entry["arcana"], entry["level"])
        learned = entry["skills"]
        if (not isinstance(learned, dict) or not learned or not learned.keys() <= skill_names
                or any(type(level) is not int or not (level == 0 or entry["level"] <= level <= 99)
                       for level in learned.values())):
            raise ValueError("Invalid Strikers native skill links")
        native_names.update(learned)
        ranks += len(learned)
        details = entry["p5s"]
        if not isinstance(details, dict) or set(details) != {"combo_skills"} or not isinstance(details["combo_skills"], list):
            raise ValueError("Invalid Strikers combo reference fields")
        seen = set()
        for row in details["combo_skills"]:
            if (not isinstance(row, dict) or set(row) != {"name", "source_id"}
                    or not _text(row["name"], 120) or row["name"] not in skill_names or row["name"] in seen
                    or row["source_id"] != "p5s-combos" or row["source_id"] not in source_ids):
                raise ValueError("Invalid Strikers combo skill reference")
            seen.add(row["name"])
        combo_names.update(seen)
        combo_count += len(seen)
    if ranks != 360 or len(native_names) != 214 or combo_count != 201 or skill_names != native_names | combo_names:
        raise ValueError("Invalid Strikers native or combo skill count")
    for row in data["skills"]:
        if (set(row) != _SKILL_FIELDS or not _text(row["name"], 120)
                or row["element"] not in STRIKERS_SKILL_ELEMENTS
                or not isinstance(row["effect"], str) or not isinstance(row["cost"], str)
                or row["transferable"] is not False or row["unique"] != ""
                or not _own_source(row["source_id"], source_ids)):
            raise ValueError("Invalid Strikers skill")
    rules = data["rules"]
    if (not isinstance(rules, dict) or set(rules) != _RULE_FIELDS | {"source_id"}
            or not _own_source(rules["source_id"], source_ids)):
        raise ValueError("Missing Strikers rules source")
    validate_strikers_runtime_rules(rules, entity_core=core, source_ids=source_ids)
