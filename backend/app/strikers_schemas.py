"""Separate Persona 5 Strikers fixed-minimum recipe and cascade contracts."""
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .schemas import Input, Label


STRIKERS_MAX_INGREDIENTS = 5
STRIKERS_MAX_NODES = 1024
StrikersLevel = Annotated[int, Field(ge=1, le=99, strict=True)]
LevelDelta = Annotated[int, Field(ge=0, le=98, strict=True)]
NodeId = Annotated[int, Field(ge=1, le=STRIKERS_MAX_NODES, strict=True)]
StrikersMode = Literal["classic", "progression"]


class StrikersMatchGoal(Input):
    ingredients: list[Label] = Field(min_length=2, max_length=STRIKERS_MAX_INGREDIENTS)
    current_levels: list[StrikersLevel | None] | None = Field(default=None, min_length=2, max_length=STRIKERS_MAX_INGREDIENTS)
    target: Label | None = None

    @model_validator(mode="after")
    def aligned_levels(self):
        if (len(set(self.ingredients)) != len(self.ingredients)
                or self.current_levels is not None and len(self.ingredients) != len(self.current_levels)):
            raise ValueError("Supply distinct materials and aligned levels.")
        return self


class OwnedStrikersPersona(Input):
    name: Label
    current_level: StrikersLevel | None = None


class StrikersPlanGoal(Input):
    target: Label
    owned: list[OwnedStrikersPersona] = Field(default_factory=list, max_length=67)
    mode: StrikersMode = "progression"

    @model_validator(mode="after")
    def distinct_owned(self):
        if len({row.name for row in self.owned}) != len(self.owned):
            raise ValueError("Supply distinct Personas.")
        return self


class _Response(BaseModel):
    model_config = ConfigDict(extra="forbid")


class StrikersIngredient(_Response):
    name: str
    min_level: StrikersLevel


class StrikersRecipe(_Response):
    result: str
    ingredients: list[StrikersIngredient] = Field(min_length=2, max_length=STRIKERS_MAX_INGREDIENTS)
    condition: str | None
    source_id: str


class StrikersRequirements(_Response):
    target: str
    recipes: list[StrikersRecipe]
    basis: Literal["verified_fixed_recipes"]


class StrikersLevelCheck(StrikersIngredient):
    current_level: StrikersLevel | None
    missing_levels: LevelDelta | None


class StrikersMatchRecipe(_Response):
    recipe: StrikersRecipe
    level_status: Literal["met", "missing", "unknown"]
    checks: list[StrikersLevelCheck] = Field(min_length=2, max_length=STRIKERS_MAX_INGREDIENTS)


class StrikersMatch(_Response):
    status: Literal["matches", "no_verified_recipe"]
    recipes: list[StrikersMatchRecipe]
    basis: Literal["verified_fixed_recipes"]


class StrikersPlanNode(_Response):
    id: NodeId
    persona: str
    origin: Literal["owned", "acquire", "fusion"]
    base_level: StrikersLevel
    required_level: StrikersLevel
    current_level: StrikersLevel | None
    training_from_base: LevelDelta
    training_levels: LevelDelta | None
    ingredients: list[NodeId] = Field(max_length=STRIKERS_MAX_INGREDIENTS)
    recipe: StrikersRecipe | None
    area: str | None


class StrikersPlan(_Response):
    target: str
    mode: StrikersMode
    status: Literal["found", "already_owned", "no_verified_route", "incomplete"]
    reason: Literal["progression_restricted", "source_limited", "search_limit"] | None
    nodes: list[StrikersPlanNode] = Field(max_length=STRIKERS_MAX_NODES)
    root_id: NodeId | None
    missing: list[NodeId] = Field(max_length=STRIKERS_MAX_NODES)
    operations: Annotated[int, Field(ge=0, le=STRIKERS_MAX_NODES, strict=True)]
    basis: Literal["verified_fixed_recipes"]
