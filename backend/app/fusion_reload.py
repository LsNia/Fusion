"""Persona 3 Reload (The Journey), all 21 Persona DLC and all unlocks.

This adapter uses Reload's own chart, rank pools and special recipes. It
never consults P5/P5R rules or Episode Aigis data. Sources:
* Pinned aqiu revision 3f1444fe8760c78ffe58a7c94e60a6a46bf5ef33:
  p3r/compendium.module.ts, pq2/models/per-fusion-chart.ts,
  compendium/fusions/smt-nonelem-fusions.ts (ascending with saturation),
  compendium/fusions/per-nonelem-fusions.ts (descending same Arcana).
* https://www.powerpyx.com/persona-3-reload-full-persona-compendium-guide/
  gives independent original Reload recipes, including overflow and
  same-Arcana cases which distinguish a speculative rank-index rule.
* https://www.gameludens.com/p3re/4171/ (base levels, DLC effects and examples)
* https://w.atwiki.jp/wiki10_persona3/pages/424.html (Reload-only chart)
* https://w.atwiki.jp/wiki10_persona3/pages/450.html (inheritance scope)

Source-supported policy, not hardware confirmation. In particular, the
Gameludens rank-index hypothesis is not used: its own calculator and
PowerPyx's Garuda + Helel example support level descent instead.
No free-form triple fusion, treasure shifts, fusion accidents, current-level
changes, Episode Aigis mechanics or acquisition/unlock simulation. Skill
eligibility covers naturally learned skills and potential ordinary fusion
inheritance from known native donors, not actual ingredient skill slot
allocation, skill mutation, cards, Heart items or Theurgy.
"""
from collections import defaultdict
from itertools import combinations

from .fusion import Plan, PlanMode, Recipe, optimize_plan


P3R_ARCANA = frozenset({
    "Fool", "Magician", "Priestess", "Empress", "Emperor", "Hierophant",
    "Lovers", "Chariot", "Justice", "Hermit", "Fortune", "Strength",
    "Hanged", "Death", "Temperance", "Devil", "Tower", "Star", "Moon",
    "Sun", "Judgement", "Aeon",
})
P3R_AFFINITIES = (
    "slash", "strike", "pierce", "fire", "ice", "electric", "wind",
    "light", "dark", "almighty",
)
# The raw source's twelve-bit inheritance mask order (passive and almighty
# are outside that bitset). IDs are opaque school identifiers, not a
# guess from the name of the school or the Persona's defensive affinities.
P3R_INHERIT_ELEMENTS = P3R_AFFINITIES[:-1] + ("ailment", "healing", "support")
P3R_SKILL_ELEMENTS = frozenset(P3R_AFFINITIES + ("ailment", "healing", "support", "passive"))
P3R_INHERIT_MASKS = {
    "strikeA": "011111111111", "pierceA": "101111111111", "slashA": "110111111111",
    "iceA": "111011111111", "fireA": "111101111111", "windA": "111110111111",
    "elecA": "111111011111", "darkA": "111111101101", "lightA": "111111110011",
    "iceD": "111011101101", "fireD": "111101101101", "windD": "111110101101",
    "elecD": "111111001101", "iceL": "111011110011", "fireL": "111101110011",
    "windL": "111110110011", "elecL": "111111010011", "strikeB": "111000011111",
    "pierceB": "111111100001", "fireB": "111100000011", "iceB": "111010000011",
    "elecB": "111001000011", "windB": "111000100011", "lightB": "111000010011",
    "slashB": "111000000001", "lidarkA": "000111111111", "ailment": "000111101101",
    "recovery": "000111110011", "almighty": "111111111111",
}
P3R_INHERITANCE = {
    school: frozenset({"almighty", "passive", *(element for element, bit in
                 zip(P3R_INHERIT_ELEMENTS, mask) if bit == "1")})
    for school, mask in P3R_INHERIT_MASKS.items()
}


def _normal_result(a: dict, b: dict, ranks: dict[str, list[dict]],
                   chart: dict[str, dict[str, str]]) -> dict | None:
    """Reload ordinary dyad result over a supplied, sorted edition rank pool.

    This pure rule also lets tests compare published non-DLC recipes with a
    filtered reference pool. The public adapter is all-DLC only.
    """
    cutoff = (a["level"] + b["level"]) // 2 + 1
    arcana_a, arcana_b = a["arcana"], b["arcana"]
    if arcana_a == arcana_b:
        names = {a["name"], b["name"]}
        return next((row for row in reversed(ranks.get(arcana_a, []))
                     if row["level"] <= cutoff and row["name"] not in names), None)
    eligible = ranks.get(chart.get(arcana_a, {}).get(arcana_b), [])
    # Strictly above the arithmetic mean, inclusive of floor(mean)+1.
    # If all eligible ranks are lower, the highest one is returned, as in
    # the ten independent PowerPyx overflow examples (not a P5 fallback).
    return next((row for row in eligible if row["level"] >= cutoff),
                eligible[-1] if eligible else None)


