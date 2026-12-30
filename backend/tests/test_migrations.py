"""Exercise the actual Alembic chain on an ephemeral database only."""

from pathlib import Path

from alembic import command
from alembic.config import Config
from app import db
from sqlalchemy import inspect


def test_upgrade_matches_models_and_rolls_back(tmp_path, monkeypatch):
    engine = db.make_engine(f"sqlite:///{(tmp_path / 'migration.db').as_posix()}")
    monkeypatch.setattr(db, "engine", engine)
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    try:
        command.upgrade(config, "head")
        tables = set(inspect(engine).get_table_names())
        assert {"users", "sessions", "records", "entities", "game_versions"} <= tables
        command.check(config)
        command.downgrade(config, "base")
        assert set(inspect(engine).get_table_names()) <= {"alembic_version"}
        command.upgrade(config, "head")
        assert tables == set(inspect(engine).get_table_names())
    finally:
        engine.dispose()
