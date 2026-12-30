"""HTTP layer and database reader. Engines receive plain, version-specific data."""
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache
from typing import Annotated, Literal, Protocol, cast

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .catalog_models import (Edition, Entity, Game, LearnedSkill, Rules,
                             Skill, Source, SpecialRecipe)
from .db import get_db
from .edition_api import (
    MAX_API_INGREDIENTS, SNAPSHOT_CACHE_CAPACITY, Mechanics, edition_api_capabilities,
)
from .edition_metadata import (
    LEGACY_EDITION_IDS, has_edition_profile, validate_edition_metadata, validate_edition_runtime_rules,
)
from .fusion import Plan, PlanMode, Recipe, RoyalFusion
from .fusion_golden import GoldenFusion
from .fusion_p3 import Persona3Fusion
from .fusion_p3_legacy import Persona3FesFusion, Persona3PortableFusion
from .fusion_p4 import Persona4Fusion
from .fusion_reload import ReloadFusion
from .fusion_vanilla import VanillaFusion
from .fusion_strikers import StrikersFusion
from .fusion_smt3 import NocturneFusion
from .fusion_smt4 import SMT4Fusion
from .fusion_smt4a import SMT4AFusion
from .fusion_smt5 import SMT5Fusion
from .fusion_smt5v import SMT5VFusion
from .p1_metadata import validate_p1_content, validate_p1_runtime_rules
from .p2_metadata import validate_p2_content, validate_p2_runtime_rules
from .p5s_metadata import validate_strikers_content, validate_strikers_runtime_rules
from .schemas import Input, Label
from .security import require_same_origin
from .summoning_p2 import InnocentSinSummoning, EternalPunishmentSummoning
from .spell_card_schemas import SpellCardCatalog, SpellCardGoal, SpellCardRecipePage, SpellCardResult
from .spell_fusion_p1 import Persona1PS1SpellFusion, Persona1PSPSpellFusion
from .summoning_schemas import SummoningGoal, SummoningPlan, SummoningRequirements

router = APIRouter(prefix="/games", tags=["games"], dependencies=[Depends(require_same_origin)])
Db = Annotated[Session, Depends(get_db)]
ENGINES = {
    "p5r": RoyalFusion, "p5": VanillaFusion, "p3r": ReloadFusion,
    "p4g": GoldenFusion, "p4": Persona4Fusion, "p3": Persona3Fusion,
    "p3-fes": Persona3FesFusion, "p3p": Persona3PortableFusion,
    # Distinct title-level Tarot acquisition adapters, not fusion engines.
    "p2-is": InnocentSinSummoning, "p2-ep": EternalPunishmentSummoning,
    # Distinct PS1 (Japanese original) and PSP Spell Card acquisition adapters.
    "p1-ps1": Persona1PS1SpellFusion, "p1-psp": Persona1PSPSpellFusion,
    # Strikers uses its own target-selected fixed minimum-level recipes.
    "p5s": StrikersFusion,
    "smt3": NocturneFusion,
    "smt4": SMT4Fusion,
    "smt4a": SMT4AFusion,
    "smt5": SMT5Fusion,
    "smt5v": SMT5VFusion,
}


class CatalogAdapter(Protocol):
    by_name: dict[str, dict]


class StatefulDemonAdapter(CatalogAdapter, Protocol):
    """State is mandatory for recipes; do not use the stateless Persona API."""


class SummoningAdapter(CatalogAdapter, Protocol):
    material_cards: frozenset[str]

    def requirements(self, target: str) -> dict: ...

    def plan(self, target: str, tarot_count: int, free_count: int, material_cards: set[str]) -> dict: ...


class SpellCardAdapter(CatalogAdapter, Protocol):
    """Separate acquisition contract; demon cards never act as Persona inputs."""
    card_names: frozenset[str]
    totem_items: frozenset[str]

    def card_catalog(self) -> dict: ...

    def spell_fuse(self, cards: tuple[str, str], totem: str | None = None) -> dict: ...

    def recipe_page(self, target: str, offset: int, limit: int) -> dict: ...


class StrikersAdapter(CatalogAdapter, Protocol):
    """Fixed target-selected Persona fusion with explicit minimum levels."""
    acquisitions: Mapping[str, dict]

    def requirements(self, target: str) -> dict: ...

    def match(self, ingredients: tuple[str, ...], current_levels: tuple[int | None, ...] | None = None,
              target: str | None = None) -> dict: ...

    def plan(self, target: str, owned: dict[str, int | None], *, mode: PlanMode = "progression") -> dict: ...


