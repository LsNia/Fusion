"""Persona 5 (2016 original), all original DLC and unlocks.

Rule evidence, not a Royal fallback:
- https://omoteura.com/persona5/fusion-persona-rule.html
- https://omoteura.com/persona5/fusion-persona-special.html
- https://spwiki.net/persona5/wikis/758.html
- https://spwiki.net/persona5/wikis/207.html (original overflow examples)
- Pinned source revisions documented in backend/data/NOTICE.md.

Normal overflow chooses the highest eligible rank, matching Aqiu's pinned
original P5 configuration and two explicit original-guide recipes. Chin
returns no recipe instead. The source disagreement remains inspectable; this
is a documented policy, not hardware confirmation. Treasure shifts use
current level, but reverse recipes and plans assume base levels. The
optimizer assumes registered ingredients can be summoned repeatedly; it
does not model money, unlock progression or accidents.
"""
from collections import defaultdict
from dataclasses import dataclass
from itertools import combinations

from .fusion import Plan, PlanMode, Recipe, optimize_plan


P5_ARCANA = frozenset({
    "Fool", "Magician", "Priestess", "Empress", "Emperor", "Hierophant",
    "Lovers", "Chariot", "Justice", "Hermit", "Fortune", "Strength",
    "Hanged", "Death", "Temperance", "Devil", "Tower", "Star",
    "Moon", "Sun", "Judgement",
})
P5_TREASURES = frozenset({
    "Regent", "Queen's Necklace", "Stone of Scone", "Koh-i-Noor", "Orlov",
    "Emperor's Amulet", "Hope Diamond", "Crystal Skull",
})


@dataclass(frozen=True, slots=True)
class NormalOverflowConflict:
    """A candidate where pinned Chin and Aqiu disagree on overflow."""

    ingredients: tuple[str, ...]
    arcana: str
    threshold: int
    highest_eligible: str


