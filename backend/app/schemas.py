"""The public account contract. Unknown keys cannot change ownership."""

from typing import Annotated, Literal, TypedDict

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    StrictBool,
    StringConstraints,
    field_validator,
    model_validator,
)

from .fusion import PlanMode


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


DisplayName = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=50, pattern=r"^[^\x00-\x1f]+$"
    ),
]
Game = Annotated[str, StringConstraints(pattern=r"^[a-z0-9-]{1,32}$")]
Label = Annotated[str, StringConstraints(min_length=1, max_length=120, pattern=r"^[^\x00-\x1f]+$")]
Title = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=100, pattern=r"^[^\x00-\x1f]*$")
]
Kind = Literal["owned", "favorite", "pin", "goal", "plan", "build"]
PayloadEntries = Annotated[list[Label], Field(max_length=1000)]


class Payload(TypedDict, total=False):
    """The record kind determines which of these optional keys may be stored."""

    __pydantic_config__ = ConfigDict(extra="forbid", hide_input_in_errors=True)
    skills: PayloadEntries
    owned: PayloadEntries
    mode: PlanMode


class Credentials(Input):
    email: EmailStr
    password: SecretStr = Field(min_length=10, max_length=128)

    @field_validator("email")
    @classmethod
    def normalized_email(cls, value: str) -> str:
        value = value.lower()
        if len(value) > 254:
            raise ValueError("Invalid email")
        return value


class Registration(Credentials):
    display_name: DisplayName


class Patch(Input):
    @model_validator(mode="after")
    def require_changes(self):
        if not self.model_fields_set or any(
            getattr(self, field) is None for field in self.model_fields_set
        ):
            raise ValueError("Supply at least one changed field without nulls")
        return self


Locale = Literal["en", "ru", "ja", "ko"]


class Preferences(Input):
    theme: Literal["game", "velvet"] = "game"
    sound: StrictBool = False
    volume: float = Field(default=0.5, ge=0, le=1, strict=True)
    game: Game = "p5r"
    # Unset accounts have no persisted language; the client chooses its fallback.
    locale: Locale | None = Field(default=None, exclude_if=lambda value: value is None)

    @field_validator("locale", mode="before", json_schema_input_type=Locale)
    @classmethod
    def locale_without_null(cls, value):
        if value is None:
            raise ValueError("Choose a supported language.")
        return value


class ProfilePatch(Patch):
    display_name: DisplayName | None = None
    preferences: Preferences | None = None


class Profile(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    display_name: str
    preferences: Preferences


class RecordInput(Input):
    game: Game
    kind: Kind
    entity: Label
    title: Title = ""
    payload: Payload = Field(default_factory=dict)
    pinned: StrictBool = False


class RecordPatch(Patch):
    pinned: StrictBool | None = None
    title: Title | None = None
    payload: Payload | None = None


class RecordView(RecordInput):
    model_config = ConfigDict(from_attributes=True)

    id: str
