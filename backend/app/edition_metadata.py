"""Strict edition-specific metadata and source-only boundaries."""

from .smt3_metadata import validate_smt3_content, validate_smt3_metadata, validate_smt3_runtime_rules
from .smt4_metadata import validate_smt4_content, validate_smt4_metadata, validate_smt4_runtime_rules
from .smt4a_metadata import validate_smt4a_content, validate_smt4a_metadata, validate_smt4a_runtime_rules
from .smt5_metadata import validate_smt5_content, validate_smt5_metadata, validate_smt5_runtime_rules
from .smt5v_metadata import validate_smt5v_content, validate_smt5v_metadata, validate_smt5v_runtime_rules

from .p5s_metadata import (
    validate_strikers_content, validate_strikers_metadata, validate_strikers_runtime_rules,
)
from .p1_metadata import (
    validate_ps1_content, validate_ps1_metadata, validate_ps1_runtime_rules,
    validate_psp_content, validate_psp_metadata, validate_psp_runtime_rules,
)
from .p2_metadata import (
    validate_ep_content, validate_ep_metadata, validate_ep_runtime_rules,
    validate_is_content, validate_is_metadata, validate_is_runtime_rules,
)

RELOAD_EDITION = "p3r"
RELOAD_DEFAULT_PERSONA = "Orpheus"
RELOAD_AFFINITY_ELEMENTS = (
    "slash", "strike", "pierce", "fire", "ice", "electric", "wind", "light", "dark", "almighty",
)
RELOAD_AFFINITY_CODES = {
    "-": "neutral", "wk": "weak", "rs": "resist", "nu": "null", "rp": "repel", "ab": "drain",
}
RELOAD_SKILL_ELEMENTS = (*RELOAD_AFFINITY_ELEMENTS, "ailment", "healing", "support", "passive")
RELOAD_FEATURES = {
    "traits": False, "treasures": False, "skill_cards": False, "heart_items": False, "theurgy": False,
}
RELOAD_SOURCE_ONLY = ("heart_items", "skill_cards", "theurgy")
RELOAD_INHERITANCE_SCOPE = "ordinary_native_donor"
RELOAD_ARCANA = (
    "Fool", "Magician", "Priestess", "Empress", "Emperor", "Hierophant",
    "Lovers", "Chariot", "Justice", "Hermit", "Fortune", "Strength", "Hanged",
    "Death", "Temperance", "Devil", "Tower", "Star", "Moon", "Sun", "Judgement", "Aeon",
)
RELOAD_INHERITANCE_IDS = (
    "strikeA", "pierceA", "slashA", "iceA", "fireA", "windA", "elecA", "darkA",
    "lightA", "iceD", "fireD", "windD", "elecD", "iceL", "fireL", "windL", "elecL",
    "strikeB", "pierceB", "fireB", "iceB", "elecB", "windB", "lightB", "slashB",
    "lidarkA", "ailment", "recovery", "almighty",
)

_METADATA_FIELDS = {
    "default_persona", "affinity_elements", "affinity_codes", "skill_elements", "features",
    "source_only", "inheritance_scope", "source_id",
}
_ENTITY_FIELDS = {
    "name", "name_ja", "name_ja_source_id", "arcana", "level", "stats", "elems", "skills",
    "trait", "bonus_traits", "inherits", "area", "floor", "dlc", "special", "treasure",
    "condition", "condition_source_ids", "source_id",
}
_SKILL_FIELDS = {"name", "element", "effect", "cost", "unique", "source_id", "transferable"}
_SOURCE_FIELDS = {"id", "url", "imported", "status", "notes", "conflicts"}
_SPECIAL_FIELDS = {"result", "ingredients", "source_id"}
_RULE_FIELDS = {"source_id", "arcana", "treasure", "inheritance", "metadata"}


def validate_reload_metadata(
    metadata: object, *, entity_names: set[str] | None = None, source_ids: set[str] | None = None,
) -> dict:
    """Validate metadata independently of the snapshot's declared dimensions."""
    if not isinstance(metadata, dict) or set(metadata) != _METADATA_FIELDS:
        raise ValueError("Invalid P3 Reload metadata fields")
    if (metadata["default_persona"] != RELOAD_DEFAULT_PERSONA
            or entity_names is not None and RELOAD_DEFAULT_PERSONA not in entity_names):
        raise ValueError("Invalid P3 Reload default Persona")
    if metadata["affinity_elements"] != list(RELOAD_AFFINITY_ELEMENTS):
        raise ValueError("Invalid P3 Reload affinity order")
    if metadata["affinity_codes"] != RELOAD_AFFINITY_CODES:
        raise ValueError("Invalid P3 Reload affinity codes")
    if metadata["skill_elements"] != list(RELOAD_SKILL_ELEMENTS):
        raise ValueError("Invalid P3 Reload skill elements")
    features = metadata["features"]
    if (not isinstance(features, dict) or set(features) != set(RELOAD_FEATURES)
            or any(value is not False for value in features.values())):
        raise ValueError("Invalid P3 Reload modeled features")
    if metadata["source_only"] != list(RELOAD_SOURCE_ONLY):
        raise ValueError("Invalid P3 Reload source-only scope")
    if metadata["inheritance_scope"] != RELOAD_INHERITANCE_SCOPE:
        raise ValueError("Invalid P3 Reload inheritance scope")
    source = metadata["source_id"]
    if (not isinstance(source, str) or not source
            or source_ids is not None and source not in source_ids):
        raise ValueError("Missing P3 Reload metadata source")
    return metadata


