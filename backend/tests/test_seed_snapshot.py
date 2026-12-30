"""Edition identity and seeding safety, using only an ephemeral SQLite database."""
import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.catalog_models import Entity, LearnedSkill, Rules, Skill, Source, SpecialRecipe
from app.db import Base, make_engine
from app.models import Record, User
from app.seed import ROYAL, seed


class SeedSnapshotTests(TestCase):
    def test_published_snapshot_has_royal_marker(self):
        data = json.loads(ROYAL.read_text(encoding="utf-8"))
        self.assertEqual(data["edition"], "p5r")

    def test_rejects_missing_or_foreign_marker_before_sql(self):
        data = json.loads(ROYAL.read_text(encoding="utf-8"))
        legacy = {key: value for key, value in data.items() if key != "edition"}
        variants = [
            legacy,
            {**data, "edition": "p5"},
            {**data, "edition": "smt5"},
            {**data, "edition": ""},
            {**data, "edition": None},
            {**data, "edition": 5},
            [],
        ]
        for snapshot in variants:
            path = Mock(spec=Path)
            path.read_text.return_value = json.dumps(snapshot)
            db = Mock(spec=Session)
            with self.subTest(edition=snapshot.get("edition") if isinstance(snapshot, dict) else None):
                with self.assertRaisesRegex(ValueError, "Expected p5r snapshot edition"):
                    seed(db, path)
                self.assertEqual(db.mock_calls, [])

    def test_royal_reseed_is_idempotent_and_preserves_other_rows(self):
        engine = make_engine("sqlite:///:memory:")
        self.addCleanup(engine.dispose)
        Base.metadata.create_all(engine)
        catalog_models = (Entity, Skill, LearnedSkill, SpecialRecipe, Source, Rules)

        def rows(db):
            return {
                model.__tablename__: sorted(
                    json.dumps(dict(row), ensure_ascii=False, sort_keys=True)
                    for row in db.execute(
                        select(model.__table__).where(model.version == "p5r")
                    ).mappings()
                )
                for model in catalog_models
            }

        with Session(engine) as db, db.begin():
            seed(db)
            before = rows(db)
            self.assertEqual(
                {table: len(entries) for table, entries in before.items()},
                {
                    "entities": 232,
                    "skills": 525,
                    "entity_skills": 1587,
                    "special_recipes": 24,
                    "sources": 34,
                    "fusion_rules": 1,
                },
            )
            # Artificial rows for an unpublished edition and a disposable user.
            db.add(Source(version="p5", id="test-only", url="https://example.invalid",
                          imported="2000-01-01", status="Unverified", notes="", conflicts=""))
            db.add(User(id="seed-test-user", email="seed@example.invalid",
                        password_hash="test-only", display_name="Seed Test"))
            db.flush()
            db.add(Record(id="seed-test-record", user_id="seed-test-user", game="p5r",
                          kind="owned", entity="Alice"))

        with Session(engine) as db, db.begin():
            seed(db)
            self.assertEqual(rows(db), before)
            self.assertIsNotNone(db.get(Source, ("p5", "test-only")))
            self.assertEqual(db.get(User, "seed-test-user").display_name, "Seed Test")
            self.assertEqual(db.get(Record, "seed-test-record").entity, "Alice")
