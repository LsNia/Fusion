"""Stateless, bounded skill-build route API and independent witness verification."""
from collections import Counter
from dataclasses import dataclass
from threading import BoundedSemaphore
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import Field, field_validator

from .catalog import Db, Snapshot, require_fusion, snapshot
from .edition_api import edition_api_capabilities
from .fusion import PlanMode
from .fusion_build import BuildNode, BuildRoute, plan_build
from .schemas import Input, Label
from .security import require_same_origin
from .skill_route_profile import skill_route_profile


router = APIRouter(prefix="/games", tags=["games"], dependencies=[Depends(require_same_origin)])
_slots = BoundedSemaphore(1)
_MAX_CERTIFICATE_NODES = 128
_NO_STORE = {"Cache-Control": "no-store"}

BuildStatus = Literal["found", "incomplete", "unsupported", "not_found"]
BuildReason = Literal[
    "search_limit", "scope_limited", "skill_unavailable", "no_native_donor",
    "native_capacity", "no_route_in_model",
]
UnmetReason = Literal[
    "search_limit", "scope_limited", "skill_unavailable", "no_native_donor",
    "native_capacity", "no_route_in_model", "not_searched",
]


class BuildGoal(Input):
    target: Label
    wanted: list[Label] = Field(min_length=1, max_length=8)
    owned: list[Label] = Field(default_factory=list, max_length=1000)
    mode: PlanMode = "progression"

    @field_validator("wanted", "owned")
    @classmethod
    def distinct_names(cls, values: list[str]) -> list[str]:
        if len(set(values)) != len(values):
            raise ValueError("Supply distinct entries.")
        return values


@dataclass(slots=True)
class UnmetSkill:
    skill: str
    reason: UnmetReason


@dataclass(frozen=True, slots=True)
class BuildSource:
    url: str
    label: str


@dataclass(slots=True)
class BuildResponse:
    status: BuildStatus
    reason: BuildReason | None
    target: str
    wanted: list[str]
    achieved: list[str]
    unmet: list[UnmetSkill]
    mode: PlanMode
    final_id: int | None
    nodes: list[BuildNode]
    operations: int
    missing: list[str]
    selection: Literal["manual_eligibility", "randomized_eligibility"]
    basis: Literal["base_recipes_actual_levels"]
    scope: Literal["ordinary_native_donor"]
    assumptions: list[str]
    limitations: list[str]
    sources: list[BuildSource]


# Curated edition-specific citations from data/skill_inheritance_reference.json.
# These are source names/URLs, not arbitrary fields supplied by a caller.
_SOURCES = {
    "p5": (
        BuildSource("https://www.omoteura.com/persona5/fusion-persona-rule.html", "Persona 5 fusion rules (Omoteura)"),
        BuildSource("https://spwiki.net/persona5/wikis/272.html", "Persona 5 inheritance guide (SPWiki)"),
    ),
    "p5r": (
        BuildSource("https://omoteura.com/persona5/the-royal/velvet-room-guillotine.html", "Persona 5 Royal fusion rules (Omoteura)"),
        BuildSource("https://game-kouryaku.info/p5royal/persona_keisyou.html", "Persona 5 Royal inheritance guide (Game Kouryaku)"),
    ),
    "p3r": (
        BuildSource("https://w.atwiki.jp/wiki10_persona3/pages/450.html", "Persona 3 Reload inheritance table (ATWiki)"),
        BuildSource("https://aqiu384.github.io/megaten-database/p3r/combat.html", "Persona 3 Reload combat data (Megaten Database)"),
    ),
    "p4g": (
        BuildSource("https://privespa.org/p4g/manual/gousei.html", "Persona 4 Golden fusion guide (Privespa)"),
        BuildSource("https://gamefaqs.gamespot.com/vita/641695-persona-4-golden/answers/628772-how-does-the-number-of-skills-you-inherit-work",
                    "Persona 4 Golden inheritance discussion (GameFAQs)"),
    ),
    "p4": (
        BuildSource("https://w.atwiki.jp/persona4/pages/115.html", "Persona 4 PS2 fusion experiments (ATWiki)"),
        BuildSource("https://sisui-arc.hatenablog.com/entry/20080917/p1", "Persona 4 PS2 firsthand inheritance report"),
    ),
    "p3": (
        BuildSource("https://w.atwiki.jp/wiki10_persona3/pages/63.html", "Persona 3 PS2 fusion guide (ATWiki)"),
        BuildSource("https://gamefaqs.gamespot.com/ps2/932312-shin-megami-tensei-persona-3/faqs/51356",
                    "Persona 3 PS2 2007 inheritance guide (GameFAQs)"),
    ),
    "p3-fes": (
        BuildSource("https://w.atwiki.jp/wiki10_persona3/pages/373.html", "Persona 3 FES inheritance table (ATWiki)"),
        BuildSource("https://gamefaqs.gamespot.com/boards/937269-shin-megami-tensei-persona-3-fes/64502197",
                    "Persona 3 FES PS2 inheritance report (GameFAQs)"),
    ),
    "p3p": (
        BuildSource("https://gamefaqs.gamespot.com/psp/971508-shin-megami-tensei-persona-3-portable/answers/213641-fusion-after-learned-all-the-skills",
                    "Persona 3 Portable PSP inheritance discussion (GameFAQs)"),
        BuildSource("https://gamefaqs.gamespot.com/boards/971508-shin-megami-tensei-persona-3-portable/61719819",
                    "Persona 3 Portable inheritance threshold report (GameFAQs)"),
    ),
}