def validate_reload_content(data: dict, skill_names: set[str]) -> None:
    """Reject cross-edition schools, unsupported features and silently dropped fields."""
    if set(data) != {"edition", "entities", "skills", "sources", "specials", "rules"}:
        raise ValueError("Unexpected P3 Reload snapshot fields")
    if any(set(row) != _SOURCE_FIELDS for row in data["sources"]):
        raise ValueError("Unexpected P3 Reload source fields")
    if any(set(row) != _ENTITY_FIELDS for row in data["entities"]):
        raise ValueError("Unexpected P3 Reload entity fields")
    if any(set(row) != _SKILL_FIELDS for row in data["skills"]):
        raise ValueError("Unexpected P3 Reload skill fields")
    if any(set(row) != _SPECIAL_FIELDS for row in data["specials"]):
        raise ValueError("Unexpected P3 Reload special fields")
    rules = data["rules"]
    if set(rules) != _RULE_FIELDS or rules["treasure"] != {}:
        raise ValueError("Invalid P3 Reload rule fields")

    arcs = set(RELOAD_ARCANA)
    chart = rules["arcana"]
    if not isinstance(chart, dict) or set(chart) != arcs:
        raise ValueError("Invalid P3 Reload arcana chart")
    for arc, row in chart.items():
        expected = arcs - ({"Aeon"} if arc == "Death" else {"Death"} if arc == "Aeon" else set())
        if (not isinstance(row, dict) or set(row) != expected
                or row.get(arc) != arc
                or any(not isinstance(value, str) or value not in arcs for value in row.values())):
            raise ValueError("Invalid P3 Reload arcana chart")
    if any(chart[b].get(a) != value for a, row in chart.items() for b, value in row.items()):
        raise ValueError("Asymmetric P3 Reload arcana chart")

    schools = set(RELOAD_SKILL_ELEMENTS)
    profiles = set(RELOAD_INHERITANCE_IDS)
    inheritance = rules["inheritance"]
    if not isinstance(inheritance, dict) or set(inheritance) != profiles:
        raise ValueError("Invalid P3 Reload inheritance profiles")
    for mask in inheritance.values():
        if (not isinstance(mask, list)
                or any(not isinstance(school, str) or school not in schools for school in mask)
                or len(set(mask)) != len(mask)):
            raise ValueError("Invalid P3 Reload inheritance mask")

    donors = {name: set() for name in skill_names}
    used_profiles, used_arcs = set(), set()
    for entry in data["entities"]:
        if (entry["trait"] != "" or entry["bonus_traits"] != [] or entry["treasure"] is not False
                or type(entry["dlc"]) is not bool or type(entry["special"]) is not bool):
            raise ValueError("Unsupported P3 Reload Persona feature")
        if (not isinstance(entry["inherits"], str) or entry["inherits"] not in profiles
                or not isinstance(entry["arcana"], str) or entry["arcana"] not in arcs):
            raise ValueError("Invalid P3 Reload Persona profile")
        if (any(not isinstance(entry[field], str) for field in ("area", "floor", "condition"))
                or any(not 1 <= value <= 99 for value in entry["stats"])):
            raise ValueError("Invalid P3 Reload Persona data")
        used_profiles.add(entry["inherits"])
        used_arcs.add(entry["arcana"])
        for skill in entry["skills"]:
            donors[skill].add(entry["name"])
    if used_profiles != profiles or used_arcs != arcs:
        raise ValueError("Incomplete P3 Reload Persona profiles")

    for skill in data["skills"]:
        native = donors[skill["name"]]
        unique = skill["unique"]
        if (not isinstance(skill["element"], str) or skill["element"] not in schools
                or any(not isinstance(skill[field], str) for field in ("effect", "cost", "unique"))
                or type(skill["transferable"]) is not bool or not native
                or unique and (native != {unique} or skill["transferable"])):
            raise ValueError("Invalid P3 Reload ordinary skill")

    for special in data["specials"]:
        ingredients = special["ingredients"]
        if (not isinstance(ingredients, list)
                or not all(isinstance(name, str) for name in ingredients)
                or not 2 <= len(ingredients) <= 6):
            raise ValueError("Invalid P3 Reload special ingredient count")


# Metadata-less positional snapshots are a historical contract, never a fallback
# for another edition with coincidentally similar dimensions.
LEGACY_EDITION_IDS = frozenset({"p5", "p5r"})

GOLDEN_EDITION = "p4g"
GOLDEN_DEFAULT_PERSONA = "Izanagi"
GOLDEN_AFFINITY_ELEMENTS = ("phys", "fire", "ice", "electric", "wind", "light", "dark", "almighty")
# Raw uppercase S is a neutral-category coefficient of 50% on Light/Dark,
# not ordinary resistance or an absolute instant-kill probability.
GOLDEN_AFFINITY_CODES = {
    "-": "neutral", "wk": "weak", "rs": "resist", "nu": "null", "rp": "repel", "ab": "drain",
    "s50": "neutral_50",
}
GOLDEN_SKILL_ELEMENTS = (*GOLDEN_AFFINITY_ELEMENTS, "ailment", "healing", "support", "passive")
GOLDEN_FEATURES = {
    "traits": False, "treasures": False, "skill_cards": False, "heart_items": False,
    "theurgy": False, "fusion_forecast": False, "accidents": False,
}
GOLDEN_SOURCE_ONLY = ("skill_cards", "fusion_forecast", "accidents")
GOLDEN_INHERITANCE_SCOPE = "ordinary_native_donor"
GOLDEN_MAX_INGREDIENTS = 12
GOLDEN_ARCANA_ORDER = (
    "Fool", "Magician", "Priestess", "Empress", "Emperor", "Hierophant",
    "Lovers", "Chariot", "Justice", "Hermit", "Fortune", "Strength", "Hanged",
    "Death", "Temperance", "Devil", "Tower", "Star", "Moon", "Sun", "Judgement", "Aeon", "Jester",
)
GOLDEN_ARCANA = (*GOLDEN_ARCANA_ORDER, "World")
GOLDEN_INHERITANCE_IDS = (
    "phys", "fire", "ice", "elec", "wind", "light", "dark", "almighty", "ailment", "recovery", "support",
)


def validate_golden_metadata(
    metadata: object, *, entity_names: set[str] | None = None, source_ids: set[str] | None = None,
) -> dict:
    if not isinstance(metadata, dict) or set(metadata) != _METADATA_FIELDS | {"max_ingredients"}:
        raise ValueError("Invalid P4 Golden metadata fields")
    if (metadata["default_persona"] != GOLDEN_DEFAULT_PERSONA
            or entity_names is not None and GOLDEN_DEFAULT_PERSONA not in entity_names):
        raise ValueError("Invalid P4 Golden default Persona")
    if metadata["affinity_elements"] != list(GOLDEN_AFFINITY_ELEMENTS):
        raise ValueError("Invalid P4 Golden affinity order")
    if metadata["affinity_codes"] != GOLDEN_AFFINITY_CODES:
        raise ValueError("Invalid P4 Golden affinity codes")
    if metadata["skill_elements"] != list(GOLDEN_SKILL_ELEMENTS):
        raise ValueError("Invalid P4 Golden skill elements")
    features = metadata["features"]
    if (not isinstance(features, dict) or set(features) != set(GOLDEN_FEATURES)
            or any(value is not False for value in features.values())):
        raise ValueError("Invalid P4 Golden modeled features")
    if metadata["source_only"] != list(GOLDEN_SOURCE_ONLY):
        raise ValueError("Invalid P4 Golden source-only scope")
    if metadata["inheritance_scope"] != GOLDEN_INHERITANCE_SCOPE:
        raise ValueError("Invalid P4 Golden inheritance scope")
    if type(metadata["max_ingredients"]) is not int or metadata["max_ingredients"] != GOLDEN_MAX_INGREDIENTS:
        raise ValueError("Invalid P4 Golden ingredient capacity")
    source = metadata["source_id"]
    if (not isinstance(source, str) or not source
            or source_ids is not None and source not in source_ids):
        raise ValueError("Missing P4 Golden metadata source")
    return metadata


def _validate_golden_chart(chart: object, *, cells: int) -> None:
    arcs = set(GOLDEN_ARCANA_ORDER)
    if not isinstance(chart, dict) or set(chart) != arcs:
        raise ValueError("Invalid P4 Golden fusion chart")
    for arc, row in chart.items():
        if (not isinstance(row, dict) or not set(row) <= arcs or row.get(arc) != arc
                or any(not isinstance(value, str) or value not in arcs for value in row.values())):
            raise ValueError("Invalid P4 Golden fusion chart")
    if (sum(len(row) for row in chart.values()) != cells
            or any(chart[b].get(a) != value for a, row in chart.items() for b, value in row.items())):
        raise ValueError("Invalid P4 Golden fusion chart")