class FusionAdapter(CatalogAdapter, Protocol):
    recipes: Mapping[str, Sequence[Recipe]]
    allowed: dict[str, list[str]]

    def fuse(self, ingredients: tuple[str, ...], level: int | None = None) -> Recipe | None: ...

    def optimize(self, target: str, owned: set[str], *, mode: PlanMode = "classic") -> Plan: ...


class CurrentLevelAdapter(FusionAdapter, Protocol):
    def fuse(self, ingredients: tuple[str, ...], level: int | None = None, *,
             current_levels: tuple[int, ...] | None = None) -> Recipe | None: ...


class PagedFusionAdapter(FusionAdapter, Protocol):
    def recipe_page(self, target: str, offset: int, limit: int) -> tuple[list[Recipe], int]: ...

    def preferred_recipe(self, target: str, owned: set[str], lineage: tuple[str, ...],
                         mode: PlanMode) -> tuple[Recipe | None, int]: ...


@dataclass(slots=True)
class Snapshot:
    public: dict
    # Historical member name retained for existing fusion clients/tests;
    # the explicit mechanics tag decides which contract may be used.
    fusion: FusionAdapter | SummoningAdapter | SpellCardAdapter | StrikersAdapter | StatefulDemonAdapter
    mechanics: Mechanics = "fusion"


SUMMONING_ONLY = "This edition uses Tarot summoning, not Persona fusion."
FUSION_ONLY = "This edition uses Persona fusion, not Tarot summoning."
SPELL_CARD_ONLY = "This edition uses Spell Card fusion, not Persona fusion."
SPELL_CARD_NOT_SUMMONING = "This edition uses Spell Card fusion, not Tarot summoning."
FUSION_NOT_SPELL_CARD = "This edition uses Persona fusion, not Spell Card fusion."
SUMMONING_NOT_SPELL_CARD = "This edition uses Tarot summoning, not Spell Card fusion."
STRIKERS_ONLY = "This edition uses fixed Strikers recipes, not standard Persona fusion."
STRIKERS_NOT_SUMMONING = "This edition uses fixed Strikers recipes, not Tarot summoning."
STRIKERS_NOT_SPELL_CARD = "This edition uses fixed Strikers recipes, not Spell Card fusion."
NOT_STRIKERS = "This edition does not use Strikers recipes."


def require_fusion(data: Snapshot) -> FusionAdapter:
    if data.mechanics == "stateful_demon_fusion":
        raise HTTPException(422, "This edition requires the state-aware demon fusion API.")
    if data.mechanics == "strikers_fusion":
        raise HTTPException(422, STRIKERS_ONLY)
    if data.mechanics == "spell_card_fusion":
        raise HTTPException(422, SPELL_CARD_ONLY)
    if data.mechanics != "fusion":
        raise HTTPException(422, SUMMONING_ONLY)
    return cast(FusionAdapter, data.fusion)


def require_summoning(data: Snapshot) -> SummoningAdapter:
    if data.mechanics == "strikers_fusion":
        raise HTTPException(422, STRIKERS_NOT_SUMMONING)
    if data.mechanics == "spell_card_fusion":
        raise HTTPException(422, SPELL_CARD_NOT_SUMMONING)
    if data.mechanics != "tarot_summoning":
        raise HTTPException(422, FUSION_ONLY)
    return cast(SummoningAdapter, data.fusion)


def require_spell_card(data: Snapshot) -> SpellCardAdapter:
    if data.mechanics == "strikers_fusion":
        raise HTTPException(422, STRIKERS_NOT_SPELL_CARD)
    if data.mechanics == "tarot_summoning":
        raise HTTPException(422, SUMMONING_NOT_SPELL_CARD)
    if data.mechanics != "spell_card_fusion":
        raise HTTPException(422, FUSION_NOT_SPELL_CARD)
    return cast(SpellCardAdapter, data.fusion)


def require_strikers(data: Snapshot) -> StrikersAdapter:
    if data.mechanics != "strikers_fusion":
        raise HTTPException(422, NOT_STRIKERS)
    return cast(StrikersAdapter, data.fusion)


