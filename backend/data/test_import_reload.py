"""Offline original main-story Reload candidate integrity (no live database)."""
import json
from copy import deepcopy
from unittest import TestCase

from . import import_reload as p3r


class ReloadImportTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = p3r.inputs()
        cls.snapshot = p3r.build(cls.raw)
        cls.entities = {e["name"]: e for e in cls.snapshot["entities"]}
        cls.skills = {s["name"]: s for s in cls.snapshot["skills"]}
        cls.sources = {s["id"]: s for s in cls.snapshot["sources"]}

    def test_candidate_reproduces_offline(self):
        self.assertEqual(self.snapshot, json.loads(p3r.TARGET.read_text(encoding="utf-8")))
        self.assertEqual(self.snapshot["edition"], "p3r")
        self.assertEqual(len(self.entities), 194)
        self.assertEqual(sum(p["dlc"] for p in self.entities.values()), 21)
        self.assertEqual(len(self.skills), 333)
        self.assertEqual(sum(len(p["skills"]) for p in self.entities.values()), 1302)
        self.assertEqual(sum(s["transferable"] for s in self.skills.values()), 306)
        self.assertEqual(len(self.snapshot["specials"]), 22)

    def test_exact_metadata_and_no_p5_behaviors(self):
        rules = self.snapshot["rules"]
        meta = rules["metadata"]
        self.assertEqual(meta["default_persona"], "Orpheus")
        self.assertEqual(meta["affinity_elements"], list(p3r.AFFINITIES))
        self.assertEqual(meta["affinity_codes"], p3r.AFFINITY_CODES)
        self.assertEqual(meta["skill_elements"], list(p3r.SCHOOLS))
        self.assertEqual(meta["inheritance_scope"], "ordinary_native_donor")
        self.assertEqual(meta["source_only"], ["heart_items", "skill_cards", "theurgy"])
        self.assertEqual(meta["features"], {"traits": False, "treasures": False, "skill_cards": False, "heart_items": False, "theurgy": False})
        self.assertFalse(rules["treasure"])
        self.assertTrue(all(not p["treasure"] and not p["trait"] and not p["bonus_traits"] for p in self.entities.values()))
        self.assertTrue(all(len(p["elems"]) == 10 and p["elems"][-1] == "-" for p in self.entities.values()))
        self.assertNotIn("psy", meta["skill_elements"])
        self.assertNotIn("nuclear", meta["affinity_elements"])
        self.assertNotIn("Gun", rules["inheritance"])
        self.assertNotIn("Faith", rules["arcana"])

    def test_exact_original_roster_fixture_and_conflicts(self):
        orpheus = self.entities["Orpheus"]
        self.assertEqual(orpheus["level"], 1)
        self.assertEqual(orpheus["stats"], [2, 2, 2, 3, 2])
        self.assertEqual(orpheus["elems"], ["-", "-", "-", "rs", "-", "wk", "-", "-", "wk", "-"])
        self.assertEqual(orpheus["skills"], {"Agi": 0, "Dia": 3, "Bash": 4, "Tarunda": 5})
        self.assertEqual(self.entities["Thanatos"]["level"], 78)
        self.assertEqual(self.entities["Alice"]["level"], 68)
        self.assertEqual(self.entities["Alice"]["skills"]["Die For Me!"], 69)
        self.assertEqual(self.entities["Satanael"]["level"], 89)
        self.assertEqual(self.entities["Loki"]["name_ja"], self.entities["Loki A"]["name_ja"])
        self.assertNotEqual(self.entities["Loki"]["arcana"], self.entities["Loki A"]["arcana"])
        for n in ("Orpheus", "Thanatos", "Black Frost", "Siegfried", "Kikuri-Hime"):
            self.assertEqual(self.sources[self.entities[n]["source_id"]]["status"], "Conflicting")
        self.assertIn("atwiki 79", self.sources[self.entities["Thanatos"]["source_id"]]["conflicts"])
        self.assertEqual(sum(s["status"] == "Conflicting" and s["id"].startswith("p3r-persona-") for s in self.sources.values()), 25)
        self.assertEqual(self.entities["Arsene"]["condition"], "DLC: Persona 5 Royal Persona Set 1")
        self.assertEqual(self.entities["Izanagi"]["condition"], "DLC: Persona 4 Golden Persona Set")

    def test_independent_conflict_support_stays_explicit(self):
        for n, url in p3r.STAT_SUPPORT.items():
            src = self.sources[self.entities[n]["source_id"]]
            self.assertEqual(src["status"], "Conflicting")
            self.assertIn(url, src["notes"])
        for n in p3r.AFFINITY_SUPPORT:
            src = self.sources[self.entities[n]["source_id"]]
            self.assertEqual(src["status"], "Conflicting")
            self.assertIn(p3r.AFFINITY_SUPPORT_URL, src["notes"])
        for n, (value, url) in p3r.LEARNED_SUPPORT.items():
            src = self.sources[self.entities[n]["source_id"]]
            self.assertEqual(src["status"], "Conflicting")
            self.assertIn(value, src["notes"])
            self.assertIn(url, src["notes"])

    def test_chart_and_masks_edition_local(self):
        rules = self.snapshot["rules"]
        self.assertEqual(len(rules["arcana"]), 22)
        self.assertEqual(sum(map(len, rules["arcana"].values())), 482)
        self.assertEqual(rules["arcana"], self.raw["p3r_reference"]["arcana"])
        self.assertNotIn("Aeon", rules["arcana"]["Death"])
        self.assertEqual(rules["arcana"]["Fool"]["Aeon"], "Death")
        self.assertEqual(set(rules["inheritance"]), p3r.INHERIT_MASKS)
        self.assertEqual(len(rules["inheritance"]), 29)
        self.assertNotIn("electric", rules["inheritance"]["windA"])
        self.assertIn("wind", rules["inheritance"]["windA"])
        self.assertNotIn("healing", rules["inheritance"]["fireD"])
        self.assertIn("passive", rules["inheritance"]["fireD"])
        self.assertIn("almighty", rules["inheritance"]["fireD"])

    def test_reference_recipe_scope_and_fixed_sets(self):
        ref = self.raw["p3r_reference_recipes"]
        self.assertEqual(len(ref["recipes"]), 173)
        self.assertEqual(len(ref["computed_all_dlc_differences"]), 10)
        self.assertEqual(ref["computed_all_dlc_differences"]["Oberon"], "Goemon")
        self.assertEqual(set(ref["recipes"]["Saturnus"]), {"Garuda", "Helel"})
        self.assertEqual(set(ref["recipes"]["Daisoujou"]), {"Saturnus", "Odin"})
        specials = {r["result"]: set(r["ingredients"]) for r in self.snapshot["specials"]}
        self.assertEqual(specials["Messiah"], {"Orpheus", "Thanatos"})
        self.assertEqual(specials["Shiva"], {"Rangda", "Barong"})
        self.assertEqual(specials["Arsene"], {"Tam Lin", "Jack-o'-Lantern", "Neko Shogun"})
        self.assertEqual(max(map(len, specials.values())), 6)

    def test_ordinary_native_skill_scope(self):
        for name in ("Black Viper", "Die For Me!", "Sinful Shell", "Pralaya", "Heaven's Blade"):
            self.assertFalse(self.skills[name]["transferable"])
        self.assertEqual(self.skills["Black Viper"]["unique"], "Satan")
        self.assertEqual(self.skills["Heaven's Blade"]["unique"], "")
        self.assertTrue(self.skills["Unshaken Will"]["transferable"])
        self.assertTrue(self.skills["Morning Star"]["transferable"])
        self.assertEqual(self.skills["Agi"]["cost"], "3 SP")
        self.assertEqual(self.skills["Bash"]["cost"], "7% HP")
        self.assertEqual(self.skills["Power Slash"]["cost"], "7% HP")
        self.assertEqual(self.sources[self.skills["Power Slash"]["source_id"]]["status"], "Conflicting")
        self.assertEqual(self.skills["Agi"]["element"], "fire")
        self.assertEqual(self.skills["Bash"]["element"], "strike")
        self.assertTrue(all("$1" not in r["effect"] and "FMT" not in r["effect"] for r in self.skills.values()))
        for n in (*p3r.THEURGY, *p3r.NON_NATIVE):
            self.assertNotIn(n, self.skills)
        donors = {name for p in self.entities.values() for name in p["skills"]}
        self.assertEqual(donors, self.skills.keys())
        self.assertTrue(all(type(level) is int and 0 <= level <= 99 for p in self.entities.values() for level in p["skills"].values()))

    def test_provenance_owned_and_local(self):
        self.assertEqual(len(self.sources), len(self.snapshot["sources"]))
        for row in [*self.entities.values(), *self.skills.values(), *self.snapshot["specials"], self.snapshot["rules"], self.snapshot["rules"]["metadata"]]:
            self.assertIn(row["source_id"], self.sources)
        for row in self.entities.values():
            self.assertIn(row["name_ja_source_id"], self.sources)
            self.assertTrue(row["name_ja"])
            self.assertLessEqual(set(row["condition_source_ids"]), self.sources.keys())
            self.assertEqual(bool(row["condition"]), bool(row["condition_source_ids"]))
        for source in self.sources.values():
            self.assertTrue(source["url"].startswith("https://") and source["notes"] and source["imported"])
            self.assertEqual(source["status"] == "Conflicting", bool(source["conflicts"]))

    def test_corrupted_theurgy_or_learned_level_rejected(self):
        for value in (5220, 100, 1, 0.9):
            raw = deepcopy(self.raw)
            raw["demon-data"]["Orpheus"]["skills"]["Cadenza"] = value
            with self.assertRaisesRegex(ValueError, "P3R ordinary learned level"):
                p3r.build(raw)

    def test_corrupt_chart_mask_and_special_rejected(self):
        raw = deepcopy(self.raw)
        raw["fusion-chart"]["table"][1][0] = "Fool"
        with self.assertRaisesRegex(ValueError, "P3R independent chart mismatch"):
            p3r.build(raw)
        raw = deepcopy(self.raw)
        raw["comp-config"]["inheritTypes"]["fireA"] = "111"
        with self.assertRaisesRegex(ValueError, "P3R mask"):
            p3r.build(raw)
        raw = deepcopy(self.raw)
        raw["special-recipes"]["Messiah"] = ["Orpheus", "Orpheus"]
        with self.assertRaisesRegex(ValueError, "P3R fixed recipe"):
            p3r.build(raw)

    def test_corrupt_native_rank_rejected(self):
        raw = deepcopy(self.raw)
        next(s for s in raw["skill-data"].values() if s["a"][0] == "Black Viper")["b"][0] = 10
        with self.assertRaisesRegex(ValueError, "P3R ordinary skill Black Viper"):
            p3r.build(raw)