def validate_golden_content(data: dict, skill_names: set[str]) -> None:
    if set(data) != {"edition", "entities", "skills", "sources", "specials", "rules"}:
        raise ValueError("Unexpected P4 Golden snapshot fields")
    for key, fields in (("sources", _SOURCE_FIELDS), ("entities", _ENTITY_FIELDS),
                        ("skills", _SKILL_FIELDS), ("specials", _SPECIAL_FIELDS)):
        if any(set(row) != fields for row in data[key]):
            raise ValueError(f"Unexpected P4 Golden {key} fields")
    rules = data["rules"]
    if set(rules) != _RULE_FIELDS | {"triangle", "arcana_order"} or rules["treasure"] != {}:
        raise ValueError("Invalid P4 Golden rule fields")
    if rules["arcana_order"] != list(GOLDEN_ARCANA_ORDER):
        raise ValueError("Invalid P4 Golden arcana priority")
    # Nine prohibited unordered normal pairs; the separate triangle chart is full.
    _validate_golden_chart(rules["arcana"], cells=511)
    _validate_golden_chart(rules["triangle"], cells=529)

    schools = set(GOLDEN_SKILL_ELEMENTS)
    profiles = set(GOLDEN_INHERITANCE_IDS)
    inheritance = rules["inheritance"]
    if not isinstance(inheritance, dict) or set(inheritance) != profiles:
        raise ValueError("Invalid P4 Golden inheritance profiles")
    for mask in inheritance.values():
        if (not isinstance(mask, list)
                or any(not isinstance(school, str) or school not in schools for school in mask)
                or len(set(mask)) != len(mask)):
            raise ValueError("Invalid P4 Golden inheritance mask")

    world = [entry for entry in data["entities"] if entry["arcana"] == "World"]
    if len(world) != 1 or world[0]["name"] != "Izanagi-no-Okami" or world[0]["special"] is not True:
        raise ValueError("Invalid P4 Golden World Persona")
    donors = {name: set() for name in skill_names}
    used_profiles, used_arcs = set(), set()
    for entry in data["entities"]:
        if (entry["trait"] != "" or entry["bonus_traits"] != [] or entry["treasure"] is not False
                or entry["dlc"] is not False or type(entry["special"]) is not bool):
            raise ValueError("Unsupported P4 Golden Persona feature")
        if (not isinstance(entry["inherits"], str) or entry["inherits"] not in profiles
                or not isinstance(entry["arcana"], str) or entry["arcana"] not in GOLDEN_ARCANA):
            raise ValueError("Invalid P4 Golden Persona profile")
        if (any(not isinstance(entry[field], str) for field in ("area", "floor", "condition"))
                or any(not 1 <= value <= 99 for value in entry["stats"])):
            raise ValueError("Invalid P4 Golden Persona data")
        if any(code == "s50" and element not in {"light", "dark"}
               for element, code in zip(GOLDEN_AFFINITY_ELEMENTS, entry["elems"], strict=True)):
            raise ValueError("Invalid P4 Golden neutral coefficient position")
        used_profiles.add(entry["inherits"])
        used_arcs.add(entry["arcana"])
        for skill in entry["skills"]:
            donors[skill].add(entry["name"])
    if used_profiles != profiles or used_arcs != set(GOLDEN_ARCANA):
        raise ValueError("Incomplete P4 Golden Persona profiles")

    for skill in data["skills"]:
        native = donors[skill["name"]]
        unique = skill["unique"]
        if (not isinstance(skill["element"], str) or skill["element"] not in schools
                or any(not isinstance(skill[field], str) for field in ("effect", "cost", "unique"))
                or type(skill["transferable"]) is not bool or not native
                or unique and (native != {unique} or skill["transferable"])):
            raise ValueError("Invalid P4 Golden ordinary skill")

    for special in data["specials"]:
        ingredients = special["ingredients"]
        if (not isinstance(ingredients, list)
                or not all(isinstance(name, str) for name in ingredients)
                or not 2 <= len(ingredients) <= GOLDEN_MAX_INGREDIENTS):
            raise ValueError("Invalid P4 Golden special ingredient count")
        if special["result"] == "Izanagi-no-Okami" and len(ingredients) != GOLDEN_MAX_INGREDIENTS:
            raise ValueError("Invalid P4 Golden World special ingredient count")


# PS2 Persona 4 has its own source-verified dimensions. The shared affinity
# and inheritance vocabulary is attested by both editions' original config,
# while the chart, roster, unlocks and inheritance selection are not interchangeable.
P4_EDITION = "p4"
P4_DEFAULT_PERSONA = "Izanagi"
P4_AFFINITY_ELEMENTS = ("phys", "fire", "ice", "electric", "wind", "light", "dark", "almighty")
P4_AFFINITY_CODES = {
    "-": "neutral", "wk": "weak", "rs": "resist", "nu": "null", "rp": "repel", "ab": "drain",
    "s50": "neutral_50",
}
P4_SKILL_ELEMENTS = (*P4_AFFINITY_ELEMENTS, "ailment", "healing", "support", "passive")
P4_FEATURES = {
    "traits": False, "treasures": False, "skill_cards": False, "heart_items": False,
    "theurgy": False, "fusion_forecast": False, "accidents": False,
    "randomized_inheritance": False,
}
P4_SOURCE_ONLY = ("fusion_forecast", "accidents", "randomized_inheritance")
# Native donor eligibility, not a guaranteed or manually selectable inheritance
# outcome. The source-only feature above explicitly excludes random simulation.
P4_INHERITANCE_SCOPE = "ordinary_native_donor"
P4_MAX_INGREDIENTS = 12
P4_ARCANA_ORDER = (
    "Fool", "Magician", "Priestess", "Empress", "Emperor", "Hierophant",
    "Lovers", "Chariot", "Justice", "Hermit", "Fortune", "Strength", "Hanged",
    "Death", "Temperance", "Devil", "Tower", "Star", "Moon", "Sun", "Judgement",
)
P4_ARCANA = (*P4_ARCANA_ORDER, "World")
# Full pinned triangle chart is retained as source evidence; these disputed
# unordered cells are not actionable until independently resolved.
P4_UNVERIFIED_TRIANGLE = (("Emperor", "Tower"),)
P4_INHERITANCE_IDS = (
    "phys", "fire", "ice", "elec", "wind", "light", "dark", "almighty", "ailment", "recovery", "support",
)


