"""Version-scoped, public reference data. Loaded atomically by app.seed."""
from sqlalchemy import (JSON, CheckConstraint, ForeignKey, ForeignKeyConstraint,
                        Index, String, Text)
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class Game(Base):
    __tablename__ = "games"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    title: Mapped[str] = mapped_column(String(100))
    series: Mapped[str] = mapped_column(String(48))


class Edition(Base):
    __tablename__ = "game_versions"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    game_id: Mapped[str] = mapped_column(ForeignKey("games.id"), index=True)
    title: Mapped[str] = mapped_column(String(100))
    engine: Mapped[str | None] = mapped_column(String(32))


class Source(Base):
    __tablename__ = "sources"
    version: Mapped[str] = mapped_column(ForeignKey("game_versions.id"), primary_key=True)
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    url: Mapped[str] = mapped_column(Text)
    imported: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(16))
    notes: Mapped[str] = mapped_column(Text)
    conflicts: Mapped[str] = mapped_column(Text)
    __table_args__ = (
        CheckConstraint("status IN ('Verified','Unverified','Partial','Conflicting')",
                        name="ck_source_status"),
    )


class Sourced:
    version: Mapped[str] = mapped_column(String(32), primary_key=True)
    source_id: Mapped[str] = mapped_column(String(80))


def source_reference():
    return ForeignKeyConstraint(["version", "source_id"], ["sources.version", "sources.id"])


class Entity(Sourced, Base):
    __tablename__ = "entities"
    name: Mapped[str] = mapped_column(String(120), primary_key=True)
    arcana: Mapped[str] = mapped_column(String(48))
    level: Mapped[int]
    data: Mapped[dict] = mapped_column(JSON)
    __table_args__ = (
        source_reference(),
        CheckConstraint("level > 0", name="ck_entity_level"),
        Index("ix_entity_arcana_level", "version", "arcana", "level"),
    )


class Skill(Sourced, Base):
    __tablename__ = "skills"
    name: Mapped[str] = mapped_column(String(120), primary_key=True)
    data: Mapped[dict] = mapped_column(JSON)
    __table_args__ = (source_reference(),)


class LearnedSkill(Base):
    __tablename__ = "entity_skills"
    version: Mapped[str] = mapped_column(String(32), primary_key=True)
    entity: Mapped[str] = mapped_column(String(120), primary_key=True)
    skill: Mapped[str] = mapped_column(String(120), primary_key=True)
    level: Mapped[int]
    __table_args__ = (
        ForeignKeyConstraint(["version", "entity"], ["entities.version", "entities.name"]),
        ForeignKeyConstraint(["version", "skill"], ["skills.version", "skills.name"]),
        CheckConstraint("level >= 0", name="ck_skill_level"),
        Index("ix_learned_skill", "version", "skill"),
    )


class SpecialRecipe(Sourced, Base):
    __tablename__ = "special_recipes"
    result: Mapped[str] = mapped_column(String(120), primary_key=True)
    ingredients: Mapped[list[str]] = mapped_column(JSON)
    __table_args__ = (
        source_reference(),
        ForeignKeyConstraint(["version", "result"], ["entities.version", "entities.name"]),
    )


class Rules(Sourced, Base):
    __tablename__ = "fusion_rules"
    data: Mapped[dict] = mapped_column(JSON)
    __table_args__ = (source_reference(),)
