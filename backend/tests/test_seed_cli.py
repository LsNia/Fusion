"""The seed CLI selects exact editions and commits all requested snapshots atomically."""

import json
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest
from alembic import command
from alembic.config import Config
from app import catalog, db, seed as loader
from app.catalog_models import Edition, Entity, Rules, Source
from app.fusion_golden import GoldenFusion
from app.fusion_reload import ReloadFusion
from app.fusion_vanilla import VanillaFusion
from app.models import Record, User
from sqlalchemy import event, func, select
from sqlalchemy.orm import sessionmaker

BACKEND = Path(__file__).resolve().parents[1]


@pytest.fixture
def database(tmp_path, monkeypatch):
    engine = db.make_engine(f"sqlite:///{(tmp_path / 'seed_cli.db').as_posix()}")
    try:
        # Use the real migration chain, not the user's database or create_all.
        monkeypatch.setattr(db, "engine", engine)
        command.upgrade(Config(str(BACKEND / "alembic.ini")), "head")
        sessions = sessionmaker(bind=engine, expire_on_commit=False)
        monkeypatch.setattr(loader, "SessionLocal", sessions)
        yield engine, sessions
    finally:
        catalog._published.cache_clear()
        engine.dispose()


def cli(monkeypatch, *args):
    monkeypatch.setattr(sys, "argv", ["app.seed", *args])
    loader.main()


def count_entities(session, edition):
    return session.scalar(select(func.count()).select_from(Entity).where(Entity.version == edition))


def test_cli_default_single_and_explicit_dual_import(database, monkeypatch, capsys):
    _, sessions = database
    assert catalog.ENGINES["p5"] is VanillaFusion

    cli(monkeypatch)
    assert capsys.readouterr().out.strip() == "p5r snapshot imported."
    with sessions.begin() as session:
        assert count_entities(session, "p5r") == 232
        assert count_entities(session, "p5") == 0
        assert session.get(Edition, "p5").engine is None
        assert session.get(Rules, "p5") is None

    # Existing one-edition options continue to work, including a custom path.
    cli(monkeypatch, "--edition", "p5r", "--path", str(loader.ROYAL))
    assert capsys.readouterr().out.strip() == "p5r snapshot imported."
    cli(monkeypatch, "--path", str(loader.ROYAL))
    assert capsys.readouterr().out.strip() == "p5r snapshot imported."

    cli(monkeypatch, "--edition", "p5r", "--edition", "p5")
    assert capsys.readouterr().out.splitlines() == [
        "p5r snapshot imported.", "p5 snapshot imported.",
    ]
    with sessions.begin() as session:
        assert count_entities(session, "p5r") == 232
        assert count_entities(session, "p5") == 210
        assert session.get(Edition, "p5r").engine == "p5r"
        assert session.get(Edition, "p5").engine == "p5"
        assert session.get(Rules, "p5r") is not None
        assert session.get(Rules, "p5") is not None
        assert isinstance(catalog.read_snapshot(session, "p5").fusion, VanillaFusion)

    # A legacy Royal-only import must never unpublish a separately seeded edition.
    cli(monkeypatch)
    assert capsys.readouterr().out.strip() == "p5r snapshot imported."
    cli(monkeypatch, "--edition", "p5")
    assert capsys.readouterr().out.strip() == "p5 snapshot imported."
    with sessions.begin() as session:
        assert session.get(Edition, "p5").engine == "p5"
        assert count_entities(session, "p5") == 210
        assert session.get(Edition, "p5r").engine == "p5r"
        assert count_entities(session, "p5r") == 232


def test_cli_rejects_bad_selection_before_opening_transaction(monkeypatch, capsys):
    sessions = Mock()
    monkeypatch.setattr(loader, "SessionLocal", sessions)
    monkeypatch.delitem(catalog.ENGINES, "p5", raising=False)
    for args, message in (
        (("--edition", "p5r", "--edition", "p5r"), "Specify each edition only once."),
        (("--edition", "p5r", "--edition", "smt-future"), "No registered adapter for edition smt-future"),
        (("--edition", "p5r", "--edition", "p5"), "No registered adapter for edition p5"),
        (("--edition", "p5r", "--edition", "p5", "--path", "unused.json"),
         "--path requires exactly one edition."),
    ):
        with pytest.raises(SystemExit) as error:
            cli(monkeypatch, *args)
        assert error.value.code == 2
        assert message in capsys.readouterr().err
        assert sessions.mock_calls == []