def edition_available(edition: Edition | None, rules: Rules | None, db: Session) -> bool:
    """An edition needs its exact adapter, rules and its own validated profile."""
    if (edition is None or rules is None or edition.engine != edition.id
            or edition.id not in ENGINES or rules.version != edition.id
            or not has_edition_profile(edition.id)
            or edition_api_capabilities(edition.id) is None):
        return False
    if edition.id not in LEGACY_EDITION_IDS:
        try:
            metadata = validate_edition_metadata(
                edition.id, rules.data.get("metadata") if isinstance(rules.data, dict) else None,
            )
            capabilities = edition_api_capabilities(edition.id)
            assert capabilities is not None
            if capabilities.mechanics == "tarot_summoning":
                # These typed methods reference only this title's canonical
                # Personas, Arcana and source rows. No cross-title fallback.
                entity_arcanas = dict(db.execute(select(Entity.name, Entity.arcana).where(Entity.version == edition.id)).all())
                source_ids = set(db.scalars(select(Source.id).where(Source.version == edition.id)))
                validate_p2_runtime_rules(edition.id, rules.data, entity_arcanas=entity_arcanas, source_ids=source_ids)
                return True
            if capabilities.mechanics == "spell_card_fusion":
                entity_core = {name: (arcana, level) for name, arcana, level in db.execute(
                    select(Entity.name, Entity.arcana, Entity.level).where(Entity.version == edition.id)
                )}
                skill_names = set(db.scalars(select(Skill.name).where(Skill.version == edition.id)))
                source_ids = set(db.scalars(select(Source.id).where(Source.version == edition.id)))
                validate_p1_runtime_rules(edition.id, rules.data, entity_core=entity_core,
                                          skill_names=skill_names, source_ids=source_ids)
                return True
            if capabilities.mechanics == "strikers_fusion":
                entity_core = {name: (arcana, level) for name, arcana, level in db.execute(
                    select(Entity.name, Entity.arcana, Entity.level).where(Entity.version == edition.id)
                )}
                source_ids = set(db.scalars(select(Source.id).where(Source.version == edition.id)))
                validate_strikers_runtime_rules(rules.data, entity_core=entity_core, source_ids=source_ids)
                return True
            validate_edition_runtime_rules(edition.id, rules.data)
        except ValueError:
            return False
        return (
            db.get(Entity, {"version": edition.id, "name": metadata["default_persona"]}) is not None
            and db.get(Source, {"version": edition.id, "id": metadata["source_id"]}) is not None
        )
    return True


def read_snapshot(db: Session, game: str) -> Snapshot:
    edition = db.get(Edition, game)
    rules = db.get(Rules, game)
    if not edition_available(edition, rules, db):
        raise HTTPException(404, "This edition has no published dataset yet.")

    def rows(model):
        return db.scalars(select(model).where(model.version == game))

    entities = {
        e.name: dict(name=e.name, level=e.level, arcana=e.arcana, skills={},
                     source_id=e.source_id, **e.data)
        for e in rows(Entity)
    }
    for link in rows(LearnedSkill):
        entities[link.entity]["skills"][link.skill] = link.level
    ordered = sorted(entities.values(), key=lambda e: (e["level"], e["name"]))
    skills = sorted((dict(name=s.name, source_id=s.source_id, **s.data) for s in rows(Skill)),
                    key=lambda s: s["name"])
    sources = [dict(id=s.id, url=s.url, status=s.status, imported=s.imported,
                    notes=s.notes, conflicts=s.conflicts) for s in rows(Source)]
    specials = [dict(result=r.result, ingredients=r.ingredients) for r in rows(SpecialRecipe)]
    public = dict(entities=ordered, skills=skills, sources=sources)
    if game not in LEGACY_EDITION_IDS:
        try:
            public["metadata"] = validate_edition_metadata(
                game, rules.data.get("metadata"), entity_names=set(entities),
                source_ids={source["id"] for source in sources},
            )
        except ValueError:
            raise HTTPException(404, "This edition has no published dataset yet.") from None
    capabilities = edition_api_capabilities(game)
    assert capabilities is not None
    if capabilities.mechanics == "tarot_summoning":
        # Revalidate typed details/ranks and nested method sources when
        # materializing a persisted P2 catalog; fail closed if malformed.
        try:
            validate_p2_content(game, {
                "edition": game, "entities": ordered, "skills": skills, "sources": sources,
                "specials": specials, "rules": {**rules.data, "source_id": rules.source_id},
            }, {row["name"] for row in skills})
            adapter = ENGINES[edition.engine](ordered, skills, specials, rules.data)
        except (ValueError, KeyError, TypeError):
            raise HTTPException(404, "This edition has no published dataset yet.") from None
    elif capabilities.mechanics == "spell_card_fusion":
        # Source-bound operands, masks, ranks and rule references are checked
        # freshly when materializing this immutable P1 catalog.
        try:
            validate_p1_content(game, {
                "edition": game, "entities": ordered, "skills": skills, "sources": sources,
                "specials": specials, "rules": {**rules.data, "source_id": rules.source_id},
            }, {row["name"] for row in skills})
            adapter = ENGINES[edition.engine](ordered, skills, specials, rules.data)
        except (ValueError, KeyError, TypeError):
            raise HTTPException(404, "This edition has no published dataset yet.") from None
    elif capabilities.mechanics == "strikers_fusion":
        # Verify the separate collectible roster, native/combo references and
        # exact fixed minimum-level data before materializing a new cache.
        try:
            validate_strikers_content({
                "edition": game, "entities": ordered, "skills": skills, "sources": sources,
                "specials": specials, "rules": {**rules.data, "source_id": rules.source_id},
            }, {row["name"] for row in skills})
            adapter = ENGINES[edition.engine](ordered, skills, specials, rules.data)
        except (ValueError, KeyError, TypeError):
            raise HTTPException(404, "This edition has no published dataset yet.") from None
    else:
        try:
            adapter = ENGINES[edition.engine](ordered, skills, specials, rules.data)
        except (ValueError, KeyError, TypeError):
            if game not in {"smt3", "smt4", "smt4a", "smt5", "smt5v"}:
                raise
            raise HTTPException(404, "This edition has no published dataset yet.") from None
    return Snapshot(public, adapter, capabilities.mechanics)


