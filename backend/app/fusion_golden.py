"""Persona 4 Golden, original Golden campaign (all unlocks/NG+ available).

Independent Golden rules, not a P4/P3/P5 fallback. Pinned aqiu revision
3f1444fe8760c78ffe58a7c94e60a6a46bf5ef33, p4/compendium.module.ts,
pq2/models/per-fusion-chart.ts, compendium/fusions/per-{nonelem,triple}-fusions.ts
and smt-nonelem-fusions.ts, compared with Golden-only sources:
* https://omoteura.com/persona4/p4g/mix01.html (mechanics, exact examples)
* https://omoteura.com/persona4/p4g/mix02.html and mix03.html (both charts)
* https://omoteura.com/persona4/p4g/mix04.html (all 17 fixed sets)
* https://privespa.org/p4g/manual/gousei.html (same Arcana, inheritance)
* https://game-kouryaku.info/persona4g/persona.html (205 reference recipes)
* https://www.gameludens.com/tool/p4g/en/personas/Lachesis/ (inclusive descent)
* https://gameludens.com/tool/p4g/en/personas/WhiteRider/ (normal saturation)
* https://p4g.gamekouryaku-no-ki.com/combine/164/t3?mat=136 and /165/t3?mat=136
  (mixed triangle double-ingredient exclusion)

Source-supported policy, not hardware confirmation. Normal distinct-Arcana
ascending saturates if above the top ordinary rank. Three distinct dyads
whose top candidate is an ingredient are unverified: the pinned/Gameludens
and Japanese reverse tables list a self-result (Atavaka), not a supported
non-self alternative. Direct calculation reports the uncertainty, while
reverse/planning excludes those three. Same Arcana descends
through floor(mean)+1 inclusive (the PS2-derived at/below-mean rule on
mtwildwood differs). Triangles use floor(base mean)+5, no saturation, with
lead determined by highest CURRENT level; lower Arcana index wins a tie.
All ingredients are excluded from ascending triangle candidates: the
pinned mixed triangle one-skip implementation otherwise returns another
input in 62 base-level cases. Golden reverse examples independently
confirm skipping both ingredients to the next eligible rank.
Fixed recipes override arithmetic. Reverse pages and all planning are at
base levels, not arbitrary future level-up, accessories, Social Link bonus,
fusion forecast, accidents or card acquisition. World cannot be an input or
registered, but can inherit eligible ordinary skills in GOLDEN (not PS2).

All eligible base-level combinations are indexed, never silently capped.
Each ordinary recipe encodes 2/3 ingredient IDs into one unsigned 32-bit
integer; fixed sets (up to 12) use a separate immutable ingredient tuple.
The reverse and consumer arrays avoid millions of Python Recipe objects.
Pages decode only the requested slice; the optimizer operates on compact
indices and the same additive exact objective as the other adapters.
"""
from bisect import bisect_left, bisect_right

from .fusion import Recipe
from .fusion_compact import CompactFusionIndex, _FIXED, _pair_code, _triple_code


GOLDEN_ARCANA_ORDER = (
    "Fool", "Magician", "Priestess", "Empress", "Emperor", "Hierophant",
    "Lovers", "Chariot", "Justice", "Hermit", "Fortune", "Strength",
    "Hanged", "Death", "Temperance", "Devil", "Tower", "Star", "Moon",
    "Sun", "Judgement", "Aeon", "Jester",
)
GOLDEN_AFFINITIES = ("phys", "fire", "ice", "electric", "wind", "light", "dark", "almighty")
GOLDEN_INHERIT_ELEMENTS = GOLDEN_AFFINITIES + ("ailment", "healing", "support")
GOLDEN_SKILL_ELEMENTS = frozenset(GOLDEN_INHERIT_ELEMENTS + ("passive",))
GOLDEN_INHERITANCE = {
    "phys": "10000111011", "fire": "11011111111", "ice": "10111111111",
    "elec": "11110111111", "wind": "11101111111", "light": "01111101011",
    "dark": "01111011101", "almighty": "11111111111", "ailment": "01111011101",
    "recovery": "01111101111", "support": "11111111111",
}
_UNVERIFIED = -2