_ASSUMPTIONS = (
    "species_marks_only", "native_training", "known_retained_skills_only", "documented_unlocks_assumed",
)
_LIMITATIONS = (
    "other_acquisition_not_modeled", "fusion_bonus_levels_not_modeled", "save_conditions_not_verified",
    "level_variants_not_enumerated",
)


def _limitations(game: str) -> list[str]:
    profile = skill_route_profile(game)
    return [
        *_LIMITATIONS,
        *(["capacity_lower_bound"] if profile and profile.count_basis == "distinct_eligible_known" else []),
        *(["unverified_recipes_excluded"] if profile and profile.unverified_recipes else []),
        *(["randomized_selection_not_simulated"] if profile and profile.randomized else []),
    ]


def _response(game: str, goal: BuildGoal, status: BuildStatus, reason: BuildReason | None,
              achieved: list[str], unmet: list[UnmetSkill], final_id: int | None = None,
              nodes: list[BuildNode] | None = None, operations: int = 0,
              missing: list[str] | None = None) -> BuildResponse:
    profile = skill_route_profile(game)
    return BuildResponse(
        status, reason, goal.target, list(goal.wanted), achieved, unmet, goal.mode,
        final_id, nodes or [], operations, missing or [],
        "randomized_eligibility" if profile and profile.randomized else "manual_eligibility",
        "base_recipes_actual_levels", "ordinary_native_donor", list(_ASSUMPTIONS), _limitations(game),
        list(_SOURCES.get(game, ())),
    )


def _requested_skill_restrictions(game: str, data: Snapshot, goal: BuildGoal,
                                  skills: dict[str, dict]) -> dict[str, UnmetReason]:
    """The old global allowed-skills list is not proof of a natural acquisition."""
    engine = data.fusion
    target_native = set(engine.by_name[goal.target]["skills"])
    profile = skill_route_profile(game)
    _require(profile is not None)
    natural_donors = {
        name for row in engine.by_name.values()
        if row["name"] not in profile.excluded_donors
        for name in row["skills"]
    }
    restrictions = {}
    for skill in goal.wanted:
        if skill in target_native:
            continue
        if skill not in natural_donors:
            restrictions[skill] = "no_native_donor"
        elif (skill not in engine.allowed[goal.target] or not skills[skill]["transferable"]
              or skills[skill]["unique"]):
            restrictions[skill] = "skill_unavailable"
    return restrictions


class InvalidCertificate(ValueError):
    """The output cannot be shown as a verified skill witness."""


def _require(condition: bool) -> None:
    if not condition:
        raise InvalidCertificate("Build certificate rejected.")


def _unique(values: list[str]) -> set[str]:
    _require(isinstance(values, list) and all(isinstance(value, str) for value in values))
    unique = set(values)
    _require(len(values) == len(unique))
    return unique


def _capacity_limit(game: str, initial: set[str], eligible: set[str],
                    child_skills: list[set[str]]) -> tuple[int, str, int, int, bool]:
    """Recompute the evidence counts and source-bounded cap independently."""
    profile = skill_route_profile(game)
    _require(profile is not None)
    occupied = sum(map(len, child_skills))
    basis = profile.count_basis
    conservative = basis == "distinct_eligible_known"
    counted = len(eligible - initial) if conservative else occupied
    cap = max(limit for threshold, limit in profile.thresholds if counted >= threshold)
    return max(0, min(cap, 8 - len(initial), len(eligible))), basis, counted, occupied, conservative


