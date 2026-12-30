"""Source-only clone bootstrap and byte-verified import orchestration.

These tests need no game snapshot content. The separate manifest verifier
tests use synthetic bytes; real snapshot tests stay private.
"""
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import Mock
import sys

import pytest
from alembic import command
from alembic.config import Config
from app import catalog, db as database_module, security, seed as loader, snapshot_manifest
from app.catalog_models import Edition, Entity, Rules, Skill, Source, SpecialRecipe
from app.db import get_db, make_engine
from app.main import app
from app.models import Record, User
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

BACKEND = Path(__file__).resolve().parents[1]
ORIGIN = "https://compendium.example"


def cli(monkeypatch, *args):
    monkeypatch.setattr(sys, "argv", ["app.seed", *map(str, args)])
    loader.main()


@pytest.fixture
def database(tmp_path, monkeypatch):
    engine = make_engine(f"sqlite:///{(tmp_path / 'source-only.db').as_posix()}")
    monkeypatch.setattr(database_module, "engine", engine)
    command.upgrade(Config(str(BACKEND / "alembic.ini")), "head")
    sessions = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(loader, "SessionLocal", sessions)
    def test_db():
        with sessions() as db:
            yield db
    monkeypatch.setitem(app.dependency_overrides, get_db, test_db)
    monkeypatch.setattr(security, "limiter", security.RateLimiter())
    monkeypatch.setattr(security, "COOKIE_SECURE", True)
    monkeypatch.setattr(security, "ALLOWED_ORIGINS", {ORIGIN})
    catalog._published.cache_clear()
    try:
        yield sessions
    finally:
        catalog._published.cache_clear()
        engine.dispose()


def test_catalog_only_boot_without_any_dataset_and_preserves_existing_rows(database, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(loader, "DATA_DIR", tmp_path / "does-not-exist")
    monkeypatch.setattr(loader, "seed", Mock(side_effect=AssertionError("Registry-only seed touched data.")))
    monkeypatch.setattr(snapshot_manifest, "read_verified_snapshot", Mock(side_effect=AssertionError("Unexpected data read.")))
    cli(monkeypatch, "--catalog-only")
    assert capsys.readouterr().out.strip() == "Edition catalog initialized."
    with database() as db:
        editions = db.scalars(select(Edition)).all()
        assert len(editions) == 18 and all(row.engine is None for row in editions)
        for model in (Entity, Skill, Source, Rules, SpecialRecipe, User, Record):
            assert db.scalar(select(func.count()).select_from(model)) == 0
    with TestClient(app, base_url=ORIGIN, headers={"X-Velvet":"1", "Origin":ORIGIN}) as client:
        rows = client.get("/api/games").json()
        assert len(rows) == 18 and not any(row["available"] for row in rows)
        assert client.get("/api/games/p5r/catalog").status_code == 404
        assert client.get("/api/demo").json()["synthetic"] is True
        registered = client.post("/api/auth/register", json={
            "email":"fixture@example.com","display_name":"Fixture","password":"synthetic-test-password",
        })
        assert registered.status_code == 201
        owner = registered.json()["id"]
        assert client.patch("/api/me", json={"preferences":{"game":"p5r"}}, headers={"X-Velvet-Expected-User":owner}).status_code == 422
        assert client.post("/api/records", json={"game":"p5r","kind":"owned","entity":"Fixture"},
                           headers={"X-Velvet-Expected-User":owner}).status_code == 422
        # Simulate previously maintained *unpublished* local source content.
        # Registry-only startup may not alter it or the account.
        with database.begin() as db:
            db.get(Edition, "p5r").engine = "unpublished-test-marker"
            db.add(Source(version="p5r", id="synthetic-local-source", url="",
                          imported="", status="Partial", notes="", conflicts=""))
            db.flush()
            db.add(Rules(version="p5r", source_id="synthetic-local-source", data={"fixture":True}))
        cli(monkeypatch, "--catalog-only")
        assert capsys.readouterr().out.strip() == "Edition catalog initialized."
        assert client.get("/api/me").json()["id"] == owner
        assert not any(row["available"] for row in client.get("/api/games").json())
        with database() as db:
            assert db.get(Edition, "p5r").engine == "unpublished-test-marker"
            assert db.get(Rules, "p5r").data == {"fixture":True}
            assert db.get(User, owner) is not None
    assert loader.seed.mock_calls == [] and snapshot_manifest.read_verified_snapshot.mock_calls == []


@pytest.mark.parametrize("args", [
    ("--catalog-only","--edition","p5r"), ("--catalog-only","--path","anything"),
    ("--catalog-only","--snapshot-dir","anything"), ("--snapshot-dir","anything"),
    ("--snapshot-dir","anything","--edition","p5r","--path","elsewhere"),
    ("--snapshot-dir","anything","--edition","p5r","--edition","p5r"),
    ("--snapshot-dir","anything","--edition","unknown"),
])
def test_invalid_public_cli_never_opens_database(monkeypatch, args):
    db = Mock()
    monkeypatch.setattr(loader, "SessionLocal", db)
    with pytest.raises(SystemExit) as denied:
        cli(monkeypatch, *args)
    assert denied.value.code == 2 and db.mock_calls == []


def test_snapshot_directory_preflights_every_edition_before_sql_and_uses_same_objects(monkeypatch, tmp_path):
    events = []
    objects = {"p5r": {"edition":"p5r","fixture":"first"}, "p5": {"edition":"p5","fixture":"second"}}
    def read(edition, folder):
        assert folder == tmp_path
        events.append(("read", edition))
        return objects[edition]
    def validate(data, edition, adapter):
        assert data is objects[edition] and adapter is catalog.ENGINES[edition]
        events.append(("validate", edition))
    def write(session, data, edition):
        assert session is marker and data is objects[edition]
        events.append(("write", edition))
    marker = object()
    @contextmanager
    def begin():
        events.append(("begin", None))
        yield marker
        events.append(("commit", None))
    sessions = Mock()
    sessions.begin.side_effect = begin
    monkeypatch.setattr(loader, "SessionLocal", sessions)
    monkeypatch.setattr(snapshot_manifest, "read_verified_snapshot", read)
    monkeypatch.setattr(loader, "_validate_seed_data", validate)
    monkeypatch.setattr(loader, "_write_validated_data", write)
    monkeypatch.setattr(loader, "seed", Mock(side_effect=AssertionError("Verified import re-read legacy data.")))
    cli(monkeypatch, "--snapshot-dir", tmp_path, "--edition", "p5r", "--edition", "p5")
    assert events == [("read","p5r"),("validate","p5r"),("read","p5"),("validate","p5"),
                      ("begin",None),("write","p5r"),("write","p5"),("commit",None)]
    assert loader.seed.mock_calls == []

    events.clear()
    sessions.reset_mock()
    def second_invalid(edition, folder):
        events.append(("read", edition))
        if edition == "p5":
            raise ValueError("Snapshot fingerprint mismatch.")
        return objects[edition]
    monkeypatch.setattr(snapshot_manifest, "read_verified_snapshot", second_invalid)
    with pytest.raises(SystemExit) as denied:
        cli(monkeypatch, "--snapshot-dir", tmp_path, "--edition", "p5r", "--edition", "p5")
    assert denied.value.code == 2
    assert events == [("read","p5r"),("validate","p5r"),("read","p5")] and sessions.mock_calls == []