def validate_p4_metadata(
    metadata: object, *, entity_names: set[str] | None = None, source_ids: set[str] | None = None,
) -> dict:
    if not isinstance(metadata, dict) or set(metadata) != _METADATA_FIELDS | {"max_ingredients"}:
        raise ValueError("Invalid P4 original metadata fields")
    if (metadata["default_persona"] != P4_DEFAULT_PERSONA
            or entity_names is not None and P4_DEFAULT_PERSONA not in entity_names):
        raise ValueError("Invalid P4 original default Persona")
    if metadata["affinity_elements"] != list(P4_AFFINITY_ELEMENTS):
        raise ValueError("Invalid P4 original affinity order")
    if metadata["affinity_codes"] != P4_AFFINITY_CODES:
        raise ValueError("Invalid P4 original affinity codes")
    if metadata["skill_elements"] != list(P4_SKILL_ELEMENTS):
        raise ValueError("Invalid P4 original skill elements")
    features = metadata["features"]
    if (not isinstance(features, dict) or set(features) != set(P4_FEATURES)
            or any(value is not False for value in features.values())):
        raise ValueError("Invalid P4 original modeled features")
    if metadata["source_only"] != list(P4_SOURCE_ONLY):
        raise ValueError("Invalid P4 original source-only scope")
    if metadata["inheritance_scope"] != P4_INHERITANCE_SCOPE:
        raise ValueError("Invalid P4 original inheritance scope")
    if type(metadata["max_ingredients"]) is not int or metadata["max_ingredients"] != P4_MAX_INGREDIENTS:
        raise ValueError("Invalid P4 original ingredient capacity")
    source = metadata["source_id"]
    if (not isinstance(source, str) or not source
            or source_ids is not None and source not in source_ids):
        raise ValueError("Missing P4 original metadata source")
    return metadata


def _validate_p4_chart(chart: object, *, cells: int) -> None:
    arcs = set(P4_ARCANA_ORDER)
    if not isinstance(chart, dict) or set(chart) != arcs:
        raise ValueError("Invalid P4 original fusion chart")
    for arc, row in chart.items():
        if (not isinstance(row, dict) or not set(row) <= arcs or row.get(arc) != arc
                or any(not isinstance(value, str) or value not in arcs for value in row.values())):
            raise ValueError("Invalid P4 original fusion chart")
    if (sum(len(row) for row in chart.values()) != cells
            or any(chart[b].get(a) != value for a, row in chart.items() for b, value in row.items())):
        raise ValueError("Invalid P4 original fusion chart")


def validate_p4_unverified_triangle(rules: object) -> None:
    if (not isinstance(rules, dict)
            or rules.get("unverified_triangle") != [list(pair) for pair in P4_UNVERIFIED_TRIANGLE]):
        raise ValueError("Invalid P4 original unverified triangle cells")


def validate_p4_content(data: dict, skill_names: set[str]) -> None:
    if set(data) != {"edition", "entities", "skills", "sources", "specials", "rules"}:
        raise ValueError("Unexpected P4 original snapshot fields")
    for key, fields in (("sources", _SOURCE_FIELDS), ("entities", _ENTITY_FIELDS),
                        ("skills", _SKILL_FIELDS), ("specials", _SPECIAL_FIELDS)):
        if any(set(row) != fields for row in data[key]):
            raise ValueError(f"Unexpected P4 original {key} fields")
    rules = data["rules"]
    if set(rules) != _RULE_FIELDS | {"triangle", "arcana_order", "unverified_triangle"} or rules["treasure"] != {}:
        raise ValueError("Invalid P4 original rule fields")
    validate_p4_unverified_triangle(rules)
    if rules["arcana_order"] != list(P4_ARCANA_ORDER):
        raise ValueError("Invalid P4 original arcana priority")
    # Nine prohibited unordered normal pairs; the separate 21-arc triangle chart is full.
    _validate_p4_chart(rules["arcana"], cells=423)
    _validate_p4_chart(rules["triangle"], cells=441)
    # Independent original recipe evidence resolves this formerly disputed
    # cell; do not silently restore the contradicted pinned value.
    if rules["triangle"]["Hermit"]["Hanged"] != "Strength":
        raise ValueError("Invalid P4 original adjudicated triangle cell")

    schools = set(P4_SKILL_ELEMENTS)
    profiles = set(P4_INHERITANCE_IDS)
    inheritance = rules["inheritance"]
    if not isinstance(inheritance, dict) or set(inheritance) != profiles:
        raise ValueError("Invalid P4 original inheritance profiles")
    for mask in inheritance.values():
        if (not isinstance(mask, list)
                or any(not isinstance(school, str) or school not in schools for school in mask)
                or len(set(mask)) != len(mask)):
            raise ValueError("Invalid P4 original inheritance mask")

    world = [entry for entry in data["entities"] if entry["arcana"] == "World"]
    if len(world) != 1 or world[0]["name"] != "Izanagi-no-Okami" or world[0]["special"] is not True:
        raise ValueError("Invalid P4 original World Persona")
    donors = {name: set() for name in skill_names}
    used_profiles, used_arcs = set(), set()
    for entry in data["entities"]:
        if (entry["trait"] != "" or entry["bonus_traits"] != [] or entry["treasure"] is not False
                or entry["dlc"] is not False or type(entry["special"]) is not bool):
            raise ValueError("Unsupported P4 original Persona feature")
        if (not isinstance(entry["inherits"], str) or entry["inherits"] not in profiles
                or not isinstance(entry["arcana"], str) or entry["arcana"] not in P4_ARCANA):
            raise ValueError("Invalid P4 original Persona profile")
        if (any(not isinstance(entry[field], str) for field in ("area", "floor", "condition"))
                or any(not 1 <= value <= 99 for value in entry["stats"])):
            raise ValueError("Invalid P4 original Persona data")
        if any(code == "s50" and element not in {"light", "dark"}
               for element, code in zip(P4_AFFINITY_ELEMENTS, entry["elems"], strict=True)):
            raise ValueError("Invalid P4 original neutral coefficient position")
        used_profiles.add(entry["inherits"])
        used_arcs.add(entry["arcana"])
        for skill in entry["skills"]:
            donors[skill].add(entry["name"])
    if used_profiles != profiles or used_arcs != set(P4_ARCANA):
        raise ValueError("Incomplete P4 original Persona profiles")

    for skill in data["skills"]:
        native = donors[skill["name"]]
        unique = skill["unique"]
        if (not isinstance(skill["element"], str) or skill["element"] not in schools
                or any(not isinstance(skill[field], str) for field in ("effect", "cost", "unique"))
                or type(skill["transferable"]) is not bool or not native
                or unique and (native != {unique} or skill["transferable"])):
            raise ValueError("Invalid P4 original ordinary skill")

    for special in data["specials"]:
        ingredients = special["ingredients"]
        if (not isinstance(ingredients, list)
                or not all(isinstance(name, str) for name in ingredients)
                or not 2 <= len(ingredients) <= P4_MAX_INGREDIENTS):
            raise ValueError("Invalid P4 original special ingredient count")
        if special["result"] == "Izanagi-no-Okami" and len(ingredients) != P4_MAX_INGREDIENTS:
            raise ValueError("Invalid P4 original World special ingredient count")
        if "Izanagi-no-Okami" in ingredients:
            raise ValueError("P4 original World Persona cannot be a fusion ingredient")