def test_dual_cli_rolls_back_first_edition_if_second_fails(database, tmp_path, monkeypatch, capsys):
    engine, sessions = database
    cli(monkeypatch)
    capsys.readouterr()
    snapshot = json.loads(loader.ROYAL.read_text(encoding="utf-8"))
    source_id = snapshot["sources"][0]["id"]
    saved_note = snapshot["sources"][0]["notes"]
    with sessions.begin() as session:
        session.add(User(id="seed-cli-user", email="seed-cli@example.invalid",
                         password_hash="fixture", display_name="Seed CLI"))
        session.flush()
        session.add(Record(id="seed-cli-record", user_id="seed-cli-user",
                           game="p5r", kind="owned", entity="Alice"))

    candidates = tmp_path / "snapshots"
    candidates.mkdir()
    snapshot["sources"][0]["notes"] = "Temporary transaction rollback probe"
    (candidates / "p5r.json").write_text(json.dumps(snapshot, ensure_ascii=False), encoding="utf-8")
    (candidates / "p5.json").write_text(json.dumps({"edition": "p5r"}), encoding="utf-8")
    monkeypatch.setattr(loader, "DATA_DIR", candidates)
    assert catalog.ENGINES["p5"] is VanillaFusion

    inserts = []

    def observe_insert(_conn, _cursor, statement, _params, _context, _executemany):
        if statement.lstrip().upper().startswith("INSERT INTO SOURCES"):
            inserts.append(True)

    # Prove the first import really issued writes before the second was rejected.
    event.listen(engine, "before_cursor_execute", observe_insert)
    try:
        with pytest.raises(ValueError, match="Expected p5 snapshot edition"):
            cli(monkeypatch, "--edition", "p5r", "--edition", "p5")
    finally:
        event.remove(engine, "before_cursor_execute", observe_insert)

    assert inserts
    assert "snapshot imported" not in capsys.readouterr().out
    with sessions.begin() as session:
        assert session.get(Source, ("p5r", source_id)).notes == saved_note
        assert count_entities(session, "p5r") == 232
        assert count_entities(session, "p5") == 0
        assert session.get(Edition, "p5").engine is None
        assert session.get(Rules, "p5") is None
        assert session.get(User, "seed-cli-user").display_name == "Seed CLI"
        assert session.get(Record, "seed-cli-record").entity == "Alice"


def test_triple_cli_atomic_and_legacy_default_preserves_reload(database, tmp_path, monkeypatch, capsys):
    engine, sessions = database
    assert catalog.ENGINES["p3r"] is ReloadFusion
    cli(monkeypatch, "--edition", "p5r", "--edition", "p5", "--edition", "p3r")
    assert capsys.readouterr().out.splitlines() == [
        "p5r snapshot imported.", "p5 snapshot imported.", "p3r snapshot imported.",
    ]
    with sessions.begin() as session:
        assert count_entities(session, "p5r") == 232
        assert count_entities(session, "p5") == 210
        assert count_entities(session, "p3r") == 194
        assert session.get(Edition, "p3r").engine == "p3r"
        assert isinstance(catalog.read_snapshot(session, "p3r").fusion, ReloadFusion)
        metadata = session.get(Rules, "p3r").data["metadata"]

    # Single-edition legacy invocation does not change Reload publication.
    cli(monkeypatch)
    assert capsys.readouterr().out.strip() == "p5r snapshot imported."
    with sessions.begin() as session:
        assert count_entities(session, "p3r") == 194
        assert session.get(Rules, "p3r").data["metadata"] == metadata
        assert session.get(Edition, "p3r").engine == "p3r"

    candidates = tmp_path / "triple_snapshots"
    candidates.mkdir()
    original_notes = {}
    for version in ("p5r", "p5"):
        snapshot = json.loads((loader.DATA_DIR / f"{version}.json").read_text(encoding="utf-8"))
        source = snapshot["sources"][0]
        original_notes[version] = (source["id"], source["notes"])
        source["notes"] = "Temporary transaction rollback probe " + version
        (candidates / f"{version}.json").write_text(json.dumps(snapshot, ensure_ascii=False), encoding="utf-8")
    (candidates / "p3r.json").write_text(json.dumps({"edition": "p5"}), encoding="utf-8")
    monkeypatch.setattr(loader, "DATA_DIR", candidates)

    inserts = []

    def observe_insert(_conn, _cursor, statement, _params, _context, _executemany):
        if statement.lstrip().upper().startswith("INSERT INTO SOURCES"):
            inserts.append(True)

    # Prove both earlier imports issued writes before the third was rejected.
    event.listen(engine, "before_cursor_execute", observe_insert)
    try:
        with pytest.raises(ValueError, match="Expected p3r snapshot edition"):
            cli(monkeypatch, "--edition", "p5r", "--edition", "p5", "--edition", "p3r")
    finally:
        event.remove(engine, "before_cursor_execute", observe_insert)

    assert len(inserts) >= 2
    assert "snapshot imported" not in capsys.readouterr().out
    with sessions.begin() as session:
        for version, (source_id, saved_note) in original_notes.items():
            assert session.get(Source, (version, source_id)).notes == saved_note
            assert session.get(Edition, version).engine == version
        assert count_entities(session, "p3r") == 194
        assert session.get(Edition, "p3r").engine == "p3r"
        assert session.get(Rules, "p3r").data["metadata"] == metadata


