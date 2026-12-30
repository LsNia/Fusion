"""Offline and edition-local invariants for the original P5 candidate."""
import json
from copy import deepcopy
from unittest import TestCase

from . import import_vanilla as p5


class VanillaImportTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = p5.inputs()
        cls.snapshot = p5.build(cls.raw)
        cls.roster = {p["name"]: p for p in cls.snapshot["entities"]}
        cls.skills = {s["name"]: s for s in cls.snapshot["skills"]}
        cls.sources = {s["id"]: s for s in cls.snapshot["sources"]}

    def test_published_candidate_reproduces_offline(self):
        published = json.loads(p5.TARGET.read_text(encoding="utf-8"))
        self.assertEqual(self.snapshot, published)
        self.assertEqual(published["edition"], "p5")
        self.assertEqual(len(self.roster), 210)
        self.assertEqual(len(self.skills), 358)
        self.assertEqual(len(published["specials"]), 21)
        self.assertEqual(sum(p["dlc"] for p in self.roster.values()), 18)
        self.assertEqual(sum(p["treasure"] for p in self.roster.values()), 8)
        self.assertEqual(sum(len(p["skills"]) for p in self.roster.values()), 1420)
        self.assertEqual(sum(s["transferable"] for s in self.skills.values()), 325)

    def test_original_only_labels_and_no_traits(self):
        for name in ("Raoul", "Orichalcum", "Izanagi-no-Okami"):
            self.assertNotIn(name, self.roster)
        self.assertTrue(all(not p["trait"] and not p["bonus_traits"] for p in self.roster.values()))
        self.assertEqual(len({p["name_ja"] for p in self.roster.values()}), 210)
        self.assertEqual(self.roster["Arsène"]["name_ja"], "アルセーヌ")
        self.assertEqual(self.roster["Izanagi Picaro"]["name_ja"], "イザナギ・賊神")
        self.assertEqual(self.roster["Alice"]["level"], 79)
        self.assertEqual(self.roster["Alice"]["skills"]["Die For Me!"], 81)
        self.assertEqual(self.roster["Alice"]["stats"], [43, 59, 40, 57, 45])
        self.assertEqual(self.roster["Abaddon"]["level"], 74)
        self.assertEqual(self.roster["Vasuki"]["arcana"], "Hanged")
        self.assertNotIn("Faith", self.snapshot["rules"]["arcana"])
        self.assertNotIn("Councillor", self.snapshot["rules"]["arcana"])

    def test_every_reference_is_local_and_nonempty(self):
        self.assertEqual(len(self.sources), len(self.snapshot["sources"]))
        rows = [*self.roster.values(), *self.skills.values(),
                *self.snapshot["specials"], self.snapshot["rules"]]
        for row in rows:
            self.assertIn(row["source_id"], self.sources)
        for row in self.roster.values():
            self.assertIn(row["name_ja_source_id"], self.sources)
            self.assertEqual(bool(row["condition"]), bool(row["condition_source_ids"]))
            self.assertLessEqual(set(row["condition_source_ids"]), self.sources.keys())
            self.assertLessEqual(set(row["skills"]), self.skills.keys())
        for s in self.sources.values():
            self.assertTrue(s["url"].startswith("https://"))
            self.assertTrue(s["notes"] and s["imported"])
            self.assertEqual(s["status"] == "Conflicting", bool(s["conflicts"]))

    def test_conflicts_remain_visible_not_verified_away(self):
        for name in ("Black Rider", "Hua Po", "Clotho", "Abaddon", "Naga"):
            self.assertEqual(self.sources[self.roster[name]["source_id"]]["status"], "Conflicting")
        self.assertIn("Omoteura", self.sources[self.roster["Hua Po"]["source_id"]]["conflicts"])
        self.assertEqual(self.roster["Black Rider"]["stats"], [36, 42, 34, 42, 30])
        self.assertEqual(self.skills["Lucky Punch"]["cost"], "3% HP")
        self.assertIn("6% HP", self.sources[self.skills["Lucky Punch"]["source_id"]]["conflicts"])
        self.assertFalse(self.skills["Die For Me!"]["transferable"])
        self.assertTrue(self.skills["Eiha"]["transferable"])
        self.assertIn("Rainy Play", self.skills["Climate Decorum"]["aliases"])
        self.assertNotIn("Rainy Play", self.skills)

    def test_three_original_charts_and_narrow_adjudication(self):
        rules = self.snapshot["rules"]
        self.assertEqual(len(rules["arcana"]), 21)
        self.assertEqual(sum(map(len, rules["arcana"].values())), 435)
        self.assertEqual(sum(map(len, rules["treasure"].values())), 168)
        self.assertEqual(rules["treasure"], self.raw["p5_rule_reference"]["treasure"])
        self.assertEqual(rules["arcana"]["Strength"]["Judgement"], "Fortune")
        self.assertEqual(rules["arcana"]["Judgement"]["Strength"], "Fortune")
        self.assertNotIn("Chariot", rules["arcana"]["Judgement"])
        self.assertNotIn("Judgement", rules["arcana"]["Chariot"])
        self.assertEqual(self.sources["p5-rules"]["status"], "Conflicting")
        self.assertIn("spwiki", self.sources["p5-rules"]["conflicts"])
        self.assertIn("Mother Harlot", self.sources["p5-overflow"]["conflicts"])
        self.assertIn("Bishamonten", self.sources["p5-overflow"]["conflicts"])
        for a, row in rules["arcana"].items():
            for b, value in row.items():
                self.assertEqual(rules["arcana"][b][a], value)

    def test_special_sets_and_vanilla_group_ranks(self):
        observed = {r["result"]: sorted(r["ingredients"]) for r in self.snapshot["specials"]}
        self.assertEqual(observed, self.raw["p5_rule_reference"]["specials"])
        self.assertEqual(observed["Alice"], ["Belial", "Nebiros"])
        self.assertEqual(len(observed["Seth"]), 4)
        self.assertIn("Strength Rank 1", self.roster["Seth"]["condition"])
        self.assertEqual(len(observed["Michael"]), 3)
        self.assertIn("Strength Rank 5", self.roster["Michael"]["condition"])
        self.assertIn("Strength Rank 5", self.roster["Throne"]["condition"])
        self.assertIn("exact Booster rank not independently verified",
                      self.roster["Satanael"]["condition"])

    def test_independent_review_is_exact_and_conflicts_retained(self):
        evidence = self.raw["p5_evidence"]
        for name, fields in evidence["persona"].items():
            row = self.roster[name]
            source = self.sources[row["source_id"]]
            self.assertEqual(source["status"], "Conflicting")
            for field in ("stats", "elems", "inherits"):
                if field in fields:
                    self.assertEqual(row[field], fields[field])
            for skill, level in fields.get("skills", {}).items():
                self.assertEqual(row["skills"].get(skill), level)
            for sid in fields["source_ids"]:
                self.assertIn(self.sources[sid]["url"], source["notes"])
        costs = evidence["skill_costs"]
        for name, cost in costs["values"].items():
            self.assertEqual(self.skills[name]["cost"], cost)
            source = self.sources[self.skills[name]["source_id"]]
            self.assertEqual(source["status"], "Conflicting")
            self.assertIn(self.sources[costs["source_id"]]["url"], source["notes"])
        self.assertIn("Futsunushi (76)", self.sources["p5-overflow"]["conflicts"])
        self.assertIn(self.sources["p5-review-overflow-ps4"]["url"],
                      self.sources["p5-overflow"]["notes"])

    def test_group_rank_review_not_inferred_from_ingredient_count(self):
        evidence = self.raw["p5_evidence"]
        for name, rank in evidence["strength_rank"].items():
            self.assertIn(f"Strength Rank {rank}", self.roster[name]["condition"])
        for name in evidence["unknown_group_ranks"]:
            self.assertIn("exact Booster rank not independently verified", self.roster[name]["condition"])
            self.assertNotIn("Strength Rank", self.roster[name]["condition"])
        self.assertIn("Star Rank 10. Strength Rank 5", self.roster["Lucifer"]["condition"])
        self.assertIn("max-Strength abilities can carry over", self.roster["Satanael"]["condition"])
        self.assertIn("Strength Confidant enabled", self.roster["Satanael"]["condition"])
        self.assertIn("exact Booster rank not independently verified", self.roster["Satanael"]["condition"])
        self.assertTrue(set(evidence["lucifer_condition_source_ids"]) <=
                        set(self.roster["Lucifer"]["condition_source_ids"]))
        self.assertTrue(set(evidence["satanael_condition_source_ids"]) <=
                        set(self.roster["Satanael"]["condition_source_ids"]))

    def test_original_transfer_flags_preserve_natural_donors_and_conflicts(self):
        evidence = self.raw["p5_evidence"]["skill_transfer"]
        for name, review in evidence.items():
            skill = self.skills[name]
            self.assertEqual({key: skill[key] for key in review["selected"]}, review["selected"])
            self.assertEqual({p["name"]: p["skills"][name] for p in self.roster.values()
                              if name in p["skills"]}, review["donors"])
            src = self.sources[skill["source_id"]]
            self.assertEqual(src["status"], "Conflicting")
            self.assertTrue(src["conflicts"])
            for sid in review["source_ids"]:
                self.assertIn(self.sources[sid]["url"], src["notes"])
        self.assertTrue(self.skills["Black Viper"]["transferable"])
        self.assertEqual(self.skills["Black Viper"]["unique"], "")
        self.assertFalse(self.skills["Unshaken Will"]["transferable"])
        self.assertEqual(self.skills["Unshaken Will"]["unique"], "")
        self.assertIn("Despair", self.skills["Unshaken Will"]["effect"])
        self.assertIn("skill card", self.sources[self.skills["Unshaken Will"]["source_id"]]["conflicts"])

    def test_corrupt_primary_level_rejected(self):
        raw = deepcopy(self.raw)
        raw["personaMap"]["Alice"]["level"] = 99
        with self.assertRaisesRegex(ValueError, "Core P5 level/arcana mismatch"):
            p5.build(raw)

    def test_corrupt_pair_or_shift_rejected(self):
        raw = deepcopy(self.raw)
        raw["arcana2Combos"][0]["result"] = "Lovers"
        with self.assertRaisesRegex(ValueError, "Pair conflict"):
            p5.build(raw)
        raw = deepcopy(self.raw)
        raw["rareCombos"]["Fool"][0] *= -1
        with self.assertRaisesRegex(ValueError, "P5 treasure shift conflict"):
            p5.build(raw)

    def test_corrupt_special_and_skill_alias_rejected(self):
        raw = deepcopy(self.raw)
        raw["specialCombos"][0]["sources"] = ["Pixie", "Arsène"]
        with self.assertRaisesRegex(ValueError, "P5 special ingredient mismatch"):
            p5.build(raw)
        raw = deepcopy(self.raw)
        raw["skillMap"]["Rainy Play"]["personas"]["Choronzon"] = 99
        with self.assertRaisesRegex(ValueError, "Unmatched P5 skill alias"):
            p5.build(raw)