# Original Persona 3 PS2 has an independent 21-Arcana dual/triangle profile.
# Its common affinity vocabulary does not make Reload charts/masks reusable.
P3_EDITION = "p3"
P3_DEFAULT_PERSONA = "Orpheus"
P3_AFFINITY_ELEMENTS = (
    "slash", "strike", "pierce", "fire", "ice", "electric", "wind", "light", "dark", "almighty",
)
P3_AFFINITY_CODES = {
    "-": "neutral", "wk": "weak", "rs": "resist", "nu": "null", "rp": "repel", "ab": "drain",
}
# Trafuri is a genuine ordinary native skill in the old special school;
# separately modeled fusion spells are not skills in ordinary loadout slots.
P3_SKILL_ELEMENTS = (*P3_AFFINITY_ELEMENTS, "ailment", "healing", "support", "passive", "special")
P3_FEATURES = {
    "traits": False, "treasures": False, "skill_cards": False, "heart_items": False,
    "theurgy": False, "fusion_forecast": False, "accidents": False,
    "randomized_inheritance": False, "fusion_spells": False,
}
P3_SOURCE_ONLY = ("heart_items", "accidents", "randomized_inheritance", "fusion_spells")
P3_INHERITANCE_SCOPE = "ordinary_native_donor"
P3_MAX_INGREDIENTS = 6
P3_ARCANA_ORDER = (
    "Fool", "Magician", "Priestess", "Empress", "Emperor", "Hierophant",
    "Lovers", "Chariot", "Justice", "Hermit", "Fortune", "Strength", "Hanged",
    "Death", "Temperance", "Devil", "Tower", "Star", "Moon", "Sun", "Judgement",
)
P3_INHERITANCE_IDS = (
    "slash", "strike", "pierce", "fire", "ice", "elec", "wind", "light", "dark",
    "lidark", "ailment", "recovery", "all",
)
# Source-selected nonzero ordinary schools (first 13 original ratio columns),
# plus passive. Recovery/Dark is blocked conservatively due conflicting
# original-era evidence; special-school Trafuri is native-only.
P3_INHERITANCE_MASKS = {
    "slash": ["slash", "strike", "pierce", "almighty", "healing", "support", "passive"],
    "strike": ["slash", "strike", "pierce", "almighty", "healing", "support", "passive"],
    "pierce": ["slash", "strike", "pierce", "almighty", "healing", "support", "passive"],
    "fire": ["slash", "strike", "pierce", "fire", "light", "dark", "almighty", "ailment", "healing", "support", "passive"],
    "ice": ["slash", "strike", "pierce", "ice", "light", "dark", "almighty", "ailment", "healing", "support", "passive"],
    "elec": ["slash", "strike", "pierce", "electric", "light", "dark", "almighty", "ailment", "healing", "support", "passive"],
    "wind": ["slash", "strike", "pierce", "wind", "light", "dark", "almighty", "ailment", "healing", "support", "passive"],
    "light": ["fire", "ice", "electric", "wind", "light", "almighty", "healing", "support", "passive"],
    "dark": ["slash", "strike", "pierce", "fire", "ice", "electric", "wind", "dark", "almighty", "ailment", "passive"],
    "lidark": ["fire", "ice", "electric", "wind", "light", "dark", "almighty", "ailment", "healing", "support", "passive"],
    "ailment": ["fire", "ice", "electric", "wind", "dark", "almighty", "ailment", "support", "passive"],
    "recovery": ["fire", "ice", "electric", "wind", "light", "almighty", "ailment", "healing", "support", "passive"],
    "all": ["slash", "strike", "pierce", "fire", "ice", "electric", "wind", "light", "dark", "almighty",
            "ailment", "healing", "support", "passive"],
}
P3_UNVERIFIED_BOUNDARIES = ("mixed_triangle_top_operand",)
P3_BEELZEBUB_INGREDIENTS = frozenset({"Lilim", "Vetala", "Incubus", "Succubus", "Lilith", "Abaddon"})


def validate_p3_metadata(
    metadata: object, *, entity_names: set[str] | None = None, source_ids: set[str] | None = None,
) -> dict:
    if not isinstance(metadata, dict) or set(metadata) != _METADATA_FIELDS | {"max_ingredients"}:
        raise ValueError("Invalid P3 original metadata fields")
    if (metadata["default_persona"] != P3_DEFAULT_PERSONA
            or entity_names is not None and P3_DEFAULT_PERSONA not in entity_names):
        raise ValueError("Invalid P3 original default Persona")
    if metadata["affinity_elements"] != list(P3_AFFINITY_ELEMENTS):
        raise ValueError("Invalid P3 original affinity order")
    if metadata["affinity_codes"] != P3_AFFINITY_CODES:
        raise ValueError("Invalid P3 original affinity codes")
    if metadata["skill_elements"] != list(P3_SKILL_ELEMENTS):
        raise ValueError("Invalid P3 original skill elements")
    features = metadata["features"]
    if (not isinstance(features, dict) or set(features) != set(P3_FEATURES)
            or any(value is not False for value in features.values())):
        raise ValueError("Invalid P3 original modeled features")
    if metadata["source_only"] != list(P3_SOURCE_ONLY):
        raise ValueError("Invalid P3 original source-only scope")
    if metadata["inheritance_scope"] != P3_INHERITANCE_SCOPE:
        raise ValueError("Invalid P3 original inheritance scope")
    if type(metadata["max_ingredients"]) is not int or metadata["max_ingredients"] != P3_MAX_INGREDIENTS:
        raise ValueError("Invalid P3 original ingredient capacity")
    source = metadata["source_id"]
    if (not isinstance(source, str) or not source
            or source_ids is not None and source not in source_ids):
        raise ValueError("Missing P3 original metadata source")
    return metadata


def _validate_p3_chart(chart: object, *, cells: int) -> None:
    arcs = set(P3_ARCANA_ORDER)
    if not isinstance(chart, dict) or set(chart) != arcs:
        raise ValueError("Invalid P3 original fusion chart")
    for arc, row in chart.items():
        if (not isinstance(row, dict) or not set(row) <= arcs or row.get(arc) != arc
                or any(not isinstance(value, str) or value not in arcs for value in row.values())):
            raise ValueError("Invalid P3 original fusion chart")
    if (sum(len(row) for row in chart.values()) != cells
            or any(chart[b].get(a) != value for a, row in chart.items() for b, value in row.items())):
        raise ValueError("Invalid P3 original fusion chart")


def validate_p3_runtime_rules(rules: object) -> None:
    if (not isinstance(rules, dict)
            or rules.get("unverified_boundaries") != list(P3_UNVERIFIED_BOUNDARIES)):
        raise ValueError("Invalid P3 original unverified boundaries")
    if rules.get("inheritance") != P3_INHERITANCE_MASKS:
        raise ValueError("Invalid P3 original selected inheritance masks")
    triangle = rules.get("triangle")
    if (not isinstance(triangle, dict)
            or not isinstance(triangle.get("Tower"), dict) or not isinstance(triangle.get("Sun"), dict)
            or triangle["Tower"].get("Sun") != "Moon" or triangle["Sun"].get("Tower") != "Moon"):
        raise ValueError("Invalid P3 original adjudicated triangle cell")