def test_four_edition_cli_atomic_and_legacy_default_preserves_golden(database, tmp_path, monkeypatch, capsys):
    engine, sessions = database
    editions = ("p5r", "p5", "p3r", "p4g")
    counts = dict(zip(editions, (232, 210, 194, 205), strict=True))
    args = tuple(value for edition in editions for value in ("--edition", edition))
    assert catalog.ENGINES["p4g"] is GoldenFusion

    cli(monkeypatch, *args)
    assert capsys.readouterr().out.splitlines() == [f"{edition} snapshot imported." for edition in editions]
    with sessions.begin() as session:
        for edition, count in counts.items():
            assert count_entities(session, edition) == count
            assert session.get(Edition, edition).engine == edition
            assert session.get(Rules, edition) is not None
        assert isinstance(catalog.read_snapshot(session, "p4g").fusion, GoldenFusion)
        metadata = session.get(Rules, "p4g").data["metadata"]
        session.add(User(id="golden-cli-user", email="golden-cli@example.invalid",
                         password_hash="fixture", display_name="Golden CLI"))
        session.flush()
        session.add(Record(id="golden-cli-record", user_id="golden-cli-user",
                           game="p4g", kind="owned", entity="Izanagi"))

    # No-argument import remains Royal-only; it must never unpublish Golden.
    cli(monkeypatch)
    assert capsys.readouterr().out.strip() == "p5r snapshot imported."
    with sessions.begin() as session:
        assert count_entities(session, "p4g") == 205
        assert session.get(Edition, "p4g").engine == "p4g"
        assert session.get(Rules, "p4g").data["metadata"] == metadata

    candidates = tmp_path / "four_snapshots"
    candidates.mkdir()
    original_notes = {}
    for edition in editions[:-1]:
        snapshot = json.loads((loader.DATA_DIR / f"{edition}.json").read_text(encoding="utf-8"))
        source = snapshot["sources"][0]
        original_notes[edition] = (source["id"], source["notes"])
        source["notes"] = "Temporary transaction rollback probe " + edition
        (candidates / f"{edition}.json").write_text(json.dumps(snapshot, ensure_ascii=False), encoding="utf-8")
    (candidates / "p4g.json").write_text(json.dumps({"edition": "p5r"}), encoding="utf-8")
    monkeypatch.setattr(loader, "DATA_DIR", candidates)

    inserts = []

    def observe_insert(_conn, _cursor, statement, _params, _context, _executemany):
        if statement.lstrip().upper().startswith("INSERT INTO SOURCES"):
            inserts.append(True)

    # Prove all three earlier imports issued writes before the fourth was rejected.
    event.listen(engine, "before_cursor_execute", observe_insert)
    try:
        with pytest.raises(ValueError, match="Expected p4g snapshot edition"):
            cli(monkeypatch, *args)
    finally:
        event.remove(engine, "before_cursor_execute", observe_insert)

    assert len(inserts) >= 3
    assert "snapshot imported" not in capsys.readouterr().out
    with sessions.begin() as session:
        for edition, count in counts.items():
            assert count_entities(session, edition) == count
            assert session.get(Edition, edition).engine == edition
        for edition, (source_id, saved_note) in original_notes.items():
            assert session.get(Source, (edition, source_id)).notes == saved_note
        assert session.get(Rules, "p4g").data["metadata"] == metadata
        assert session.get(User, "golden-cli-user").display_name == "Golden CLI"
        assert session.get(Record, "golden-cli-record").entity == "Izanagi"