class GoldenFusion(CompactFusionIndex):
    """Independent Golden adapter; never reuses another edition's rules."""

    def __init__(self, entities: list[dict], skills: list[dict], specials: list[dict], rules: dict):
        self.by_name = {row["name"]: row for row in entities}
        self.rules = rules
        self.specials = {frozenset(row["ingredients"]): row["result"] for row in specials}
        self._validate(entities, skills, specials)

        self._names = tuple(sorted(self.by_name))
        self._ids = {name: i for i, name in enumerate(self._names)}
        self._rows = tuple(self.by_name[name] for name in self._names)
        self._levels = tuple(row["level"] for row in self._rows)
        self._stats = tuple(sum(row["stats"]) for row in self._rows)
        self._special_flags = tuple(row["special"] for row in self._rows)
        arcids = {arc: i for i, arc in enumerate(GOLDEN_ARCANA_ORDER)}
        self._arcs = tuple(arcids.get(row["arcana"], -1) for row in self._rows)
        self._normal_chart = tuple(tuple(arcids.get(rules["arcana"][arc].get(other), -1)
             for other in GOLDEN_ARCANA_ORDER) for arc in GOLDEN_ARCANA_ORDER)
        self._triangle_chart = tuple(tuple(arcids.get(rules["triangle"][arc].get(other), -1)
             for other in GOLDEN_ARCANA_ORDER) for arc in GOLDEN_ARCANA_ORDER)
        self._ranks = tuple(tuple(sorted((i for i, row in enumerate(self._rows)
                        if self._arcs[i] == j and not row["special"]), key=self._levels.__getitem__))
                            for j in range(len(GOLDEN_ARCANA_ORDER)))
        # Precompute ascending/downward starting positions for all integer
        # cutoffs. Skip ingredient identities after choosing the starting bin.
        rank_levels = tuple(tuple(self._levels[i] for i in rank) for rank in self._ranks)
        self._up = tuple(tuple(bisect_left(levels, q) for q in range(105)) for levels in rank_levels)
        self._down = tuple(tuple(bisect_right(levels, q) - 1 for q in range(105)) for levels in rank_levels)
        self._priority = tuple((lv, -arc) for lv, arc in zip(self._levels, self._arcs))
        self._fixed = tuple((self._ids[row["result"]], tuple(self._ids[n] for n in row["ingredients"]))
                            for row in specials)
        self._fixed_keys = {frozenset(parts): (result, _FIXED | i)
                            for i, (result, parts) in enumerate(self._fixed)}
        self._fixed_pairs = {_pair_code(*sorted(parts)): result for result, parts in self._fixed if len(parts) == 2}
        self._fixed_triples = {_triple_code(*sorted(parts)): result for result, parts in self._fixed if len(parts) == 3}
        # World cannot be an ingredient; it also cannot be repeatedly summoned.
        # Its natural skills still count for itself; the inherited candidates
        # below must have at least one usable native donor.
        donors = {name for row in self._rows if row["arcana"] != "World" for name in row["skills"]}
        self.allowed = {row["name"]: sorted({*row["skills"], *(
            skill["name"] for skill in skills if skill["name"] in donors
            and skill["element"] in rules["inheritance"][row["inherits"]]
            and skill["transferable"] and not skill["unique"]
        )}, key=str.casefold) for row in self._rows}

        self._build_index()

    def _validate(self, entities, skills, specials):
        arcs = set(GOLDEN_ARCANA_ORDER)
        metadata = self.rules.get("metadata", {})
        if (len(entities) != 205 or len(self.by_name) != 205
                or {p["arcana"] for p in entities} != arcs | {"World"}
                or self.rules.get("arcana_order") != list(GOLDEN_ARCANA_ORDER)
                or self.rules.get("treasure") != {}
                or metadata.get("inheritance_scope") != "ordinary_native_donor"
                or metadata.get("max_ingredients") != 12):
            raise ValueError("Persona 4 Golden requires its own edition data.")
        for key, expected_size in (("arcana", 23 ** 2 - 18), ("triangle", 23 ** 2)):
            chart = self.rules.get(key, {})
            if set(chart) != arcs or sum(len(row) for row in chart.values()) != expected_size:
                raise ValueError("Invalid Persona 4 Golden Arcana chart.")
            for a, row in chart.items():
                if row.get(a) != a or (key == "triangle" and set(row) != arcs):
                    raise ValueError("Invalid Persona 4 Golden Arcana chart.")
                for b, r in row.items():
                    if b not in arcs or r not in arcs or chart[b].get(a) != r:
                        raise ValueError("Invalid Persona 4 Golden Arcana chart.")
        inheritance = self.rules.get("inheritance", {})
        masks = {k: {"passive", *(elem for elem, bit in zip(GOLDEN_INHERIT_ELEMENTS, mask) if bit == "1")}
                 for k, mask in GOLDEN_INHERITANCE.items()}
        if (set(inheritance) != set(masks) or {row["inherits"] for row in entities} != set(masks)
                or any(not isinstance(allowed, list) or set(allowed) != masks[k]
                       or len(set(allowed)) != len(allowed) for k, allowed in inheritance.items())):
            raise ValueError("Invalid Persona 4 Golden inheritance chart.")
        if (len({(p["arcana"], p["level"]) for p in entities}) != 205
                or any(row.get("treasure") is not False or row.get("dlc") is not False
                       or row.get("trait") or row.get("bonus_traits")
                       or type(row["level"]) is not int or not 1 <= row["level"] <= 99
                       or len(row["stats"]) != 5
                       or any(type(x) is not int or not 1 <= x <= 99 for x in row["stats"])
                       or len(row["elems"]) != 8
                       or not set(row["elems"]) <= {"-", "wk", "rs", "nu", "rp", "ab", "s50"}
                       or any(type(level) is not int or not 0 <= level <= 99 for level in row["skills"].values())
                       for row in entities)):
            raise ValueError("Invalid Persona 4 Golden Persona data.")
        donor_names = {n for p in entities for n in p["skills"]}
        skill_names = {s["name"] for s in skills}
        if (donor_names != skill_names or len(skill_names) != len(skills)
                or any(skill["element"] not in GOLDEN_SKILL_ELEMENTS or type(skill["transferable"]) is not bool
                       or (skill["unique"] and (skill["transferable"] or skill["unique"] not in self.by_name
                           or skill["name"] not in self.by_name[skill["unique"]]["skills"])) for skill in skills)):
            raise ValueError("Invalid Persona 4 Golden native skill data.")
        results = {s["result"] for s in specials}
        counts = sorted(len(s["ingredients"]) for s in specials)
        if (len(specials) != 17 or len(results) != 17 or len(self.specials) != 17
                or results != {row["name"] for row in entities if row["special"]}
                or counts != [2]*3 + [3] + [4]*4 + [5]*4 + [6]*4 + [12]
                or {p["name"] for p in entities if p["arcana"] == "World"} != {"Izanagi-no-Okami"}
                or any(s["result"] in s["ingredients"] or len(s["ingredients"]) != len(set(s["ingredients"]))
                       or not set(s["ingredients"]) <= self.by_name.keys()
                       or "Izanagi-no-Okami" in s["ingredients"] for s in specials)):
            raise ValueError("Invalid Persona 4 Golden special recipes.")

    def _ascending(self, arc, cutoff, a, b, c=-1, *, saturate=False):
        if arc < 0:
            return -1
        rank = self._ranks[arc]
        start = self._up[arc][cutoff]
        for idx in range(start, len(rank)):
            result = rank[idx]
            if result != a and result != b and result != c:
                return result
        # Saturation applies only to ordinary different-Arcana dyads.
        # If the top rank is an operand, pinned/other calculators list a
        # self-result rather than support a lower alternative. The three
        # such Golden dyads remain explicitly unverified, not impossible.
        if saturate and rank:
            result = rank[-1]
            return _UNVERIFIED if result in (a, b, c) else result
        return -1

    def _pair(self, a, b):
        ra, rb = self._arcs[a], self._arcs[b]
        if ra < 0 or rb < 0 or a == b:
            return -1
        cutoff = (self._levels[a] + self._levels[b]) // 2 + 1
        if ra == rb:
            rank = self._ranks[ra]
            for i in range(self._down[ra][cutoff], -1, -1):
                result = rank[i]
                if result != a and result != b:
                    return result
            return -1
        return self._ascending(self._normal_chart[ra][rb], cutoff, a, b, saturate=True)

    def _lead(self, a, b, c):
        keys = self._priority
        return a if keys[a] >= keys[b] and keys[a] >= keys[c] else (b if keys[b] >= keys[c] else c)

    def _triple(self, a, b, c, lead=None):
        if lead is None:
            lead = self._lead(a, b, c)
        x, y = (b, c) if lead == a else (a, c) if lead == b else (a, b)
        ra, rb, rc = self._arcs[x], self._arcs[y], self._arcs[lead]
        if min(ra, rb, rc) < 0:
            return -1
        intermediate = self._normal_chart[ra][rb]
        if intermediate < 0:
            return -1
        arc = self._triangle_chart[intermediate][rc]
        cutoff = (self._levels[a] + self._levels[b] + self._levels[c]) // 3 + 5
        return self._ascending(arc, cutoff, a, b, c)


    def _recipe(self, result, code):
        parts = self._decode(code)
        names = tuple(self._names[i] for i in parts)
        kind = "special" if code >= _FIXED else "normal"
        condition = self._rows[result]["condition"]
        if kind == "normal" and len(parts) == 3:
            leader = self._names[self._lead(*parts)]
            condition = (f"Lead Persona: {leader} (current level; ties follow Arcana priority). " + condition).strip()
        return Recipe(self._names[result], names, kind, condition)



    def fuse(self, ingredients: tuple[str, ...], level: int | None = None, *,
             current_levels: tuple[int, ...] | None = None) -> Recipe | None:
        if level is not None:
            raise ValueError("Current levels apply only to ordinary three-Persona fusion.")
        key = frozenset(ingredients)
        if len(key) != len(ingredients) or not key <= self.by_name.keys():
            return None
        parts = tuple(self._ids[n] for n in ingredients)
        fixed = self._fixed_keys.get(frozenset(parts))
        if current_levels is not None:
            if fixed or len(parts) != 3 or len(current_levels) != 3:
                raise ValueError("Current levels apply only to ordinary three-Persona fusion.")
            if any(type(lv) is not int or not self._levels[i] <= lv <= 99
                   for i, lv in zip(parts, current_levels)):
                raise ValueError("Current levels cannot be lower than base levels.")
        if fixed:
            result, _ = fixed
            return Recipe(self._names[result], ingredients, "special", self._rows[result]["condition"])
        if len(parts) == 2:
            result = self._pair(*parts)
            if result == _UNVERIFIED:
                raise ValueError("This fusion result is not yet verified.")
            return Recipe(self._names[result], ingredients, "normal", self._rows[result]["condition"]) if result >= 0 else None
        if len(parts) != 3 or any(self._arcs[i] < 0 for i in parts):
            return None
        if current_levels is None:
            lead = self._lead(*parts)
        else:
            lead = max(zip(parts, current_levels), key=lambda x: (x[1], -self._arcs[x[0]]))[0]
        result = self._triple(*parts, lead)
        if result < 0:
            return None
        condition = (f"Lead Persona: {self._names[lead]} (current level; ties follow Arcana priority). "
                     + self._rows[result]["condition"]).strip()
        return Recipe(self._names[result], ingredients, "normal", condition)