def validate_p3_content(data: dict, skill_names: set[str]) -> None:
    if set(data) != {"edition", "entities", "skills", "sources", "specials", "rules"}:
        raise ValueError("Unexpected P3 original snapshot fields")
    for key, fields in (("sources", _SOURCE_FIELDS), ("entities", _ENTITY_FIELDS),
                        ("skills", _SKILL_FIELDS), ("specials", _SPECIAL_FIELDS)):
        if any(set(row) != fields for row in data[key]):
            raise ValueError(f"Unexpected P3 original {key} fields")
    rules = data["rules"]
    if set(rules) != _RULE_FIELDS | {"triangle", "arcana_order", "unverified_boundaries"} or rules["treasure"] != {}:
        raise ValueError("Invalid P3 original rule fields")
    validate_p3_runtime_rules(rules)
    if rules["arcana_order"] != list(P3_ARCANA_ORDER):
        raise ValueError("Invalid P3 original arcana priority")
    _validate_p3_chart(rules["arcana"], cells=357)
    _validate_p3_chart(rules["triangle"], cells=441)

    schools = set(P3_SKILL_ELEMENTS)
    profiles = set(P3_INHERITANCE_IDS)
    inheritance = rules["inheritance"]
    if not isinstance(inheritance, dict) or set(inheritance) != profiles:
        raise ValueError("Invalid P3 original inheritance profiles")
    for mask in inheritance.values():
        if (not isinstance(mask, list)
                or any(not isinstance(school, str) or school not in schools for school in mask)
                or len(set(mask)) != len(mask)):
            raise ValueError("Invalid P3 original inheritance mask")

    donors = {name: set() for name in skill_names}
    used_profiles, used_arcs = set(), set()
    for entry in data["entities"]:
        if (entry["trait"] != "" or entry["bonus_traits"] != [] or entry["treasure"] is not False
                or entry["dlc"] is not False or type(entry["special"]) is not bool):
            raise ValueError("Unsupported P3 original Persona feature")
        if (not isinstance(entry["inherits"], str) or entry["inherits"] not in profiles
                or not isinstance(entry["arcana"], str) or entry["arcana"] not in P3_ARCANA_ORDER):
            raise ValueError("Invalid P3 original Persona profile")
        if (any(not isinstance(entry[field], str) for field in ("area", "floor", "condition"))
                or any(not 1 <= value <= 99 for value in entry["stats"])):
            raise ValueError("Invalid P3 original Persona data")
        used_profiles.add(entry["inherits"])
        used_arcs.add(entry["arcana"])
        for skill in entry["skills"]:
            donors[skill].add(entry["name"])
    if used_profiles != profiles or used_arcs != set(P3_ARCANA_ORDER):
        raise ValueError("Incomplete P3 original Persona profiles")

    for skill in data["skills"]:
        native = donors[skill["name"]]
        unique = skill["unique"]
        if (not isinstance(skill["element"], str) or skill["element"] not in schools
                or skill["element"] == "special" and skill["name"] != "Trafuri"
                or any(not isinstance(skill[field], str) for field in ("effect", "cost", "unique"))
                or type(skill["transferable"]) is not bool or not native
                or unique != ""
                or (skill["name"] == "Trafuri" and (skill["element"] != "special" or skill["transferable"]))
                or (skill["name"] != "Trafuri" and not skill["transferable"])):
            raise ValueError("Invalid P3 original ordinary skill")

    for special in data["specials"]:
        ingredients = special["ingredients"]
        if (not isinstance(ingredients, list)
                or not all(isinstance(name, str) for name in ingredients)
                or not 2 <= len(ingredients) <= P3_MAX_INGREDIENTS):
            raise ValueError("Invalid P3 original special ingredient count")
        if special["result"] == "Beelzebub" and frozenset(ingredients) != P3_BEELZEBUB_INGREDIENTS:
            raise ValueError("Invalid P3 original Beelzebub special ingredients")


# FES Journey and Portable share only source-confirmed schema vocabulary.
# Exact edition keys do not allow Answer/Aigis, alternate protagonist data,
# or fallback to Reload/original P3.
P3_FES_EDITION = "p3-fes"
P3_PORTABLE_EDITION = "p3p"
P3_LEGACY_ARCANA_ORDER = (*P3_ARCANA_ORDER, "Aeon")
P3_LEGACY_FEATURES = {**P3_FEATURES, "weapon_fusion": False}
P3_FES_SOURCE_ONLY = ("heart_items", "accidents", "randomized_inheritance", "fusion_spells", "weapon_fusion")
P3_PORTABLE_SOURCE_ONLY = (*P3_FES_SOURCE_ONLY, "skill_cards")
P3_LEGACY_ORDINARY_SPECIALS = ("Orpheus Telos",)
_P3_VARIANT_METADATA = {
    P3_FES_EDITION: ("P3 FES Journey", "p3-fes-metadata", P3_FES_SOURCE_ONLY),
    P3_PORTABLE_EDITION: ("P3 Portable", "p3p-metadata", P3_PORTABLE_SOURCE_ONLY),
}


def _validate_ps2_p3_variant_metadata(
    edition: str, metadata: object, *,
    entity_names: set[str] | None = None, source_ids: set[str] | None = None,
) -> dict:
    label, source_id, source_only = _P3_VARIANT_METADATA[edition]
    if not isinstance(metadata, dict) or set(metadata) != _METADATA_FIELDS | {"max_ingredients"}:
        raise ValueError(f"Invalid {label} metadata fields")
    if (metadata["default_persona"] != P3_DEFAULT_PERSONA
            or entity_names is not None and P3_DEFAULT_PERSONA not in entity_names):
        raise ValueError(f"Invalid {label} default Persona")
    if metadata["affinity_elements"] != list(P3_AFFINITY_ELEMENTS):
        raise ValueError(f"Invalid {label} affinity order")
    if metadata["affinity_codes"] != P3_AFFINITY_CODES:
        raise ValueError(f"Invalid {label} affinity codes")
    if metadata["skill_elements"] != list(P3_SKILL_ELEMENTS):
        raise ValueError(f"Invalid {label} skill elements")
    features = metadata["features"]
    if (not isinstance(features, dict) or set(features) != set(P3_LEGACY_FEATURES)
            or any(value is not False for value in features.values())):
        raise ValueError(f"Invalid {label} modeled features")
    if metadata["source_only"] != list(source_only):
        raise ValueError(f"Invalid {label} source-only scope")
    if metadata["inheritance_scope"] != P3_INHERITANCE_SCOPE:
        raise ValueError(f"Invalid {label} inheritance scope")
    if type(metadata["max_ingredients"]) is not int or metadata["max_ingredients"] != P3_MAX_INGREDIENTS:
        raise ValueError(f"Invalid {label} ingredient capacity")
    source = metadata["source_id"]
    if source != source_id or source_ids is not None and source not in source_ids:
        raise ValueError(f"Missing {label} metadata source")
    return metadata


def validate_fes_metadata(metadata: object, *, entity_names: set[str] | None = None,
                          source_ids: set[str] | None = None) -> dict:
    return _validate_ps2_p3_variant_metadata(P3_FES_EDITION, metadata,
                                             entity_names=entity_names, source_ids=source_ids)