class ReloadFusion:
    """Read-only Reload adapter. No P5/R or Episode Aigis fallback."""

    def __init__(self, entities: list[dict], skills: list[dict], specials: list[dict], rules: dict):
        self.by_name = {row["name"]: row for row in entities}
        self.rules = rules
        self.specials = {frozenset(row["ingredients"]): row["result"] for row in specials}
        self._validate(entities, skills, specials)

        self.ranks = defaultdict(list)
        self.allowed = {}
        for row in sorted(entities, key=lambda e: (e["level"], e["name"])):
            if not row["special"]:
                self.ranks[row["arcana"]].append(row)
            elements = set(rules["inheritance"][row["inherits"]])
            self.allowed[row["name"]] = sorted({*row["skills"], *(
                skill["name"] for skill in skills if skill["element"] in elements
                and skill["transferable"] and not skill["unique"]
            )}, key=str.casefold)

        # Build the reverse graph strictly from the same forward evaluator.
        self.recipes = {key: [] for key in self.by_name}
        self.consumers = defaultdict(list)
        for pair in combinations(self.by_name, 2):
            if recipe := self.fuse(pair):
                self.recipes[recipe.result].append(recipe)
        for special in specials:
            if len(special["ingredients"]) > 2:
                recipe = self.fuse(tuple(special["ingredients"]))
                if recipe is None or recipe.result != special["result"]:
                    raise ValueError("Invalid Persona 3 Reload special recipe.")
                self.recipes[recipe.result].append(recipe)
        for recipes in self.recipes.values():
            recipes.sort(key=lambda r: (sum(self.by_name[n]["level"] for n in r.ingredients),
                                        r.ingredients))
            for recipe in recipes:
                for name in recipe.ingredients:
                    self.consumers[name].append(recipe)

    def _validate(self, entities: list[dict], skills: list[dict], specials: list[dict]) -> None:
        """Reject wrong-edition and incomplete all-DLC snapshots; no fallback."""
        chart = self.rules.get("arcana", {})
        metadata = self.rules.get("metadata", {})
        if (len(entities) != 194 or len(self.by_name) != len(entities)
                or sum(row.get("dlc") is True for row in entities) != 21
                or {row["arcana"] for row in entities} != P3R_ARCANA
                or set(chart) != P3R_ARCANA
                or self.rules.get("treasure") != {}
                or metadata.get("inheritance_scope") != "ordinary_native_donor"):
            raise ValueError("Persona 3 Reload requires its own edition data.")
        for arcana in P3R_ARCANA:
            allowed = P3R_ARCANA - ({"Death"} if arcana == "Aeon" else
                                     {"Aeon"} if arcana == "Death" else set())
            if set(chart[arcana]) != allowed or chart[arcana][arcana] != arcana:
                raise ValueError("Invalid Persona 3 Reload Arcana chart.")
            for other, result in chart[arcana].items():
                if (result not in P3R_ARCANA or chart.get(other, {}).get(arcana) != result
                        or (other != arcana and result in {arcana, other})):
                    raise ValueError("Invalid Persona 3 Reload Arcana chart.")
        inheritance = self.rules.get("inheritance", {})
        if (set(inheritance) != set(P3R_INHERITANCE)
                or any(not isinstance(elements, list) or len(elements) != len(set(elements))
                       or frozenset(elements) != P3R_INHERITANCE[school]
                       for school, elements in inheritance.items())
                or {row["inherits"] for row in entities} != set(inheritance)):
            raise ValueError("Invalid Persona 3 Reload inheritance chart.")
        if (any(row.get("treasure") is not False or row.get("trait") or row.get("bonus_traits")
                or type(row["level"]) is not int or not 1 <= row["level"] <= 99
                or len(row["stats"]) != 5
                or any(type(stat) is not int or not 0 <= stat <= 99 for stat in row["stats"])
                or len(row["elems"]) != len(P3R_AFFINITIES)
                or not set(row["elems"]) <= {"-", "wk", "rs", "nu", "rp", "ab"}
                for row in entities)
                or len({(row["arcana"], row["level"]) for row in entities}) != len(entities)):
            raise ValueError("Invalid Persona 3 Reload Persona data.")
        native = {skill for row in entities for skill in row["skills"]}
        skill_names = {row["name"] for row in skills}
        if (native != skill_names or len(skill_names) != len(skills)
                or any(row["element"] not in P3R_SKILL_ELEMENTS
                       or type(row["transferable"]) is not bool
                       or (row["unique"] and (row["transferable"] or row["unique"] not in self.by_name
                                              or row["name"] not in self.by_name[row["unique"]]["skills"]))
                       for row in skills)
                or any(type(level) is not int or not 0 <= level <= 99
                       for row in entities for level in row["skills"].values())):
            raise ValueError("Invalid Persona 3 Reload native skill data.")
        results = {row["result"] for row in specials}
        if (len(specials) != 22 or len(self.specials) != 22 or len(results) != 22
                or sum(len(s["ingredients"]) == 2 for s in specials) != 2
                or results != {row["name"] for row in entities if row["special"]}
                or any(not 2 <= len(s["ingredients"]) <= 6
                       or len(set(s["ingredients"])) != len(s["ingredients"])
                       or s["result"] in s["ingredients"]
                       or not set(s["ingredients"]) <= self.by_name.keys() for s in specials)):
            raise ValueError("Invalid Persona 3 Reload special recipes.")

    def fuse(self, ingredients: tuple[str, ...], level: int | None = None) -> Recipe | None:
        # `level` exists in the common adapter protocol for P5 treasure
        # mechanics. Reload always uses base levels, with no current-level
        # parameter affecting even ordinary or special dyad fusion.
        key = frozenset(ingredients)
        if len(key) != len(ingredients) or not key <= self.by_name.keys():
            return None
        if key in self.specials:
            result = self.specials[key]
            return Recipe(result, ingredients, "special", self.by_name[result]["condition"])
        if len(ingredients) != 2:
            return None
        a, b = (self.by_name[name] for name in ingredients)
        row = _normal_result(a, b, self.ranks, self.rules["arcana"])
        return Recipe(row["name"], ingredients, "normal", row["condition"]) if row else None

    def optimize(self, target: str, owned: set[str], *, mode: PlanMode = "classic") -> Plan:
        if not {target, *owned} <= self.by_name.keys():
            raise ValueError("Unknown Persona in this edition.")
        return optimize_plan(self.by_name, self.recipes, self.consumers, target, owned, mode)