@lru_cache(maxsize=SNAPSHOT_CACHE_CAPACITY)
def _published(bind, game: str) -> Snapshot:
    # Immutable until the API worker is restarted after a successful seed.
    with Session(bind) as db:
        return read_snapshot(db, game)


def snapshot(game: str, db: Db) -> Snapshot:
    return _published(db.get_bind(), game)


Dataset = Annotated[Snapshot, Depends(snapshot)]


CurrentLevel = Annotated[int, Field(ge=1, le=99, strict=True)]


class Combination(Input):
    ingredients: list[Label] = Field(min_length=2, max_length=MAX_API_INGREDIENTS)
    level: int | None = Field(default=None, ge=1, le=99, strict=True)
    current_levels: list[CurrentLevel] | None = Field(default=None, min_length=3, max_length=3)


class Goal(Input):
    target: Label
    owned: list[Label] = Field(max_length=1000)
    mode: PlanMode = "classic"


class PreferredGoal(Goal):
    lineage: list[Label] = Field(min_length=1, max_length=256)


@dataclass(slots=True)
class RecipePage:
    recipes: list[Recipe]
    total: int
    offset: int
    limit: int
    next_offset: int | None
    basis: Literal["base_levels"] = "base_levels"


@dataclass(slots=True)
class PreferredRecipe:
    recipe: Recipe | None
    eligible_total: int
    basis: Literal["base_levels"] = "base_levels"


@router.get("")
def games(db: Db) -> list[dict]:
    query = (select(Edition, Game.series, Rules)
             .join(Game, Game.id == Edition.game_id)
             .outerjoin(Rules, Rules.version == Edition.id)
             .order_by(Edition.id))
    return [dict(id=e.id, title=e.title, series=series,
                 available=edition_available(e, rules, db))
            for e, series, rules in db.execute(query)]


@router.get("/{game}/catalog")
def catalog(data: Dataset) -> dict:
    return data.public


@router.post("/{game}/fuse")
def fuse(game: str, data: Dataset, body: Combination) -> Recipe:
    engine = require_fusion(data)
    ingredients = tuple(body.ingredients)
    capabilities = edition_api_capabilities(game)
    if capabilities is None or (
        len(ingredients) > capabilities.max_ingredients
        or body.level is not None and not capabilities.scalar_level
        or body.current_levels is not None and (
            not capabilities.current_levels or len(ingredients) != 3 or body.level is not None
        )
    ):
        raise HTTPException(422, "Invalid request data.")
    if capabilities.current_levels:
        try:
            result = cast(CurrentLevelAdapter, engine).fuse(
                ingredients, current_levels=tuple(body.current_levels) if body.current_levels is not None else None,
            )
        except ValueError as error:
            detail = str(error)
            if detail not in {
                "Current levels apply only to ordinary three-Persona fusion.",
                "Current levels cannot be lower than base levels.",
                "This fusion result is not yet verified.",
            }:
                detail = "Invalid request data."
            raise HTTPException(422, detail) from None
    else:
        result = engine.fuse(ingredients, body.level)
    if not result:
        raise HTTPException(422, "No fusion for these ingredients at this level.")
    return result