def validate_portable_metadata(metadata: object, *, entity_names: set[str] | None = None,
                               source_ids: set[str] | None = None) -> dict:
    return _validate_ps2_p3_variant_metadata(P3_PORTABLE_EDITION, metadata,
                                             entity_names=entity_names, source_ids=source_ids)


# Both independently confirmed source guides agree with the selected 13
# masks, including Recovery/Dark excluded and no ordinary Special transfer.
P3_LEGACY_INHERITANCE_MASKS = {profile: list(mask) for profile, mask in P3_INHERITANCE_MASKS.items()}
P3_LEGACY_UNVERIFIED_TRIANGLE = (("Emperor", "Fool"), ("Fool", "Justice"), ("Fool", "Temperance"))
P3_LEGACY_UNVERIFIED_BOUNDARIES = ("mixed_triangle_top_operand",)
P3_LEGACY_TELOS_INGREDIENTS = frozenset({"Asura", "Thanatos", "Messiah", "Chi You", "Metatron", "Helel"})
P3_LEGACY_SPECIAL_ARITIES = (2, 2, 3, *([4] * 8), *([5] * 5), *([6] * 5))
_P3_VARIANT_COUNTS = {
    P3_FES_EDITION: (169, 255, 1022),
    P3_PORTABLE_EDITION: (173, 251, 1050),
}
_P3_VARIANT_NONTRANSFERABLE = {
    P3_FES_EDITION: frozenset({"Maralagidyne", "Vorpal Blade", "Weary Thrust", "Trafuri"}),
    P3_PORTABLE_EDITION: frozenset({"Black Viper", "Die for Me!", "Heaven's Blade", "Magic Skill Up",
                                   "Maralagidyne", "Weapons Master", "Weary Thrust", "Trafuri"}),
}
_P3_VARIANT_UNIQUE = {
    P3_FES_EDITION: {"Maralagidyne": "Mara"},
    P3_PORTABLE_EDITION: {"Black Viper": "Satan", "Die for Me!": "Alice", "Heaven's Blade": "Michael",
                          "Magic Skill Up": "Messiah", "Maralagidyne": "Mara"},
}
# The first three pinned values are retained as source evidence only, never
# actionable in either orientation; the remaining source-backed cells are
# adjudicated outputs in both independent edition charts.
_P3_VARIANT_SELECTED_TRIANGLE = {
    P3_FES_EDITION: (
        ("Emperor", "Fool", "Chariot"), ("Fool", "Justice", "Magician"),
        ("Fool", "Temperance", "Strength"), ("Chariot", "Hierophant", "Sun"),
        ("Magician", "Star", "Empress"), ("Empress", "Judgement", "Devil"),
    ),
    P3_PORTABLE_EDITION: (
        ("Emperor", "Fool", "Chariot"), ("Fool", "Justice", "Magician"),
        ("Fool", "Temperance", "Strength"), ("Chariot", "Hierophant", "Sun"),
        ("Magician", "Star", "Empress"), ("Empress", "Judgement", "Devil"),
    ),
}


def _validate_ps2_p3_variant_chart(chart: object, *, cells: int, label: str) -> None:
    arcs = set(P3_LEGACY_ARCANA_ORDER)
    if not isinstance(chart, dict) or set(chart) != arcs:
        raise ValueError(f"Invalid {label} fusion chart")
    for arc, row in chart.items():
        if (not isinstance(row, dict) or not set(row) <= arcs or row.get(arc) != arc
                or any(not isinstance(value, str) or value not in arcs for value in row.values())):
            raise ValueError(f"Invalid {label} fusion chart")
    if (sum(len(row) for row in chart.values()) != cells
            or any(chart[b].get(a) != value for a, row in chart.items() for b, value in row.items())):
        raise ValueError(f"Invalid {label} fusion chart")


def _validate_ps2_p3_variant_runtime(edition: str, rules: object) -> None:
    label = _P3_VARIANT_METADATA[edition][0]
    if (not isinstance(rules, dict)
            or rules.get("unverified_boundaries") != list(P3_LEGACY_UNVERIFIED_BOUNDARIES)):
        raise ValueError(f"Invalid {label} unverified boundaries")
    if rules.get("unverified_triangle") != [list(pair) for pair in P3_LEGACY_UNVERIFIED_TRIANGLE]:
        raise ValueError(f"Invalid {label} unverified triangle cells")
    if rules.get("ordinary_specials") != list(P3_LEGACY_ORDINARY_SPECIALS):
        raise ValueError(f"Invalid {label} ordinary special marker")
    if rules.get("inheritance") != P3_LEGACY_INHERITANCE_MASKS:
        raise ValueError(f"Invalid {label} selected inheritance masks")
    triangle = rules.get("triangle")
    if not isinstance(triangle, dict):
        raise ValueError(f"Invalid {label} selected triangle cells")
    for a, b, result in _P3_VARIANT_SELECTED_TRIANGLE[edition]:
        if (not isinstance(triangle.get(a), dict) or not isinstance(triangle.get(b), dict)
                or triangle[a].get(b) != result or triangle[b].get(a) != result):
            raise ValueError(f"Invalid {label} selected triangle cells")


