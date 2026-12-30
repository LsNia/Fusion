"""Royal mechanics at base levels with all DLC and unlocks. See data/README.md."""
from collections import defaultdict
from dataclasses import dataclass
from heapq import heappop, heappush
from itertools import combinations
from typing import Literal


@dataclass(frozen=True, slots=True)
class Recipe:
    result: str
    ingredients: tuple[str, ...]
    kind: Literal["normal", "special", "treasure"]
    condition: str = ""


@dataclass(slots=True)
class Plan:
    missing: list[str]
    operations: int
    steps: list[Recipe]


PlanMode = Literal["classic", "progression"]


def progression_recipe_allowed(recipe: Recipe, by_name: dict[str, dict], owned: set[str]) -> bool:
    """Every unowned ingredient must be strictly lower in base level.

    Registered ingredients are terminal inputs regardless of base level.
    This is a planning policy, not a game's fusion rule or a price estimate.
    """
    level = by_name[recipe.result]["level"]
    return all(name in owned or by_name[name]["level"] < level for name in recipe.ingredients)


def optimize_plan(by_name: dict[str, dict], recipes: dict[str, list[Recipe]],
                  consumers: dict[str, list[Recipe]], target: str, owned: set[str],
                  mode: PlanMode = "classic") -> Plan:
    """Shared planner over one edition's already validated base-level recipes.

    Classic minimizes independent missing ingredient occurrences, then fusions.
    Progression permits only strictly descending unowned dependencies, then
    minimizes (missing occurrences, sum of their base levels, sum of all
    five base stats per missing occurrence, fusion count).
    Owned leaves cost zero and may be summoned repeatedly. Levels and stats
    are difficulty proxies, not a model of actual battle, rarity, unlocks,
    monetary cost, or availability in the player's save.
    Tie-breaking follows the stable reverse index and heap name ordering.

    Costs add per occurrence, and each fusion adds one operation; every parent
    costs strictly more than each input lexicographically. Finalizing least
    cost first is safe, and no cycle can improve a completed solution.
    """
    if mode not in ("classic", "progression"):
        raise ValueError("Unknown planning mode.")
    progression = mode == "progression"
    if target in owned:
        return Plan([], 0, [])
    queue = []
    best = {}
    via = {}
    settled = set()

    def relax(name, price, recipe=None):
        if name not in best or price < best[name]:
            best[name] = price
            via[name] = recipe
            heappush(queue, (price, name))

    for name, row in by_name.items():
        if name in owned:
            relax(name, (0, 0, 0, 0))
        elif not row["special"] and (name != target or not recipes[name]):
            # Only ingredients (or an ordinary target without any raw recipe)
            # may be acquired separately. A target with recipes must be fused,
            # even if all its routes are blocked by progression.
            relax(name, (
                1,
                row["level"] if progression else 0,
                sum(row["stats"]) if progression else 0,
                0,
            ))

    while queue:
        _, name = heappop(queue)
        if name in settled:
            continue
        settled.add(name)
        if name == target:
            break
        for recipe in consumers[name]:
            if recipe.result in settled or not all(n in settled for n in recipe.ingredients):
                continue
            if progression and not progression_recipe_allowed(recipe, by_name, owned):
                continue
            prices = [best[n] for n in recipe.ingredients]
            relax(recipe.result, (
                sum(p[0] for p in prices),
                sum(p[1] for p in prices),
                sum(p[2] for p in prices),
                1 + sum(p[3] for p in prices),
            ), recipe)

    if target not in settled:
        if progression:
            raise ValueError("No lower-level fusion route is available.")
        raise ValueError("No acyclic route is available.")
    missing, steps = [], []

    def expand(name):
        if recipe := via[name]:
            for child in recipe.ingredients:
                expand(child)
            steps.append(recipe)
        elif name not in owned:
            missing.append(name)

    expand(target)
    return Plan(missing, len(steps), steps)


class RoyalFusion:
    """One read-only index per version. No user state is retained between calls."""

    def __init__(self, entities: list[dict], skills: list[dict], specials: list[dict], rules: dict):
        self.by_name = {row["name"]: row for row in entities}
        self.rules = rules
        self.specials = {frozenset(row["ingredients"]): row["result"] for row in specials}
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

        # Only valid base-level pairs appear in the reverse index.
        self.recipes = {key: [] for key in self.by_name}
        self.consumers = defaultdict(list)
        for items in combinations(self.by_name, 2):
            recipe = self.fuse(items)
            if recipe:
                self.recipes[recipe.result].append(recipe)
        for row in specials:
            if len(row["ingredients"]) > 2:
                self.recipes[row["result"]].append(self.fuse(tuple(row["ingredients"])))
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
            current = level if level is not None else base["level"]
            if current < base["level"] or current > 99:
                return None
            step = self.rules["treasure"][base["arcana"]][gem["name"]]
            direction = 1 if step > 0 else -1
            # Neither the input Persona nor a rank at the current level counts.
            ranks = [row for row in self.ranks[base["arcana"]][::direction]
                     if row["name"] != base["name"] and (row["level"] - current) * direction > 0]
            if len(ranks) < abs(step):
                return None
            row = ranks[abs(step) - 1]
            requirement = f"{base['name']} at Lv. {current}."
            return Recipe(row["name"], ingredients, "treasure",
                          (requirement + " " + row["condition"]).strip())

        arcana = self.rules["arcana"].get(a["arcana"], {}).get(b["arcana"])
        ranks = self.ranks.get(arcana)
        if not ranks:
            return None
        total = a["level"] + b["level"]
        if a["arcana"] == b["arcana"]:
            # Royal uses the same integer threshold, then selects downward.
            cutoff = total // 2 + 1
            row = next((p for p in reversed(ranks)
                        if p["level"] <= cutoff and p["name"] not in key), None)
        else:
            cutoff = total // 2 + 1
            row = next((p for p in ranks if p["level"] >= cutoff), ranks[-1])
        if not row or row["name"] in key:
            return None
        return Recipe(row["name"], ingredients, "normal", row["condition"])

    def optimize(self, target: str, owned: set[str], *, mode: PlanMode = "classic") -> Plan:
        return optimize_plan(self.by_name, self.recipes, self.consumers, target, owned, mode)