def verify_certificate(game: str, data: Snapshot, goal: BuildGoal, route: BuildRoute,
                       skill_rows: dict[str, dict]) -> list[str]:
    """Verify every occurrence, source, training level, consumed input and fusion.

    The search can be heuristic; only a replayable certificate earns found.
    Known-held sets need not enumerate all possible in-game filler skills.
    """
    engine = data.fusion
    profile = skill_route_profile(game)
    _require(profile is not None)
    _require(route.target == goal.target and route.wanted == goal.wanted and route.mode == goal.mode)
    _require(route.basis == "base_recipes_actual_levels" and route.randomized is profile.randomized)
    _require(route.status in {"found", "incomplete", "not_found", "unsupported"})
    _require(type(route.operations) is int and 0 <= route.operations <= _MAX_CERTIFICATE_NODES)
    _require(isinstance(route.nodes, list) and len(route.nodes) <= _MAX_CERTIFICATE_NODES)
    if not route.nodes:
        # A bounded search without a witness does not prove a global negative.
        # Only a finite, independently checked native-capacity upper bound
        # can establish not_found in the declared ordinary-fusion model.
        if route.status == "not_found":
            row = engine.by_name[goal.target]
            non_native = set(goal.wanted) - row["skills"].keys()
            innate = sum(level <= row["level"] for level in row["skills"].values())
            proven = (len(non_native) > 8 - innate
                      or profile.ordinary_dyad_cap is not None and not row["special"]
                      and len(non_native) > profile.ordinary_dyad_cap)
            _require(route.reason == "native_capacity" and proven)
        else:
            _require(route.status == "incomplete" and route.reason in {"search_limit", "scope_limited", "native_capacity"})
        _require(route.final_id is None and route.operations == 0 and not route.missing)
        return []

    _require(route.status in {"found", "incomplete"})
    _require((route.status == "found" and route.reason is None)
             or (route.status == "incomplete" and route.reason in {"search_limit", "scope_limited", "native_capacity"}))
    _require(type(route.final_id) is int and route.final_id == len(route.nodes))

    nodes: dict[int, BuildNode] = {}
    held_by_id: dict[int, set[str]] = {}
    consumed = Counter()
    acquired = []
    operations = 0
    for position, node in enumerate(route.nodes, 1):
        _require(type(node.id) is int and node.id == position and node.persona in engine.by_name)
        _require(node.origin in {"owned", "acquire", "fusion"})
        row = engine.by_name[node.persona]
        native = row["skills"]
        _require(type(node.level) is int and row["level"] <= node.level <= 99)
        _require(node.level in {row["level"], *native.values()})
        _require(isinstance(node.initial_skills, list) and len(node.initial_skills) <= 8
                 and isinstance(node.skills, list) and len(node.skills) <= 8
                 and isinstance(node.native, list) and len(node.native) <= 8
                 and isinstance(node.transfers, list) and len(node.transfers) <= 8)
        initial = _unique(node.initial_skills)
        held = _unique(node.skills)
        _require(initial == {skill for skill, level in native.items() if level <= row["level"]})
        _require(len(held) <= 8 and len(initial) <= 8)
        _require(held <= set(engine.allowed[node.persona]) and held <= skill_rows.keys() and initial <= skill_rows.keys())
        known_native = set()
        for learned in node.native:
            skill = learned.skill
            _require(skill not in known_native and skill in native)
            _require(type(learned.learned_at) is int and learned.learned_at == native[skill]
                     and learned.learned_at <= node.level and skill in held)
            known_native.add(skill)
        _require(known_native == held & native.keys())
        _require(isinstance(node.ingredients, list) and len(node.ingredients) <= 12
                 and all(type(identifier) is int and identifier in nodes for identifier in node.ingredients))
        _require(len(node.ingredients) == len(set(node.ingredients)))
        _require(type(node.capacity) is int and 0 <= node.capacity <= 8)
        if node.origin != "fusion":
            _require(not node.ingredients and node.recipe is None and not node.transfers)
            _require(node.capacity == 0 and node.capacity_evidence is None)
            _require(held == known_native)
            if node.origin == "owned":
                _require(node.persona in goal.owned)
            else:
                _require(not row["special"] and node.persona not in goal.owned)
                # A non-owned root with modeled fusion recipes must be fused,
                # not silently turned into a free acquisition alternative.
                if position == route.final_id:
                    _require(not engine.recipes[node.persona])
                acquired.append(node.persona)
        else:
            operations += 1
            _require(node.recipe is not None and node.capacity_evidence is not None and len(node.ingredients) >= 2)
            children = [nodes[identifier] for identifier in node.ingredients]
            child_skills = [held_by_id[identifier] for identifier in node.ingredients]
            parts = tuple(child.persona for child in children)
            _require(node.recipe.ingredients == parts and node.recipe.result == node.persona)
            for identifier, child in zip(node.ingredients, children, strict=True):
                consumed[identifier] += 1
                _require(consumed[identifier] == 1)
                if goal.mode == "progression" and child.origin != "owned":
                    _require(engine.by_name[child.persona]["level"] < row["level"])

            if profile.treasure_scalar and node.recipe.kind == "treasure":
                ordinary = [child for child in children if not engine.by_name[child.persona]["treasure"]]
                _require(len(ordinary) == 1)
                replay = engine.fuse(parts, level=ordinary[0].level)
            elif profile.current_triples and node.recipe.kind == "normal" and len(parts) == 3:
                replay = engine.fuse(parts, current_levels=tuple(child.level for child in children))
            else:
                replay = engine.fuse(parts)
            _require(replay is not None and replay == node.recipe)

            # The search only uses transferable donor skills that are not
            # native to the result. A native-exclusive skill cannot be a filler.
            union = set().union(*child_skills)
            eligible = union & (set(engine.allowed[node.persona]) - native.keys())
            _require(all(skill_rows[name]["transferable"] and not skill_rows[name]["unique"] for name in eligible))
            cap, basis, counted, occupied, conservative = _capacity_limit(game, initial, eligible, child_skills)
            evidence = node.capacity_evidence
            _require(node.capacity == cap and evidence.basis == basis
                     and type(evidence.input_occupied_count) is int and evidence.input_occupied_count == occupied
                     and type(evidence.counted_skills) is int and evidence.counted_skills == counted
                     and type(evidence.result_innate_count) is int and evidence.result_innate_count == len(initial)
                     and evidence.conservative is conservative)
            inherited = set()
            for transfer in node.transfers:
                _require(type(transfer.from_id) is int and transfer.from_id in node.ingredients)
                _require(transfer.skill in held_by_id[transfer.from_id] and transfer.skill in eligible
                         and transfer.skill not in inherited)
                inherited.add(transfer.skill)
            _require(len(inherited) <= cap and len(initial | inherited) <= 8)
            _require(held <= known_native | inherited)

        nodes[node.id] = node
        held_by_id[node.id] = held

    # Every acquired/owned/fused occurrence except the final one is consumed
    # once. No unrelated nodes, reuse, or forward reference can be a witness.
    _require(all(consumed[node.id] == (0 if node.id == route.final_id else 1) for node in route.nodes))
    _require(nodes[route.final_id].persona == goal.target and operations == route.operations and acquired == route.missing)
    achieved = [skill for skill in goal.wanted if skill in held_by_id[route.final_id]]
    _require(bool(achieved) and (len(achieved) == len(goal.wanted)) == (route.status == "found"))
    return achieved