def require_target(data: Dataset, target: Annotated[str, Query(min_length=1, max_length=120)]):
    engine = require_fusion(data)
    if target not in engine.by_name:
        raise HTTPException(404, "Persona not found in this edition.")
    return target


Target = Annotated[str, Depends(require_target)]


@router.get("/{game}/recipes")
def recipes(game: str, data: Dataset, target: Target,
            offset: Annotated[int, Query(ge=0)] = 0,
            limit: Annotated[int, Query(ge=1, le=200)] = 100) -> list[Recipe] | RecipePage:
    engine = require_fusion(data)
    capabilities = edition_api_capabilities(game)
    if capabilities is None:
        raise HTTPException(422, "Invalid request data.")
    if not capabilities.paged_recipes:
        # Legacy clients receive the same complete ordered array.
        return list(engine.recipes[target])
    rows, total = cast(PagedFusionAdapter, engine).recipe_page(target, offset, limit)
    if total < 0 or len(rows) != min(limit, max(0, total - offset)):
        raise RuntimeError("Invalid recipe page from adapter.")
    next_offset = offset + len(rows) if offset + len(rows) < total else None
    return RecipePage(rows, total, offset, limit, next_offset)


@router.post("/{game}/recipes/preferred")
def preferred_recipe(game: str, data: Dataset, body: PreferredGoal) -> PreferredRecipe:
    engine = require_fusion(data)
    capabilities = edition_api_capabilities(game)
    if (capabilities is None or not capabilities.paged_recipes
            or body.lineage[-1] != body.target or len(set(body.lineage)) != len(body.lineage)):
        raise HTTPException(422, "Invalid request data.")
    if not {body.target, *body.owned, *body.lineage} <= engine.by_name.keys():
        raise HTTPException(422, "Unknown Persona in this edition.")
    recipe, eligible_total = cast(PagedFusionAdapter, engine).preferred_recipe(
        body.target, set(body.owned), tuple(body.lineage), body.mode,
    )
    if eligible_total < 0 or (recipe is None) != (eligible_total == 0):
        raise RuntimeError("Invalid preferred recipe from adapter.")
    return PreferredRecipe(recipe, eligible_total)


@router.get("/{game}/allowed-skills")
def allowed_skills(data: Dataset, target: Target) -> list[str]:
    engine = require_fusion(data)
    if isinstance(engine, NocturneFusion) and data.public["metadata"].get("smt3_advanced") == "stateful_v1":
        options = engine.inheritance_advanced.options(target)
        return sorted({r["skill"] for r in options["native"] + options["possible"]}, key=str.casefold)
    return engine.allowed[target]


@router.post("/{game}/optimize")
def optimize(data: Dataset, body: Goal) -> Plan:
    engine = require_fusion(data)
    if not {body.target, *body.owned} <= engine.by_name.keys():
        raise HTTPException(422, "Unknown Persona in this edition.")
    try:
        return engine.optimize(body.target, set(body.owned), mode=body.mode)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@router.get("/{game}/summoning", response_model=SummoningRequirements)
def summoning(data: Dataset, target: Annotated[str, Query(min_length=1, max_length=120)]) -> dict:
    engine = require_summoning(data)
    if target not in engine.by_name:
        raise HTTPException(404, "Persona not found in this edition.")
    return engine.requirements(target)


@router.post("/{game}/summoning-plan", response_model=SummoningPlan)
def summoning_plan(data: Dataset, body: SummoningGoal) -> dict:
    engine = require_summoning(data)
    if body.target not in engine.by_name:
        raise HTTPException(422, "Unknown Persona in this edition.")
    if not set(body.material_cards) <= engine.material_cards:
        raise HTTPException(422, "Unknown material card in this edition.")
    return engine.plan(body.target, body.tarot_count, body.free_count, set(body.material_cards))


@router.get("/{game}/spell-cards", response_model=SpellCardCatalog)
def spell_cards(data: Dataset) -> dict:
    return require_spell_card(data).card_catalog()