class VanillaFusion:
    """Edition-specific P5 index; never consults Royal data or its mechanics."""

    def __init__(self, entities: list[dict], skills: list[dict], specials: list[dict], rules: dict):
        self.by_name = {row["name"]: row for row in entities}
        self.rules = rules
        self.specials = {frozenset(row["ingredients"]): row["result"] for row in specials}

        # Fail closed when passed a mismatched edition or incomplete rank chart.
        if (len(self.by_name) != len(entities)
                or {row["arcana"] for row in entities} != P5_ARCANA
                or {row["name"] for row in entities if row["treasure"]} != P5_TREASURES
                or set(rules["arcana"]) != P5_ARCANA
                or set(rules["treasure"]) != P5_ARCANA):
            raise ValueError("Persona 5 original requires its own edition data.")
        if any(set(shifts) != P5_TREASURES or
               any(type(step) is not int or step not in (-2, -1, 1, 2)
                   for step in shifts.values()) for shifts in rules["treasure"].values()):
            raise ValueError("Invalid Persona 5 original treasure chart.")
        if any(row.get("trait") or row.get("bonus_traits") for row in entities):
            raise ValueError("Persona 5 original has no Persona traits.")
        if any(skill["element"] == "trait" for skill in skills):
            raise ValueError("Persona 5 original has no trait skills.")

        self.ranks = defaultdict(list)
        self.allowed = {}
        for row in sorted(entities, key=lambda e: (e["level"], e["name"])):
            if not row["special"] and not row["treasure"]:
                self.ranks[row["arcana"]].append(row)
            elements = rules["inheritance"].get(row["inherits"], [])
            self.allowed[row["name"]] = sorted({*row["skills"], *(
                skill["name"] for skill in skills if skill["element"] in elements
                and skill["transferable"] and not skill["unique"]
            )}, key=str.casefold)

        # Reverse index includes only evaluated, base-level combinations.
        self.recipes = {key: [] for key in self.by_name}
        self.consumers = defaultdict(list)
        self.normal_overflow_conflicts: dict[frozenset[str], NormalOverflowConflict] = {}
        for items in combinations(self.by_name, 2):
            recipe = self.fuse(items)
            if recipe is not None:
                self.recipes[recipe.result].append(recipe)
            if conflict := self.inspect_normal_overflow(items):
                self.normal_overflow_conflicts[frozenset(items)] = conflict
        for row in specials:
            if len(row["ingredients"]) > 2:
                recipe = self.fuse(tuple(row["ingredients"]))
                if recipe is None or recipe.result != row["result"]:
                    raise ValueError("Invalid Persona 5 original special recipe.")
                self.recipes[recipe.result].append(recipe)
        for recipes in self.recipes.values():
            recipes.sort(key=lambda r: (r.kind == "treasure",
                                        sum(self.by_name[n]["level"] for n in r.ingredients),
                                        r.ingredients))
            for recipe in recipes:
                for name in recipe.ingredients:
                    self.consumers[name].append(recipe)

    def fuse(self, ingredients: tuple[str, ...], level: int | None = None) -> Recipe | None:
        key = frozenset(ingredients)
        if len(key) != len(ingredients) or not key <= self.by_name.keys():
            return None
        if key in self.specials:
            result = self.specials[key]
            return Recipe(result, ingredients, "special", self.by_name[result]["condition"])
        if len(ingredients) != 2:
            return None

        a, b = (self.by_name[name] for name in ingredients)
        if a["treasure"] != b["treasure"]:
            base, gem = (b, a) if a["treasure"] else (a, b)
            return self._treasure(base, gem, ingredients, level)

        # Two treasure demons follow original normal fusion.
        arcana = self.rules["arcana"].get(a["arcana"], {}).get(b["arcana"])
        ranks = self.ranks.get(arcana, [])
        cutoff = (a["level"] + b["level"]) // 2 + 1
        if a["arcana"] == b["arcana"]:
            row = next((p for p in reversed(ranks)
                        if p["level"] <= cutoff and p["name"] not in key), None)
        else:
            eligible = [p for p in ranks if p["name"] not in key]
            # Original examples: Vishnu + Yoshitsune and Belial + Lakshmi
            # produce the highest eligible rank even above the threshold.
            row = next((p for p in eligible if p["level"] >= cutoff),
                       eligible[-1] if eligible else None)
        if row is None:
            return None
        return Recipe(row["name"], ingredients, "normal", row["condition"])

    def inspect_normal_overflow(self, ingredients: tuple[str, ...]) -> NormalOverflowConflict | None:
        """Record every above-highest case where the two pinned sources disagree."""
        key = frozenset(ingredients)
        if len(ingredients) != 2 or len(key) != 2 or not key <= self.by_name.keys():
            return None
        if key in self.specials:
            return None
        a, b = (self.by_name[name] for name in ingredients)
        if a["arcana"] == b["arcana"] or a["treasure"] != b["treasure"]:
            return None
        arcana = self.rules["arcana"].get(a["arcana"], {}).get(b["arcana"])
        ranks = self.ranks.get(arcana, [])
        highest = next((p for p in reversed(ranks) if p["name"] not in key), None)
        threshold = (a["level"] + b["level"]) // 2 + 1
        if highest is not None and highest["level"] < threshold:
            return NormalOverflowConflict(ingredients, arcana, threshold, highest["name"])
        return None

    def _treasure(self, base: dict, gem: dict, ingredients: tuple[str, ...],
                  level: int | None) -> Recipe | None:
        current = base["level"] if level is None else level
        if type(current) is not int or not base["level"] <= current <= 99:
            return None
        step = self.rules["treasure"][base["arcana"]][gem["name"]]
        direction = 1 if step > 0 else -1
        # The input's base rank is removed. Ranks at the current level do not
        # count as movement; special results and treasure demons were filtered
        # when the index was built.
        candidates = [row for row in self.ranks[base["arcana"]][::direction]
                      if row["name"] != base["name"] and (row["level"] - current) * direction > 0]
        if len(candidates) < abs(step):
            return None
        row = candidates[abs(step) - 1]
        condition = (f"{base['name']} at Lv. {current}. " + row["condition"]).strip()
        return Recipe(row["name"], ingredients, "treasure", condition)

    def optimize(self, target: str, owned: set[str], *, mode: PlanMode = "classic") -> Plan:
        if not {target, *owned} <= self.by_name.keys():
            raise ValueError("Unknown Persona in this edition.")
        return optimize_plan(self.by_name, self.recipes, self.consumers, target, owned, mode)
