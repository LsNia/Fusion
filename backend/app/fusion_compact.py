"""Compact edition-neutral recipe index and complete base-level planner.

This module contains no gameplay rule, Arcana chart, inheritance or roster.
An adapter supplies its own validated _pair/_triple results, _arcs, ranks,
fixed sets and _recipe renderer; negative IDs (impossible or unverified)
are never indexed. The lossless packed consumer/reverse index, stable page
ordering, preferred manual branch and additive plan objective are shared.
"""
from array import array
from collections.abc import Sequence
from heapq import heappop, heappush
from itertools import combinations

from .fusion import Plan, PlanMode, Recipe


# Sentinel components are outside the supported roster IDs. A fixed recipe
# uses first byte FF and a small ordinal in the lower bytes; a dyad uses
# FF as its third byte. Higher byte of consumer entries stores result ID.
_DYAD = 255
_FIXED = 255 << 16
_MASK = (1 << 24) - 1


def _pair_code(a: int, b: int) -> int:
    return (a << 16) | (b << 8) | _DYAD


def _triple_code(a: int, b: int, c: int) -> int:
    return (a << 16) | (b << 8) | c


class _Recipes(Sequence):
    """Immutable lazy view of one target's deterministic compact reverse list."""
    def __init__(self, engine, target, codes):
        self.engine, self.target, self._codes = engine, target, codes

    def __len__(self):
        return len(self._codes)

    def __getitem__(self, key):
        if isinstance(key, slice):
            return [self.engine._recipe(self.target, code) for code in self._codes[key]]
        return self.engine._recipe(self.target, self._codes[key])

    def __iter__(self):
        return (self.engine._recipe(self.target, code) for code in self._codes)


