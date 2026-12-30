"""Regression coverage for the original Persona 5 candidate; no production DB."""
import json
from collections import Counter
from itertools import permutations
from pathlib import Path
import unittest

from app.fusion import RoyalFusion
from app.fusion_vanilla import VanillaFusion


DATA = Path(__file__).resolve().parents[1] / "data"


class VanillaFusionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((DATA / "p5.json").read_text(encoding="utf-8"))
        if cls.data["edition"] != "p5":
            raise ValueError("Wrong edition for original P5 regression fixtures.")
        cls.engine = VanillaFusion(*(cls.data[key] for key in ("entities", "skills", "specials", "rules")))

    def check_pair(self, a, b, expected, kind="normal", level=None):
        for inputs in ((a, b), (b, a)):
            with self.subTest(inputs=inputs, level=level):
                recipe = self.engine.fuse(inputs, level)
                if expected is None:
                    self.assertIsNone(recipe)
                else:
                    self.assertIsNotNone(recipe)
                    self.assertEqual(recipe.result, expected)
                    self.assertEqual(recipe.kind, kind)
                    self.assertEqual(recipe.ingredients, inputs)

    def test_original_normal_examples(self):
        # Original 2016-only Omoteura fusion-persona-rule.html examples 1–3.
        self.check_pair("Belphegor", "Mithras", "Okuninushi")
        self.check_pair("Hariti", "Kushinada", "Yamata-no-Orochi")  # skips Trumpeter
        self.check_pair("King Frost", "Oberon", "Barong")  # skips King Frost
        # Both pinned sources and Omoteura specify floor(avg) + 1.
        # Formula-derived even-sum case: threshold 24 rather than 23.
        self.check_pair("Bicorn", "Kumbhanda", "Naga")
        self.check_pair("Arsène", "Obariyon", None)  # no eligible lower rank
        # Original walkthrough (Neoseeker Persona_List_(Level_11_-_20)).
        self.check_pair("Jack Frost", "Makami", "Shiisaa")

    def test_original_current_level_treasure_examples(self):
        # Original Omoteura examples 1–4, not the Royal guide.
        self.check_pair("Sandman", "Regent", "Choronzon", "treasure", 24)
        self.check_pair("Sandman", "Regent", "Queen Mab", "treasure", 30)
        self.check_pair("Anubis", "Stone of Scone", "Yamata-no-Orochi", "treasure", 37)
        self.check_pair("Seiryu", "Crystal Skull", None, "treasure", 67)
        # spwiki original treasure guide: exact-level boundary and special rank skip.
        self.check_pair("Arsène", "Queen's Necklace", "Obariyon", "treasure", 1)
        self.check_pair("Arsène", "Regent", None, "treasure", 8)
        self.check_pair("Arsène", "Regent", "Obariyon", "treasure", 9)
        self.check_pair("Andras", "Queen's Necklace", "Lilim", "treasure", 10)
        self.check_pair("Jack Frost", "Regent", None, "treasure", 10)
        self.check_pair("Arsène", "Regent", None, "treasure", 100)

    def test_two_treasures_use_normal_rules(self):
        # Explicit table in https://spwiki.net/persona5/wikis/758.html.
        self.check_pair("Regent", "Queen's Necklace", "Archangel")

    def test_special_recipes(self):
        # Omoteura original special recipe table. Alice also exists in Royal,
        # but at a different base level.
        self.check_pair("Belial", "Nebiros", "Alice", "special")
        self.assertEqual(self.engine.by_name["Alice"]["level"], 79)
        for special in self.data["specials"]:
            for inputs in permutations(special["ingredients"]):
                recipe = self.engine.fuse(inputs)
                self.assertEqual((recipe.result, recipe.kind), (special["result"], "special"))
            recipes = self.engine.recipes[special["result"]]
            self.assertTrue(any(r.kind == "special" and set(r.ingredients) == set(special["ingredients"])
                                for r in recipes))
        self.assertIsNone(self.engine.fuse(("Berith", "Andras", "Andras")))

    def test_source_supported_overflow_and_diagnostic(self):
        # Original P5 spwiki acquisition table 207 gives the first two
        # examples; hibigame.com/p5-persona5-persona-5.html the third.
        # Pinned Aqiu saturates; pinned Chin omits. The final two are
        # formula-derived cases, not hardware-verified results.
        for pair, threshold, upper in (
            (("Vishnu", "Yoshitsune"), 82, "Mother Harlot"),
            (("Belial", "Lakshmi"), 69, "Bishamonten"),
            (("Zaou-Gongen", "Sandalphon"), 78, "Futsunushi"),
            (("Abaddon", "Ardha"), 80, "Kurama Tengu"),
            (("Abaddon", "Asura-Ou"), 76, "Mot"),
        ):
            for inputs in (pair, pair[::-1]):
                with self.subTest(inputs=inputs):
                    recipe = self.engine.fuse(inputs)
                    self.assertIsNotNone(recipe)
                    self.assertEqual(recipe.result, upper)
                    self.assertEqual(recipe.kind, "normal")
                    conflict = self.engine.inspect_normal_overflow(inputs)
                    self.assertIsNotNone(conflict)
                    self.assertEqual(conflict.threshold, threshold)
                    self.assertEqual(conflict.highest_eligible, upper)
                    self.assertIn(frozenset(inputs), self.engine.normal_overflow_conflicts)
                    self.assertTrue(any(set(r.ingredients) == set(inputs)
                                        for r in self.engine.recipes[upper]))
        # No missing-rank conflict for identical ingredients or same arcana.
        self.assertIsNone(self.engine.inspect_normal_overflow(("Arsène", "Arsène")))
        self.assertIsNone(self.engine.inspect_normal_overflow(("Arsène", "Obariyon")))

    def test_adjudicated_arcana_chart_policy(self):
        # Original Omoteura and spwiki agree Strength × Judgement = Fortune.
        # Concrete results are derived from that table, not a gameplay claim.
        # The source dispute is retained in the dataset's provenance.
        self.assertEqual(self.engine.rules["arcana"]["Strength"]["Judgement"], "Fortune")
        self.check_pair("Anubis", "Kelpie", "Clotho")
        self.check_pair("Anubis", "Oni", "Ariadne")  # all original DLC
        # spwiki identifies Chariot × Judgement as invalid despite the manual.
        self.assertNotIn("Judgement", self.engine.rules["arcana"]["Chariot"])
        self.check_pair("Anubis", "Agathion", None)

    def test_edition_boundaries(self):
        self.assertEqual(len(self.engine.by_name), 210)
        self.assertFalse({"Orichalcum", "Raoul", "Izanagi-no-Okami"} & self.engine.by_name.keys())
        self.assertIn("Hanged", self.engine.rules["arcana"])
        self.assertNotIn("Hanged Man", self.engine.rules["arcana"])
        self.assertIsNone(self.engine.fuse(("Jack Frost", "Orichalcum")))
        self.assertTrue(all(not row.get("trait") for row in self.data["entities"]))
        self.assertFalse(any(skill["element"] == "trait" for skill in self.data["skills"]))
        self.assertIn("Bufu", self.engine.allowed["Jack Frost"])
        self.assertNotIn("Agi", self.engine.allowed["Jack Frost"])

        royal = json.loads((DATA / "p5r.json").read_text(encoding="utf-8"))
        args = tuple(royal[key] for key in ("entities", "skills", "specials", "rules"))
        with self.assertRaises(ValueError):
            VanillaFusion(*args)
        other = RoyalFusion(*args)
        self.assertEqual(other.fuse(("Jack Frost", "Makami")).result, "Shiki-Ouji")
        self.assertEqual(other.fuse(("Belphegor", "Mithras")).result, "Barong")
        self.assertEqual(other.by_name["Alice"]["level"], 83)

    def test_original_skill_transfer_flags_differ_from_royal(self):
        # Original game evidence: 2017 GameFAQs 75223925 (Satan to Satanael
        # through fusion), 75253088 (database correction), and the 2017
        # walkthrough video 4731CLf2h9g (Satan to Arsene through gallows).
        # The planner checks potential native-donor inheritance eligibility,
        # not exact skill slots, a player's save, network fusion or cards.
        skills = {row["name"]: row for row in self.data["skills"]}
        black_viper = skills["Black Viper"]
        self.assertTrue(black_viper["transferable"])
        self.assertEqual(black_viper["unique"], "")
        self.assertEqual(self.engine.by_name["Satan"]["skills"]["Black Viper"], 94)
        satanael_recipe, = self.engine.recipes["Satanael"]
        self.assertIn("Satan", satanael_recipe.ingredients)
        self.assertEqual(self.engine.fuse(satanael_recipe.ingredients), satanael_recipe)
        self.assertIn("Black Viper", self.engine.allowed["Satanael"])
        self.assertIn("Black Viper", self.engine.allowed["Ars\u00e8ne"])
        self.assertEqual(
            {name for name, allowed in self.engine.allowed.items() if "Black Viper" in allowed},
            {name for name, row in self.engine.by_name.items() if not row["treasure"]},
        )

        # Original Omoteura fusion-persona-rule.html, spwiki 272 and
        # wikiwiki skill inheritance table prohibit Unshaken Will transfer
        # through fusion/gallows; Mada's itemized skill card is separate.
        # This is not a single-Persona exclusive, and natural skills survive
        # the transfer restriction. The planner does not model skill cards.
        will = skills["Unshaken Will"]
        self.assertFalse(will["transferable"])
        self.assertEqual(will["unique"], "")
        self.assertIn("Despair", will["effect"])
        native = {"Yamata-no-Orochi": 69, "Asura-Ou": 81, "Mada": 86, "Satanael": 98}
        for name, level in native.items():
            self.assertEqual(self.engine.by_name[name]["skills"]["Unshaken Will"], level)
        self.assertEqual(
            {name for name, allowed in self.engine.allowed.items() if "Unshaken Will" in allowed},
            set(native),
        )
        self.assertNotIn("Unshaken Will", self.engine.allowed["Ars\u00e8ne"])
        self.assertNotIn("Unshaken Will", self.engine.allowed["Pixie"])
        self.assertNotIn("Morning Star", self.engine.allowed["Satanael"])
        self.assertIn("Morning Star", self.engine.allowed["Lucifer"])

        # Keep the different Royal's native restrictions unchanged; original
        # eligibility must never leak across the two edition-specific indexes.
        royal = json.loads((DATA / "p5r.json").read_text(encoding="utf-8"))
        other = RoyalFusion(*(royal[key] for key in ("entities", "skills", "specials", "rules")))
        royal_skills = {row["name"]: row for row in royal["skills"]}
        self.assertFalse(royal_skills["Black Viper"]["transferable"])
        self.assertFalse(royal_skills["Unshaken Will"]["transferable"])
        self.assertEqual(
            {name for name, allowed in other.allowed.items() if "Black Viper" in allowed},
            {"Satan", "Satanael"},
        )
        self.assertEqual(
            {name for name, allowed in other.allowed.items() if "Unshaken Will" in allowed},
            {"Asura"},
        )

    def test_reverse_index_round_trips(self):
        for target, recipes in self.engine.recipes.items():
            for recipe in recipes:
                self.assertEqual(recipe.result, target)
                self.assertNotIn(target, recipe.ingredients)
                self.assertEqual(self.engine.fuse(recipe.ingredients), recipe)
                if conflict := self.engine.normal_overflow_conflicts.get(frozenset(recipe.ingredients)):
                    self.assertEqual(recipe.kind, "normal")
                    self.assertEqual(recipe.result, conflict.highest_eligible)
        for gem in self.data["entities"]:
            if gem["treasure"]:
                self.assertEqual(self.engine.recipes[gem["name"]], [])

    def test_optimizer_replays_all_targets(self):
        # Inventory means resummonable names. Other leaves count and are consumed.
        owned = {"Pixie", "Arsène"}
        for target in self.engine.by_name:
            with self.subTest(target=target):
                plan = self.engine.optimize(target, owned)
                self.assertEqual(plan.operations, len(plan.steps))
                stock = Counter(plan.missing)
                by_result = {r.result: r for r in plan.steps}

                def visit(name, ancestors):
                    self.assertNotIn(name, ancestors)
                    if name in by_result:
                        for ingredient in by_result[name].ingredients:
                            visit(ingredient, ancestors | {name})

                visit(target, set())
                for step in plan.steps:
                    self.assertEqual(self.engine.fuse(step.ingredients), step)
                    for ingredient in step.ingredients:
                        if ingredient not in owned:
                            self.assertGreater(stock[ingredient], 0)
                            stock[ingredient] -= 1
                    stock[step.result] += 1
                self.assertTrue(target in owned or stock[target] > 0)

    def test_optimizer_direct_and_already_owned(self):
        plan = self.engine.optimize("Mother Harlot", {"Vishnu", "Yoshitsune"})
        self.assertEqual(plan.operations, 1)
        self.assertFalse(plan.missing)
        self.assertEqual(set(plan.steps[0].ingredients), {"Vishnu", "Yoshitsune"})
        plan = self.engine.optimize("Alice", {"Belial", "Nebiros"})
        self.assertEqual(plan.operations, 1)
        self.assertFalse(plan.missing)
        self.assertEqual(plan.steps[0].kind, "special")
        existing = self.engine.optimize("Alice", {"Alice"})
        self.assertFalse(existing.steps)
        self.assertFalse(existing.missing)
        self.assertEqual(existing.operations, 0)
        with self.assertRaises(ValueError):
            self.engine.optimize("Orichalcum", set())