@router.post("/{game}/optimize-build")
def optimize_build(game: str, db: Db, body: BuildGoal, response: Response) -> BuildResponse:
    response.headers["Cache-Control"] = "no-store"
    capabilities = edition_api_capabilities(game)
    if capabilities is not None and capabilities.mechanics != "fusion":
        # Preserve unavailable-edition 404, but never queue a known nonfusion
        # acquisition title for the modern bounded Persona search.
        require_fusion(snapshot(game, db))
    # Acquire before loading a cold dense index. Never queue another costly
    # build-search worker or leave background work alive after a timeout.
    if not _slots.acquire(blocking=False):
        raise HTTPException(503, "Build planner is busy. Try again shortly.",
                            headers={**_NO_STORE, "Retry-After": "2"})
    try:
        data = snapshot(game, db)
        engine = require_fusion(data)
        if skill_route_profile(game) is None:
            return _response(game, body, "unsupported", "scope_limited", [],
                             [UnmetSkill(skill, "scope_limited") for skill in body.wanted])
        if not {body.target, *body.owned} <= engine.by_name.keys():
            raise HTTPException(422, "Unknown Persona in this edition.", headers=_NO_STORE)
        skill_rows = {row["name"]: row for row in data.public["skills"]}
        if not set(body.wanted) <= skill_rows.keys():
            raise HTTPException(422, "Unknown skill in this edition.", headers=_NO_STORE)
        restricted = _requested_skill_restrictions(game, data, body, skill_rows)
        if restricted:
            reason = "no_native_donor" if "no_native_donor" in restricted.values() else "skill_unavailable"
            return _response(game, body, "unsupported", reason, [],
                             [UnmetSkill(skill, restricted.get(skill, "not_searched")) for skill in body.wanted])
        try:
            route = plan_build(engine, game, body.target, body.wanted, set(body.owned), mode=body.mode)
            achieved = verify_certificate(game, data, body, route, skill_rows)
        except (ValueError, TypeError, KeyError, AttributeError, IndexError, RuntimeError):
            # Unknown or inconsistent internals are not exposed as user-visible
            # source statements, private strings or successful certificates.
            raise HTTPException(500, "Build route could not be verified.", headers=_NO_STORE) from None
        unmet = [UnmetSkill(skill, route.reason or "scope_limited") for skill in body.wanted if skill not in achieved]
        return _response(game, body, route.status, route.reason, achieved, unmet, route.final_id,
                         route.nodes, route.operations, route.missing)
    finally:
        _slots.release()
