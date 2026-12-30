"""The stateless, source-limited Persona 2 Tarot acquisition contract."""
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .schemas import Input, Label


CardCount = Annotated[int, Field(ge=0, le=999, strict=True)]


class SummoningGoal(Input):
    target: Label
    tarot_count: CardCount
    free_count: CardCount
    material_cards: list[Label] = Field(default_factory=list, max_length=100)

    @field_validator("material_cards")
    @classmethod
    def distinct_cards(cls, values: list[str]) -> list[str]:
        if len(set(values)) != len(values):
            raise ValueError("Supply distinct entries.")
        return values


class _Method(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_id: str


class TarotMethod(_Method):
    kind: Literal["tarot"]
    arcana: str
    count: int
    material_card: str | None
    condition: str | None


class StoryMethod(_Method):
    kind: Literal["story"]
    condition: str


class MutationMethod(_Method):
    kind: Literal["mutation"]
    from_: str = Field(alias="from")
    condition: str | None


class UnknownMethod(_Method):
    kind: Literal["unknown"]
    condition: str


SummoningMethod = Annotated[TarotMethod | StoryMethod | MutationMethod | UnknownMethod, Field(discriminator="kind")]


class SummoningRequirements(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target: str
    methods: list[SummoningMethod]


class SummoningPlan(SummoningRequirements):
    arcana: str | None
    required_tarot: int | None
    direct_tarot_used: int | None
    free_tarot_used: int | None
    missing_tarot: int | None
    material_required: str | None
    material_present: bool | None
    status: Literal["card_requirements_met", "missing_cards", "not_applicable", "unverified"]
    basis: Literal["card_requirements_only"]