def _validate_ps2_p3_variant_content(edition: str, data: dict, skill_names: set[str]) -> None:
    label = _P3_VARIANT_METADATA[edition][0]
    if set(data) != {"edition", "entities", "skills", "sources", "specials", "rules"}:
        raise ValueError(f"Unexpected {label} snapshot fields")
    for key, fields in (("sources", _SOURCE_FIELDS), ("entities", _ENTITY_FIELDS),
                        ("skills", _SKILL_FIELDS), ("specials", _SPECIAL_FIELDS)):
        if any(set(row) != fields for row in data[key]):
            raise ValueError(f"Unexpected {label} {key} fields")
    rules = data["rules"]
    if (set(rules) != _RULE_FIELDS | {"triangle", "arcana_order", "unverified_triangle",
                                      "unverified_boundaries", "ordinary_specials"}
            or rules["treasure"] != {}):
        raise ValueError(f"Invalid {label} rule fields")
    _validate_ps2_p3_variant_runtime(edition, rules)
    if rules["arcana_order"] != list(P3_LEGACY_ARCANA_ORDER):
        raise ValueError(f"Invalid {label} arcana priority")
    _validate_ps2_p3_variant_chart(rules["arcana"], cells=388, label=label)
    _validate_ps2_p3_variant_chart(rules["triangle"], cells=484, label=label)

    expected_counts = _P3_VARIANT_COUNTS[edition]
    if (len(data["entities"]), len(data["skills"]), sum(len(row["skills"]) for row in data["entities"])) != expected_counts:
        raise ValueError(f"Invalid {label} roster or learned skill count")
    schools = set(P3_SKILL_ELEMENTS)
    profiles = set(P3_INHERITANCE_IDS)
    donors = {name: set() for name in skill_names}
    used_profiles, used_arcs = set(), set()
    for entry in data["entities"]:
        if (entry["trait"] != "" or entry["bonus_traits"] != [] or entry["treasure"] is not False
                or entry["dlc"] is not False or type(entry["special"]) is not bool):
            raise ValueError(f"Unsupported {label} Persona feature")
        if (not isinstance(entry["inherits"], str) or entry["inherits"] not in profiles
                or not isinstance(entry["arcana"], str) or entry["arcana"] not in P3_LEGACY_ARCANA_ORDER):
            raise ValueError(f"Invalid {label} Persona profile")
        if (any(not isinstance(entry[field], str) for field in ("area", "floor", "condition"))
                or any(not 1 <= value <= 99 for value in entry["stats"])):
            raise ValueError(f"Invalid {label} Persona data")
        used_profiles.add(entry["inherits"])
        used_arcs.add(entry["arcana"])
        for skill in entry["skills"]:
            donors[skill].add(entry["name"])
    if used_profiles != profiles or used_arcs != set(P3_LEGACY_ARCANA_ORDER):
        raise ValueError(f"Incomplete {label} Persona profiles")

    telos = next((entry for entry in data["entities"] if entry["name"] == "Orpheus Telos"), None)
    if (telos is None or telos["special"] is not True or telos["level"] != 90
            or telos["skills"] != {"Victory Cry": 97}):
        raise ValueError(f"Invalid {label} Orpheus Telos profile")
    for skill in data["skills"]:
        name = skill["name"]
        native, unique = donors[name], skill["unique"]
        expected_unique = _P3_VARIANT_UNIQUE[edition].get(name, "")
        if (not isinstance(skill["element"], str) or skill["element"] not in schools
                or (skill["element"] == "special") != (name == "Trafuri")
                or any(not isinstance(skill[field], str) for field in ("effect", "cost", "unique"))
                or not native or skill["transferable"] is not (name not in _P3_VARIANT_NONTRANSFERABLE[edition])
                or unique != expected_unique or unique and native != {unique}):
            raise ValueError(f"Invalid {label} ordinary skill")

    arities = []
    for special in data["specials"]:
        ingredients = special["ingredients"]
        if (not isinstance(ingredients, list)
                or not all(isinstance(name, str) for name in ingredients)
                or not 2 <= len(ingredients) <= P3_MAX_INGREDIENTS):
            raise ValueError(f"Invalid {label} special ingredient count")
        arities.append(len(ingredients))
        if special["result"] == "Orpheus Telos" and frozenset(ingredients) != P3_LEGACY_TELOS_INGREDIENTS:
            raise ValueError(f"Invalid {label} Orpheus Telos fixed ingredients")
    if tuple(sorted(arities)) != P3_LEGACY_SPECIAL_ARITIES:
        raise ValueError(f"Invalid {label} special arity distribution")


def validate_fes_runtime_rules(rules: object) -> None:
    _validate_ps2_p3_variant_runtime(P3_FES_EDITION, rules)


def validate_portable_runtime_rules(rules: object) -> None:
    _validate_ps2_p3_variant_runtime(P3_PORTABLE_EDITION, rules)


def validate_fes_content(data: dict, skill_names: set[str]) -> None:
    _validate_ps2_p3_variant_content(P3_FES_EDITION, data, skill_names)


def validate_portable_content(data: dict, skill_names: set[str]) -> None:
    _validate_ps2_p3_variant_content(P3_PORTABLE_EDITION, data, skill_names)


# Explicit dispatch is required for every nonlegacy edition. Registering an
# arbitrary adapter cannot silently inherit another game's positional schema.
_METADATA_VALIDATORS = {
    RELOAD_EDITION: validate_reload_metadata,
    GOLDEN_EDITION: validate_golden_metadata,
    P4_EDITION: validate_p4_metadata,
    P3_EDITION: validate_p3_metadata,
    P3_FES_EDITION: validate_fes_metadata,
    P3_PORTABLE_EDITION: validate_portable_metadata,
    "p2-is": validate_is_metadata,
    "p2-ep": validate_ep_metadata,
    "p1-ps1": validate_ps1_metadata,
    "p1-psp": validate_psp_metadata,
    "p5s": validate_strikers_metadata,
    "smt3": validate_smt3_metadata,
    "smt4": validate_smt4_metadata,
    "smt4a": validate_smt4a_metadata,
    "smt5": validate_smt5_metadata,
    "smt5v": validate_smt5v_metadata,
}
_CONTENT_VALIDATORS = {
    RELOAD_EDITION: validate_reload_content,
    GOLDEN_EDITION: validate_golden_content,
    P4_EDITION: validate_p4_content,
    P3_EDITION: validate_p3_content,
    P3_FES_EDITION: validate_fes_content,
    P3_PORTABLE_EDITION: validate_portable_content,
    "p2-is": validate_is_content,
    "p2-ep": validate_ep_content,
    "p1-ps1": validate_ps1_content,
    "p1-psp": validate_psp_content,
    "p5s": validate_strikers_content,
    "smt3": validate_smt3_content,
    "smt4": validate_smt4_content,
    "smt4a": validate_smt4a_content,
    "smt5": validate_smt5_content,
    "smt5v": validate_smt5v_content,
}


_RUNTIME_RULE_VALIDATORS = {
    P4_EDITION: validate_p4_unverified_triangle,
    P3_EDITION: validate_p3_runtime_rules,
    P3_FES_EDITION: validate_fes_runtime_rules,
    P3_PORTABLE_EDITION: validate_portable_runtime_rules,
    "p2-is": validate_is_runtime_rules,
    "p2-ep": validate_ep_runtime_rules,
    "p1-ps1": validate_ps1_runtime_rules,
    "p1-psp": validate_psp_runtime_rules,
    "p5s": validate_strikers_runtime_rules,
    "smt3": validate_smt3_runtime_rules,
    "smt4": validate_smt4_runtime_rules,
    "smt4a": validate_smt4a_runtime_rules,
    "smt5": validate_smt5_runtime_rules,
    "smt5v": validate_smt5v_runtime_rules,
}


def validate_edition_runtime_rules(edition: str, rules: object) -> None:
    """Check lightweight edition-specific safety markers without loading a graph."""
    validator = _RUNTIME_RULE_VALIDATORS.get(edition)
    if validator is not None:
        validator(rules)


def has_edition_profile(edition: str) -> bool:
    return edition in LEGACY_EDITION_IDS or (
        edition in _METADATA_VALIDATORS and edition in _CONTENT_VALIDATORS
    )


def validate_edition_metadata(
    edition: str, metadata: object, *, entity_names: set[str] | None = None,
    source_ids: set[str] | None = None,
) -> dict:
    validator = _METADATA_VALIDATORS.get(edition)
    if validator is None:
        raise ValueError(f"No metadata profile for edition {edition}")
    return validator(metadata, entity_names=entity_names, source_ids=source_ids)


def validate_edition_content(edition: str, data: dict, skill_names: set[str]) -> None:
    validator = _CONTENT_VALIDATORS.get(edition)
    if validator is None:
        raise ValueError(f"No metadata profile for edition {edition}")
    validator(data, skill_names)
