"""Separate Persona 1 Demon Spell Card acquisition API schemas."""
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .schemas import Input, Label


class SpellCardGoal(Input):
    cards: list[Label] = Field(min_length=2, max_length=2)
    totem: Label | None = None


class _SourceRow(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_id: str


class SpellCardRow(_SourceRow):
    name: str
    name_ja: str
    order: str
    level: int
    transfers: list[str]
    areas: list[str]


class TotemRow(_SourceRow):
    result: str
    item: str
    ingredients: Annotated[list[str], Field(min_length=2, max_length=2)] | None


class SpellCardCatalog(BaseModel):
    model_config = ConfigDict(extra="forbid")
    cards: list[SpellCardRow]
    totems: list[TotemRow]


class SpellCardResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["found", "not_applicable", "unverified"]
    cards: list[str] = Field(min_length=2, max_length=2)
    totem: str | None
    result: str | None
    condition: str | None
    source_id: str | None
    basis: Literal["base_spell_cards"]

    @model_validator(mode="after")
    def verify_result_shape(self):
        if self.status == "found":
            if not self.result or not self.source_id:
                raise ValueError("A modeled card result requires a Persona and its source.")
        elif self.result is not None:
            raise ValueError("An unresolved card pair must not name a result.")
        return self


class SpellCardRecipePage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    recipes: list[SpellCardResult]
    total: int
    offset: int
    limit: int
    next_offset: int | None
    basis: Literal["base_spell_cards"]