def _verify_spell_result(data: Snapshot, engine: SpellCardAdapter, raw: dict,
                         cards: tuple[str, str], totem: str | None) -> SpellCardResult:
    value = SpellCardResult.model_validate(raw)
    if (sorted(value.cards) != sorted(cards) or value.totem != totem
            or not set(value.cards) <= engine.card_names
            or value.totem is not None and value.totem not in engine.totem_items
            or value.result is not None and value.result not in engine.by_name
            or value.source_id is not None and value.source_id not in {row["id"] for row in data.public["sources"]}):
        raise ValueError("Invalid card fusion result")
    return value


@router.post("/{game}/spell-fuse", response_model=SpellCardResult)
def spell_fuse(data: Dataset, body: SpellCardGoal) -> SpellCardResult:
    engine = require_spell_card(data)
    if not set(body.cards) <= engine.card_names:
        raise HTTPException(422, "Unknown Spell Card in this edition.")
    if body.totem is not None and body.totem not in engine.totem_items:
        raise HTTPException(422, "Unknown Totem item in this edition.")
    cards = (body.cards[0], body.cards[1])
    try:
        return _verify_spell_result(data, engine, engine.spell_fuse(cards, body.totem), cards, body.totem)
    except (ValueError, KeyError, TypeError):
        raise HTTPException(500, "Spell Card fusion could not be verified.") from None


@router.get("/{game}/spell-recipes", response_model=SpellCardRecipePage)
def spell_recipes(data: Dataset, target: Annotated[str, Query(min_length=1, max_length=120)],
                  offset: Annotated[int, Query(ge=0)] = 0,
                  limit: Annotated[int, Query(ge=1, le=200)] = 100) -> SpellCardRecipePage:
    engine = require_spell_card(data)
    if target not in engine.by_name:
        raise HTTPException(404, "Persona not found in this edition.")
    try:
        page = SpellCardRecipePage.model_validate(engine.recipe_page(target, offset, limit))
        if (page.total < 0 or page.offset != offset or page.limit != limit
                or len(page.recipes) != min(limit, max(0, page.total - offset))
                or page.next_offset != (offset + len(page.recipes) if offset + len(page.recipes) < page.total else None)):
            raise ValueError("Invalid Spell Card recipe page")
        for row in page.recipes:
            cards = (row.cards[0], row.cards[1])
            if row.status != "found" or row.result != target:
                raise ValueError("Invalid Spell Card reverse recipe")
            replay = _verify_spell_result(data, engine, engine.spell_fuse(cards, row.totem), cards, row.totem)
            if replay != row:
                raise ValueError("Spell Card reverse recipe could not be replayed")
        return page
    except (ValueError, KeyError, TypeError):
        raise HTTPException(500, "Spell Card fusion could not be verified.") from None


def validate_record(db: Session, game: str, kind: str, entity: str, payload: dict) -> None:
    try:
        data = snapshot(game, db)
    except HTTPException as error:
        raise HTTPException(422, "Choose an available edition.") from error
    if entity not in data.fusion.by_name:
        raise HTTPException(422, "Unknown Persona in this edition.")
    if kind not in {"plan", "build"}:
        return
    if data.mechanics == "stateful_demon_fusion":
        # Save only specifications, not a purported executable stateful route.
        # The current game state is deliberately requested again on recalculation.
        if kind == "plan" and not set(payload["owned"]) <= data.fusion.by_name.keys():
            raise HTTPException(422, "Unknown ingredient.")
        if kind == "build":
            allowed = set(data.fusion.by_name[entity]["skills"]) | {
                row["name"] for row in data.public["skills"] if row.get("transferable") is True
            }
            if not set(payload["skills"]) <= allowed:
                raise HTTPException(422, "A skill is unavailable for this Persona.")
        return
    fusion = require_fusion(data)
    if kind == "build" and game == "smt3":
        if data.public["metadata"].get("smt3_advanced") != "stateful_v1":
            raise HTTPException(422, "This edition does not support skill build plans.")
        options = fusion.inheritance_advanced.options(entity)
        allowed = {r["skill"] for r in options["native"] + options["possible"]}
        if not set(payload["skills"]) <= allowed:
            raise HTTPException(422, "A skill is unavailable for this Persona.")
        return
    if kind == "plan" and not set(payload["owned"]) <= fusion.by_name.keys():
        raise HTTPException(422, "Unknown ingredient.")
    if kind == "build" and set(payload["skills"]).difference(fusion.allowed[entity]):
        raise HTTPException(422, "A skill is unavailable for this Persona.")
