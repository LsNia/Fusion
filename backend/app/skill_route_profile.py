"""Exact source-bound Skill Route policy; no fallback between game editions.

Only immutable accepted constants are shared by the search and certificate
verification. Both calculate counts, capacities and replay independently.
"""
from dataclasses import dataclass
from types import MappingProxyType
from typing import Literal


@dataclass(frozen=True, slots=True)
class SkillRouteProfile:
    count_basis: Literal["occupied_known", "distinct_eligible_known"]
    thresholds: tuple[tuple[int, int], ...]
    randomized: bool
    current_triples: bool
    treasure_scalar: bool
    ordinary_dyad_cap: int | None
    unverified_recipes: bool
    excluded_donors: frozenset[str]


# These are the source-backed V1 thresholds, not universal mechanics.
# See data/skill_inheritance_reference.json for edition-specific evidence.
_OCCUPIED = ((0, 0), (3, 1), (6, 2), (9, 3), (12, 4), (24, 5), (32, 6))
_DISTINCT_SIX = ((0, 0), (1, 1), (6, 2), (9, 3), (12, 4), (24, 5), (32, 6))
_DISTINCT_FIVE = ((0, 0), (1, 1), (6, 2), (9, 3), (12, 4), (24, 5))
_NONE = frozenset()

_PROFILES = MappingProxyType({
    "p5r": SkillRouteProfile("occupied_known", _OCCUPIED, False, False, True, 4, False, _NONE),
    "p5": SkillRouteProfile("occupied_known", _OCCUPIED, False, False, True, 4, False, _NONE),
    # Conservative cap6 despite the Reload source high bin 8.
    "p3r": SkillRouteProfile("distinct_eligible_known", _DISTINCT_SIX, False, False, False, 4, False, _NONE),
    "p4g": SkillRouteProfile("distinct_eligible_known", _DISTINCT_FIVE, False, True, False, None, True, _NONE),
    "p4": SkillRouteProfile("distinct_eligible_known", _DISTINCT_FIVE, True, True, False, None, True,
                            frozenset({"Izanagi-no-Okami"})),
    # Original P3 PS2 (not FES, Portable or Reload), randomized retrieval;
    # ATWiki original page 63, contemporaneous PS2 2007 guide 51356.
    "p3": SkillRouteProfile("distinct_eligible_known", _DISTINCT_SIX, True, True, False, None, True, _NONE),
    # FES Journey original source table through 32 -> 6 (ATWiki 373);
    # observed higher six-material counts are not denied by this lower bound.
    "p3-fes": SkillRouteProfile("distinct_eligible_known", _DISTINCT_SIX, True, True, False, None, True, _NONE),
    # Portable PSP contemporaneous thresholds verified through 24 -> 5;
    # conservatively plateau there, not a universal game upper bound.
    "p3p": SkillRouteProfile("distinct_eligible_known", _DISTINCT_FIVE, True, True, False, None, True, _NONE),
})


def skill_route_profile(edition: str) -> SkillRouteProfile | None:
    return _PROFILES.get(edition)
