"""Offline importer invariants. Formula examples are tested in the API suite."""
import json
from copy import deepcopy
from unittest import TestCase

from . import import_royal as royal


class RoyalImportTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = royal.inputs()
        cls.snapshot = royal.build(cls.raw)
        cls.roster = {p["name"]: p for p in cls.snapshot["entities"]}
        cls.skills = {s["name"]: s for s in cls.snapshot["skills"]}
        cls.sources = {s["id"]: s for s in cls.snapshot["sources"]}

    def test_published_snapshot_reproduces_offline(self):
        published = json.loads(royal.TARGET.read_text(encoding="utf-8"))
        self.assertEqual(self.snapshot, published)
        self.assertEqual(len(self.roster), 232)
        self.assertEqual(len(self.skills), 525)
        self.assertEqual(len(self.snapshot["specials"]), 24)
        self.assertEqual(sum(bool(p["dlc"]) for p in self.roster.values()), 25)
        self.assertEqual(sum(bool(p["treasure"]) for p in self.roster.values()), 9)

    def test_per_record_provenance(self):
        self.assertEqual(len(self.sources), len(self.snapshot["sources"]))
        for p in self.roster.values():
            self.assertIn(p["name_ja_source_id"], self.sources)
            self.assertEqual(bool(p["condition"]), bool(p["condition_source_ids"]))
            for sid in p["condition_source_ids"]:
                self.assertIn(sid, self.sources)
        for row in [*self.roster.values(), *self.skills.values(),
                    *self.snapshot["specials"], self.snapshot["rules"]]:
            source = self.sources[row["source_id"]]
            self.assertTrue(source["url"].startswith("https://"))
            self.assertTrue(source["notes"] and source["imported"])
            self.assertEqual(source["status"] == "Conflicting", bool(source["conflicts"]))
        self.assertEqual(sum(s["status"] == "Conflicting" for s in self.sources.values()), 18)
        self.assertIn("Resist Confuse", self.sources[self.roster["Pixie"]["source_id"]]["conflicts"])

    def test_no_traits_in_skill_slots(self):
        self.assertEqual(sum(len(p["skills"]) for p in self.roster.values()), 1587)
        for p in self.roster.values():
            self.assertEqual(len(p["bonus_traits"]), 3 if p["treasure"] else 0)
            for s in p["skills"]:
                self.assertNotEqual(self.skills[s]["element"], "trait")
            for s in [p["trait"], *p["bonus_traits"]]:
                self.assertEqual(self.skills[s]["element"], "trait")
                self.assertFalse(self.skills[s]["transferable"])
        self.assertFalse(self.skills["Die For Me!"]["transferable"])
        self.assertTrue(self.skills["Eiha"]["transferable"])
        self.assertEqual(self.skills["Eiha"]["cost"], "4 SP")
        self.assertEqual(self.skills["Cleave"]["cost"], "6% HP")

    def test_cross_references_and_representative_records(self):
        # Atlus hero page and the Japanese Royal guide linked in README.
        self.assertEqual(self.roster["Arsène"]["name_ja"], "アルセーヌ")
        self.assertEqual(self.roster["Alice"]["name_ja"], "アリス")
        self.assertEqual(self.roster["Alice"]["stats"], [45, 61, 49, 54, 47])
        self.assertIn("Death Rank 10", self.roster["Alice"]["condition"])
        self.assertIn("Strength Rank 8", self.roster["Satanael"]["condition"])
        self.assertIn("New Game+", self.roster["Satanael"]["condition"])
        for recipe in self.snapshot["specials"]:
            self.assertTrue(self.roster[recipe["result"]]["special"])
            self.assertLessEqual(set(recipe["ingredients"]), self.roster.keys())
            self.assertEqual(len(set(recipe["ingredients"])), len(recipe["ingredients"]))

    def test_charts_have_no_invented_entries(self):
        rules = self.snapshot["rules"]
        self.assertEqual(len(rules["treasure"]), 24)
        self.assertEqual(sum(map(len, rules["treasure"].values())), 216)
        self.assertEqual(sum(map(len, rules["arcana"].values())), 522)
        self.assertNotIn("Chariot", rules["arcana"]["Judgement"])
        self.assertNotIn("fire", rules["inheritance"]["Ice"])
        self.assertNotIn("healing", rules["inheritance"]["Curse"])
        for a, row in rules["arcana"].items():
            for b, value in row.items():
                self.assertEqual(rules["arcana"][b][a], value)

    def test_bad_source_cannot_silently_change_a_recipe(self):
        raw = deepcopy(self.raw)
        raw["specialCombosRoyal"][0]["sources"] = ["Pixie", "Arsène"]
        with self.assertRaisesRegex(ValueError, "Special recipe mismatch"):
            royal.build(raw)

    def test_unmatched_data_requires_review(self):
        raw = deepcopy(self.raw)
        raw["personaMapRoyal"]["Pixie"]["level"] = 99
        with self.assertRaisesRegex(ValueError, "Core data mismatch for Pixie"):
            royal.build(raw)

    def test_bad_shift_cannot_silently_change_treasure_results(self):
        raw = deepcopy(self.raw)
        raw["rareCombosRoyal"]["Fool"][0] *= -1
        with self.assertRaisesRegex(ValueError, "Treasure chart conflict"):
            royal.build(raw)
