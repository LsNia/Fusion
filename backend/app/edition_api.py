"""Exact-edition API contracts, independent of adapter implementation or publication."""
from dataclasses import dataclass
from typing import Literal


Mechanics = Literal["fusion", "tarot_summoning", "spell_card_fusion", "strikers_fusion", "stateful_demon_fusion"]


@dataclass(frozen=True, slots=True)
class EditionApiCapabilities:
    max_ingredients: int
    scalar_level: bool
    current_levels: bool
    paged_recipes: bool
    mechanics: Mechanics = "fusion"


# Retain the scalar field acceptance of P5/R and Reload, including Reload's
# existing base-level behavior. Dense triple editions use an aligned vector
# only for ordinary triples; pagination is independent of level input.
_EDITION_API_CAPABILITIES = {
    "p5r": EditionApiCapabilities(6, True, False, False),
    "p5": EditionApiCapabilities(6, True, False, False),
    "p3r": EditionApiCapabilities(6, True, False, False),
    "p4g": EditionApiCapabilities(12, False, True, True),
    # The separately verified PS2 edition has its own explicit profile.
    # Capabilities alone never make an unseeded dataset available.
    "p4": EditionApiCapabilities(12, False, True, True),
    # Original P3 PS2 has ordinary triangles and fixed spreads up to six.
    # Capabilities alone never make an unseeded dataset available.
    "p3": EditionApiCapabilities(6, False, True, True),
    # FES Journey and Portable have separate edition profiles, not aliases.
    "p3-fes": EditionApiCapabilities(6, False, True, True),
    "p3p": EditionApiCapabilities(6, False, True, True),
    # Persona 2 uses Tarot summoning, not the modern fusion mechanics.
    # These title-level profiles alone do not publish their datasets.
    "p2-is": EditionApiCapabilities(0, False, False, False, "tarot_summoning"),
    "p2-ep": EditionApiCapabilities(0, False, False, False, "tarot_summoning"),
    # Persona 1's operands are demon Spell Cards rather than Personas.
    # The independent card API has its own arity and acquisition contract.
    "p1-ps1": EditionApiCapabilities(0, False, False, False, "spell_card_fusion"),
    "p1-psp": EditionApiCapabilities(0, False, False, False, "spell_card_fusion"),
    # Strikers uses a target-selected fixed recipe menu with per-material
    # minimum levels; its independent API does not expose standard fusion.
    "p5s": EditionApiCapabilities(0, False, False, False, "strikers_fusion"),
    "smt3": EditionApiCapabilities(2, False, False, False),
    "smt4": EditionApiCapabilities(4, False, False, False, "stateful_demon_fusion"),
    "smt4a": EditionApiCapabilities(4, False, False, False, "stateful_demon_fusion"),
    "smt5": EditionApiCapabilities(4, False, False, False, "stateful_demon_fusion"),
    "smt5v": EditionApiCapabilities(4, False, False, False, "stateful_demon_fusion"),
}


def edition_api_capabilities(edition: str) -> EditionApiCapabilities | None:
    return _EDITION_API_CAPABILITIES.get(edition)


# Bound input globally at the largest explicit profile; the route applies
# the stricter per-edition limit. Allow one lazy snapshot per defined edition
# on the single production DB binding, still bounded across other bindings.
MAX_API_INGREDIENTS = max(profile.max_ingredients for profile in _EDITION_API_CAPABILITIES.values())
SNAPSHOT_CACHE_CAPACITY = len(_EDITION_API_CAPABILITIES)
