"""SMT III uncursed base-level pair fusion, not a Persona adapter.
Source disagreement is represented by absent recipes, never by fallback.
"""
from collections import defaultdict
from itertools import combinations
from .fusion import Recipe, optimize_plan
from .smt3_metadata import validate_smt3_adapter_content

class NocturneFusion:
    def __init__(self, entities, skills, specials, rules):
        validate_smt3_adapter_content(entities, skills, specials, rules)
        self.by_name = {r["name"]: r for r in entities}
        self.rules = rules
        self.nonstandard = set(rules["nonstandard"])
        self.event_barriers = {"Black Frost", "Futomimi"}
        self.specials = {frozenset(r["ingredients"]): r["result"] for r in specials}
        self.mitamas = {frozenset(r["ingredients"]): r["result"] for r in rules["mitama_pairs"]}
        self.ranks = defaultdict(list)
        for row in sorted(entities, key=lambda x: (x["level"], x["name"])):
            if (row["name"] not in self.nonstandard or row["name"] in self.event_barriers) and row["arcana"] not in {"Element", "Mitama"}:
                self.ranks[row["arcana"]].append(row)
        self.allowed = {r["name"]: sorted(r["skills"], key=str.casefold) for r in entities}
        self.recipes = {n: [] for n in self.by_name}
        self.consumers = defaultdict(list)
        for items in combinations(sorted(self.by_name), 2):
            recipe = self.fuse(items)
            if recipe:
                self.recipes[recipe.result].append(recipe)
        for recipes in self.recipes.values():
            recipes.sort(key=lambda r: (sum(self.by_name[n]["level"] for n in r.ingredients), r.ingredients))
            for recipe in recipes:
                for name in recipe.ingredients:
                    self.consumers[name].append(recipe)
        # New advanced rules remain separate from the historical base pair index.
        if rules["metadata"].get("smt3_advanced") == "stateful_v1":
            from .smt3_conditional import ConditionalFusion
            from .smt3_evolution import EvolutionMitama
            from .smt3_inheritance import NocturneInheritance
            self.conditional = ConditionalFusion(self, rules["conditional"])
            self.evolution_mitama = EvolutionMitama(self, rules["evolution_mitama"])
            self.inheritance_advanced = NocturneInheritance(self, skills, rules["inheritance_advanced"])

    def fuse(self, ingredients, level=None):
        key = frozenset(ingredients)
        if level is not None or len(ingredients) != 2 or len(key) != 2 or not key <= self.by_name.keys():
            return None
        a, b = (self.by_name[n] for n in ingredients)
        if key in self.specials:
            result = self.specials[key]
            return Recipe(result, ingredients, "special", self.by_name[result]["condition"])
        if key in self.mitamas:
            return Recipe(self.mitamas[key], ingredients, "normal", "Element pair; uncursed.")
        if "Mitama" in (a["arcana"], b["arcana"]):
            # Mitama modifies an existing demon, not a new species.
            return None
        if "Element" in (a["arcana"], b["arcana"]):
            base, element = (b, a) if a["arcana"] == "Element" else (a, b)
            step = self.rules["element_shifts"].get(base["arcana"], {}).get(element["name"])
            if step is None:
                return None
            # The pinned calculator places special-origin ranks at their base position;
            # only return an ordinary rank in the requested direction.
            ranks = self.ranks[base["arcana"]]
            candidates = [r for r in ranks if (r["level"] - base["level"]) * step > 0]
            if not candidates:
                return None
            row = candidates[0] if step > 0 else candidates[-1]
            if row["name"] in self.nonstandard:
                return None
            return Recipe(row["name"], ingredients, "normal", ("Element rank up. " if step > 0 else "Element rank down. ")+row["condition"])
        race = self.rules["arcana"].get(a["arcana"], {}).get(b["arcana"])
        if not race:
            return None
        if race in self.by_name and self.by_name[race]["arcana"] == "Element":
            return Recipe(race, ingredients, "normal", "Same-race Element fusion; uncursed.")
        ranks = self.ranks.get(race, [])
        if not ranks:
            return None
        total = a["level"] + b["level"]
        floor = next((r for r in ranks if r["level"] >= total//2+1), ranks[-1])
        exact = next((r for r in ranks if 2*r["level"] >= total+2), ranks[-1])
        # Publisher manual provides an actual worked example at an odd boundary.
        if key == {"Pixie","Sudama"}:
            exact = floor = self.by_name["Isora"]
        if floor != exact:
            return None
        row = exact
        if row["name"] in self.nonstandard or row["name"] in key:
            return None
        return Recipe(row["name"], ingredients, "normal", row["condition"])

    def optimize(self, target, owned, *, mode="classic"):
        # Nonstandard species and fixed fusions are not invented as recruitable
        # leaves. Report an incomplete scope when no ordinary plan exists.
        plan_rows = {n: dict(r, special=(r["special"] or n in self.nonstandard)) for n,r in self.by_name.items()}
        return optimize_plan(plan_rows, self.recipes, self.consumers, target, owned, mode)