class CompactFusionIndex:
    """Storage/planning implementation for an independently validated adapter."""

    def _decode(self, code):
        a, b, c = code >> 16, (code >> 8) & 255, code & 255
        if a == 255:
            return self._fixed[code & 65535][1]
        return (a, b) if c == _DYAD else (a, b, c)

    def _build_index(self):
        # IDs sorted by canonical name. Each possible base-level ingredient
        # set is evaluated once; fixed sets added separately. The stable order
        # is summed base levels, then arity, then canonical ingredient IDs.
        count = len(self._names)
        reverse = [array("I") for _ in range(count)]
        eligible = tuple(i for i, arc in enumerate(self._arcs) if arc >= 0)
        pair, triple = self._pair, self._triple
        fixed_pairs, fixed_triples = self._fixed_pairs, self._fixed_triples
        for a, b in combinations(eligible, 2):
            code = _pair_code(a, b)
            if code not in fixed_pairs and (result := pair(a, b)) >= 0:
                reverse[result].append(code)
        for a, b, c in combinations(eligible, 3):
            code = _triple_code(a, b, c)
            if code not in fixed_triples and (result := triple(a, b, c)) >= 0:
                reverse[result].append(code)
        for i, (result, _) in enumerate(self._fixed):
            reverse[result].append(_FIXED | i)

        levels = self._levels
        def order(code):
            parts = self._decode(code)
            return (sum(levels[i] for i in parts), len(parts), tuple(sorted(parts)))

        consumers = [array("I") for _ in range(count)]
        for result, values in enumerate(reverse):
            codes = array("I", sorted(values, key=order))
            reverse[result] = codes
            result_bits = result << 24
            for code in codes:
                packed = result_bits | code
                for ingredient in self._decode(code):
                    consumers[ingredient].append(packed)
        self._reverse = reverse
        self._consumers = consumers
        self.recipes = {name: _Recipes(self, i, reverse[i]) for i, name in enumerate(self._names)}

    @property
    def compact_index_bytes(self):
        """Raw array payload (does not include small Python container overhead)."""
        return sum(len(x) * x.itemsize for x in (*self._reverse, *self._consumers))

    def recipe_page(self, target: str, offset: int, limit: int) -> tuple[list[Recipe], int]:
        if target not in self._ids:
            raise ValueError("Unknown Persona in this edition.")
        if type(offset) is not int or type(limit) is not int or offset < 0 or not 1 <= limit <= 200:
            raise ValueError("Invalid recipe page.")
        result = self._ids[target]
        codes = self._reverse[result]
        return [self._recipe(result, code) for code in codes[offset:offset+limit]], len(codes)

    def preferred_recipe(self, target: str, owned: set[str], lineage: tuple[str, ...],
                         mode: PlanMode = "classic") -> tuple[Recipe | None, int]:
        """Full target scan matching manual Tree ordering, not a page prefix."""
        if not {target, *owned, *lineage} <= self._ids.keys():
            raise ValueError("Unknown Persona in this edition.")
        if mode not in ("classic", "progression"):
            raise ValueError("Unknown planning mode.")
        if len(lineage) > 1 and target in owned:
            return None, 0
        result = self._ids[target]
        own = {self._ids[n] for n in owned}
        ancestors = {self._ids[n] for n in lineage} - own
        levels = self._levels
        best = best_code = None
        eligible = 0
        for code in self._reverse[result]:
            parts = self._decode(code)
            if any(i in ancestors for i in parts):
                continue
            missing = tuple(i for i in parts if i not in own)
            if mode == "progression" and any(levels[i] >= levels[result] for i in missing):
                continue
            eligible += 1
            if mode == "classic":
                if best_code is None:
                    best_code = code
                continue
            score = (max((levels[i] for i in missing), default=0), sum(levels[i] for i in missing),
                     sum(self._stats[i] for i in missing), len(missing))
            if best is None or score < best:
                best, best_code = score, code
        return (self._recipe(result, best_code) if best_code is not None else None, eligible)

    def optimize(self, target: str, owned: set[str], *, mode: PlanMode = "classic") -> Plan:
        """Exact compact hypergraph shortest plan, same additive cost as P5/R."""
        if not {target, *owned} <= self._ids.keys():
            raise ValueError("Unknown Persona in this edition.")
        if mode not in ("classic", "progression"):
            raise ValueError("Unknown planning mode.")
        if target in owned:
            return Plan([], 0, [])
        goal = self._ids[target]
        count = len(self._names)
        own_ids = {self._ids[n] for n in owned}
        own = [i in own_ids for i in range(count)]
        levels, stats = self._levels, self._stats
        progression = mode == "progression"
        best = [None] * count
        via = [None] * count
        settled = [False] * count
        queue = []

        def relax(i, cost, code=None):
            if best[i] is None or cost < best[i]:
                best[i], via[i] = cost, code
                heappush(queue, (cost, i))

        for i, row in enumerate(self._rows):
            if own[i]:
                relax(i, (0, 0, 0, 0))
            elif not row["special"] and (i != goal or not self._reverse[i]):
                relax(i, (1, levels[i] if progression else 0, stats[i] if progression else 0, 0))
        while queue:
            _, i = heappop(queue)
            if settled[i]:
                continue
            settled[i] = True
            if i == goal:
                break
            for packed in self._consumers[i]:
                result = packed >> 24
                if settled[result]:
                    continue
                code = packed & _MASK
                a, b, c = code >> 16, (code >> 8) & 255, code & 255
                if a != 255:
                    # Avoid allocating tuples and scanning readiness twice
                    # for the millions of ordinary edges in this edition.
                    if not settled[a] or not settled[b] or (c != _DYAD and not settled[c]):
                        continue
                    if progression and ((not own[a] and levels[a] >= levels[result])
                            or (not own[b] and levels[b] >= levels[result])
                            or (c != _DYAD and not own[c] and levels[c] >= levels[result])):
                        continue
                    p, q = best[a], best[b]
                    if c == _DYAD:
                        cost = (p[0]+q[0], p[1]+q[1], p[2]+q[2], 1+p[3]+q[3])
                    else:
                        r = best[c]
                        cost = (p[0]+q[0]+r[0], p[1]+q[1]+r[1], p[2]+q[2]+r[2], 1+p[3]+q[3]+r[3])
                else:
                    parts = self._decode(code)
                    if any(not settled[k] or (progression and not own[k] and levels[k] >= levels[result]) for k in parts):
                        continue
                    cost = tuple(sum(best[k][j] for k in parts) + (j == 3) for j in range(4))
                relax(result, cost, code)

        if not settled[goal]:
            raise ValueError("No lower-level fusion route is available." if progression else "No acyclic route is available.")
        missing, steps = [], []
        def expand(i):
            code = via[i]
            if code is not None:
                for k in self._decode(code):
                    expand(k)
                steps.append(self._recipe(i, code))
            elif not own[i]:
                missing.append(self._names[i])
        expand(goal)
        return Plan(missing, len(steps), steps)
