"""Offline Golden candidate integrity; no database or registry activation."""
import json
from collections import Counter
from copy import deepcopy
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from . import import_golden as p4g


class GoldenImportTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = p4g.inputs()
        cls.snapshot = p4g.build(cls.raw)
        cls.entities = {e["name"]: e for e in cls.snapshot["entities"]}
        cls.skills = {s["name"]: s for s in cls.snapshot["skills"]}
        cls.sources = {s["id"]: s for s in cls.snapshot["sources"]}

    def test_exact_offline_bytes_and_counts(self):
        content = json.dumps(self.snapshot, ensure_ascii=False, indent=2) + "\n"
        self.assertEqual(p4g.TARGET.read_text(encoding="utf-8"), content)
        self.assertEqual(self.snapshot["edition"], "p4g")
        self.assertEqual(len(self.entities), 205)
        self.assertEqual(len(self.skills), 277)
        self.assertEqual(sum(len(p["skills"]) for p in self.entities.values()), 1398)
        self.assertEqual(len(self.snapshot["specials"]), 17)
        self.assertEqual(sum(bool(p["condition"]) for p in self.entities.values()), 24)
        self.assertFalse(any(p["dlc"] for p in self.entities.values()))

    def test_golden_metadata_and_affinities(self):
        meta = self.snapshot["rules"]["metadata"]
        self.assertEqual(meta["default_persona"], "Izanagi")
        self.assertEqual(meta["affinity_elements"], list(p4g.AFFINITIES))
        self.assertEqual(meta["affinity_codes"]["s50"], "neutral_50")
        self.assertNotEqual(meta["affinity_codes"]["s50"], meta["affinity_codes"]["rs"])
        self.assertEqual(meta["max_ingredients"], 12)
        self.assertEqual(meta["skill_elements"], list(p4g.SCHOOLS))
        self.assertEqual(meta["features"], p4g.FEATURES)
        self.assertEqual(meta["source_only"], ["skill_cards", "fusion_forecast", "accidents"])
        self.assertEqual(meta["inheritance_scope"], "ordinary_native_donor")
        self.assertEqual(sum(p["elems"].count("s50") for p in self.entities.values()), 241)
        self.assertTrue(all(len(p["elems"]) == 8 and p["elems"][-1] == "-" and
                            all(v != "s50" or i in (5, 6) for i, v in enumerate(p["elems"])) for p in self.entities.values()))
        self.assertTrue(all(not p["treasure"] and not p["trait"] and not p["bonus_traits"] for p in self.entities.values()))
        self.assertEqual(self.snapshot["rules"]["treasure"], {})
        izanagi = self.entities["Izanagi"]
        self.assertEqual(izanagi["elems"], ["-", "-", "-", "rs", "wk", "s50", "nu", "-"])
        self.assertEqual(izanagi["stats"], [3, 2, 2, 3, 2])
        self.assertEqual(izanagi["name_ja"], "イザナギ")
        self.assertEqual(izanagi["skills"], {"Zio":0, "Cleave":0, "Rakukaja":0, "Rakunda":3, "Tarukaja":5})
        self.assertEqual(self.entities["Jack Frost"]["elems"], ["-", "wk", "nu", "-", "-", "s50", "s50", "-"])
        self.assertEqual(self.entities["Jack Frost"]["level"], 16)
        self.assertEqual(self.entities["Magatsu-Izanagi"]["arcana"], "Jester")
        self.assertEqual(self.entities["Kaguya"]["arcana"], "Aeon")

    def test_independent_roster_conflict_choices_preserved(self):
        self.assertEqual(self.entities["Pyro Jack"]["stats"], [16,26,19,22,20])
        self.assertEqual(self.entities["Kohryu"]["elems"][5:7], ["nu", "s50"])
        self.assertEqual(self.entities["Shiisaa"]["elems"][5:7], ["s50", "wk"])
        for n in p4g.CONFLICT_SUPPORT:
            src = self.sources[self.entities[n]["source_id"]]
            self.assertEqual(src["status"], "Conflicting")
            self.assertIn(p4g.CONFLICT_SUPPORT[n], src["notes"])
        self.assertEqual(sum(s["status"] == "Conflicting" and s["id"].startswith("p4g-persona-") for s in self.sources.values()), 3)
        self.assertEqual(set(self.raw["p4g_reference"]["roster"]), self.entities.keys())
        self.assertEqual(len({p["name_ja"] for p in self.entities.values()}), 205)

    def test_separate_chart_orientation_and_exact_cells(self):
        rules = self.snapshot["rules"]
        self.assertEqual(rules["arcana_order"], list(p4g.ARCANA))
        self.assertEqual(rules["arcana"], self.raw["p4g_reference"]["arcana"])
        self.assertEqual(rules["triangle"], self.raw["p4g_reference"]["triangle"])
        self.assertEqual(sum(map(len, rules["arcana"].values())), 511)
        self.assertEqual(sum(map(len, rules["triangle"].values())), 529)
        self.assertEqual(rules["arcana"]["Fool"]["Magician"], "Temperance")
        self.assertEqual(rules["triangle"]["Fool"]["Magician"], "Fortune")
        self.assertEqual(rules["arcana"]["Empress"]["Lovers"], "Hanged")
        self.assertEqual(self.raw["golden-fusion-chart"]["table"][3][6], "Hang")
        self.assertEqual(self.sources["p4g-normal-chart"]["status"], "Conflicting")
        self.assertEqual(self.sources["p4g-rules"]["status"], "Conflicting")
        self.assertIn("Atavaka (72)", self.sources["p4g-rules"]["conflicts"])
        self.assertIn("unverified, not impossible", self.sources["p4g-rules"]["notes"])
        self.assertIn("48 later eligible and 14 no eligible", self.sources["p4g-rules"]["conflicts"])
        self.assertIn("https://p4g.gamekouryaku-no-ki.com/combine/164/t3?mat=136", self.sources["p4g-rules"]["conflicts"])
        self.assertNotIn("World", rules["arcana"])
        self.assertNotIn("World", rules["triangle"])
        self.assertEqual(set(rules["inheritance"]), set(p4g.INHERIT_TYPES))
        self.assertIn("passive", rules["inheritance"]["phys"])
        self.assertIn("almighty", rules["inheritance"]["phys"])
        self.assertNotIn("fire", rules["inheritance"]["phys"])
        self.assertNotIn("ice", rules["inheritance"]["fire"])
        self.assertNotIn("wind", rules["inheritance"]["elec"])

    def test_world_and_independent_reference_recipes(self):
        world = self.entities[p4g.WORLD]
        self.assertEqual(world["level"], 91)
        self.assertEqual(world["name_ja"], "伊邪那岐大神")
        self.assertEqual(world["arcana"], "World")
        self.assertEqual(world["stats"], [80]*5)
        self.assertEqual(world["elems"], ["rs"]*5+["s50", "s50", "-"])
        self.assertEqual(world["inherits"], "almighty")
        self.assertEqual(len(world["skills"]), 12)
        self.assertEqual(world["skills"]["Wind Amp"], 99)
        self.assertIn("New Game Plus", world["condition"])
        self.assertIn("can inherit", self.sources[world["source_id"]]["notes"])
        fixed = {s["result"]: set(s["ingredients"]) for s in self.snapshot["specials"]}
        self.assertEqual(Counter(map(len, fixed.values())), {2:3, 3:1, 4:4, 5:4, 6:4, 12:1})
        self.assertEqual(fixed[p4g.WORLD], p4g.WORLD_FIXED)
        self.assertFalse(any(p4g.WORLD in parts for parts in fixed.values()))
        ref = self.raw["p4g_reference_recipes"]["recipes"]
        self.assertEqual(len(ref), 205)
        self.assertEqual(set(ref[p4g.WORLD]), p4g.WORLD_FIXED)
        self.assertEqual(Counter(len(parts) for n, parts in ref.items() if n not in fixed), {2:141, 3:47})

    def test_ordinary_native_skill_flags_and_costs(self):
        self.assertEqual(sum(s["transferable"] for s in self.skills.values()), 263)
        self.assertEqual(sum(bool(s["unique"]) for s in self.skills.values()), 10)
        for n in ("Heat Riser", "Debilitate", "Heaven's Blade", "Unshaken Will"):
            self.assertFalse(self.skills[n]["transferable"])
            self.assertEqual(self.skills[n]["unique"], "")
        self.assertEqual(self.skills["Morning Star"]["unique"], "Helel")
        self.assertEqual(self.skills["Black Viper"]["unique"], "Satan")
        self.assertEqual(self.skills["Hassou Tobi"]["unique"], "Yoshitsune")
        self.assertEqual(self.skills["Hassou Tobi"]["cost"], "25% HP")
        self.assertEqual(self.skills["Megido"]["cost"], "15 SP")
        self.assertEqual(self.skills["Megido"]["source_id"], "p4g-golden-skills")
        self.assertEqual(self.skills["Agi"]["cost"], "4 SP")
        self.assertTrue(self.skills["Agi"]["transferable"])
        self.assertEqual({k for p in self.entities.values() for k in p["skills"]}, self.skills.keys())
        self.assertTrue(all("FMT" not in s["effect"] and "$1" not in s["effect"] and "$2" not in s["effect"] for s in self.skills.values()))

    def test_only_owned_provenance_fields(self):
        self.assertEqual(len(self.sources), len(self.snapshot["sources"]))
        for row in [*self.entities.values(), *self.skills.values(), *self.snapshot["specials"], self.snapshot["rules"], self.snapshot["rules"]["metadata"]]:
            self.assertIn(row["source_id"], self.sources)
        for row in self.entities.values():
            self.assertIn(row["name_ja_source_id"], self.sources)
            self.assertLessEqual(set(row["condition_source_ids"]), self.sources.keys())
            self.assertEqual(bool(row["condition"]), bool(row["condition_source_ids"]))
        for s in self.sources.values():
            self.assertEqual(s["status"] == "Conflicting", bool(s["conflicts"]))
            self.assertTrue(s["url"].startswith("https://"))

    def test_corrupted_chart_and_reference_rejected(self):
        raw = deepcopy(self.raw)
        raw["golden-fusion-chart"]["table"][0][1] = "Fortune"
        with self.assertRaisesRegex(ValueError, "Independent Golden chart mismatch"):
            p4g.build(raw)
        raw = deepcopy(self.raw)
        raw["golden-fusion-chart"]["table"][3][6] = "Hangman"
        with self.assertRaisesRegex(ValueError, "Invalid Golden chart result"):
            p4g.build(raw)
        raw = deepcopy(self.raw)
        raw["p4g_reference_recipes"]["recipes"][p4g.WORLD].pop()
        with self.assertRaisesRegex(ValueError, "Independent Golden fixed recipe mismatch"):
            p4g.build(raw)

    def test_corrupted_skill_affinity_and_unreviewed_stat_rejected(self):
        raw = deepcopy(self.raw)
        raw["golden-demon-data"]["Izanagi"]["resists"] = "S--swSn-"
        with self.assertRaisesRegex(ValueError, "Invalid Golden base fields"):
            p4g.build(raw)
        raw = deepcopy(self.raw)
        raw["golden-demon-data"]["Izanagi"]["skills"]["Zio"] = 5217
        with self.assertRaisesRegex(ValueError, "Invalid Golden learned skill"):
            p4g.build(raw)
        raw = deepcopy(self.raw)
        raw["golden-demon-data"]["Izanagi"]["stats"][0] += 1
        with self.assertRaisesRegex(ValueError, "Unreviewed Golden stat conflict"):
            p4g.build(raw)
        raw = deepcopy(self.raw)
        raw["golden-skill-data"].pop(next(iter(raw["golden-skill-data"])))
        with self.assertRaisesRegex(ValueError, "Golden skill overrides changed"):
            p4g.build(raw)

    def test_tampered_pinned_bytes_rejected_before_parse(self):
        with TemporaryDirectory() as tmp:
            temp = Path(tmp)
            (temp / "raw").mkdir()
            manifest = (p4g.DIR / "checksums_p4g.json").read_bytes()
            (temp / "checksums_p4g.json").write_bytes(manifest)
            # First manifest file is comp-config; make exact bytes differ deliberately.
            (temp / "raw" / "comp-config.json").write_text("{}", encoding="utf-8")
            with patch.object(p4g, "DIR", temp), patch.object(p4g, "RAW", temp / "raw"):
                with self.assertRaisesRegex(ValueError, "Unexpected bytes in comp-config.json"):
                    p4g.inputs()
