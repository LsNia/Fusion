"""Planning-policy regressions for both edition-specific snapshots.

No live database, network, player save, currency or gameplay assumption.
"""
from collections import Counter
import json
from pathlib import Path
import unittest

from app.fusion import Plan, RoyalFusion, progression_recipe_allowed
from app.fusion_vanilla import VanillaFusion


DATA = Path(__file__).resolve().parents[1] / "data"
NO_ROUTE = "^No lower-level fusion route is available\\.$"


def reference_costs(engine, owned):
    """Independent ascending-level DP for the strict, additive objective.

    Every missing child must have lower base level. Owned children of any
    level are preseeded, so no heap, graph traversal or solver price reuse
    is needed here. Root targets with raw recipes must be created by fusion.
    """
    leaf_costs = {name: (0, 0, 0, 0) for name in owned}
    root_costs = {}
    for name, row in sorted(engine.by_name.items(), key=lambda item: item[1]["level"]):
        if name in owned:
            root_costs[name] = (0, 0, 0, 0)
            continue
        candidates = []
        for recipe in engine.recipes[name]:
            if any(child not in owned and engine.by_name[child]["level"] >= row["level"]
                   for child in recipe.ingredients):
                continue
            if any(child not in leaf_costs for child in recipe.ingredients):
                continue
            child_costs = [leaf_costs[child] for child in recipe.ingredients]
            candidates.append((sum(c[0] for c in child_costs),
                               sum(c[1] for c in child_costs),
                               sum(c[2] for c in child_costs),
                               1 + sum(c[3] for c in child_costs)))
        independently_supplied = (1, row["level"], sum(row["stats"]), 0) if not row["special"] else None
        root_costs[name] = min(candidates) if candidates else (
            independently_supplied if not engine.recipes[name] else None
        )
        if independently_supplied is not None:
            candidates.append(independently_supplied)
        if candidates:
            leaf_costs[name] = min(candidates)
    return root_costs


class ProgressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engines = {}
        for edition, adapter in (("p5r", RoyalFusion), ("p5", VanillaFusion)):
            data = json.loads((DATA / f"{edition}.json").read_text(encoding="utf-8"))
            # Actual edition base stats must be complete, not inferred or
            # replaced with a convenient default in the difficulty proxy.
            if not all(len(e["stats"]) == 5
                       and all(type(value) is int and 0 <= value <= 99 for value in e["stats"])
                       for e in data["entities"]):
                raise ValueError(f"{edition} lacks valid base stats.")
            cls.engines[edition] = adapter(
                sorted(data["entities"], key=lambda e: (e["level"], e["name"])),
                *(data[k] for k in ("skills", "specials", "rules")),
            )

    def assert_progression_replays(self, engine, target, owned, plan):
        stock = Counter(plan.missing)
        chosen = {}
        self.assertEqual(len(plan.steps), plan.operations)
        for step in plan.steps:
            self.assertNotIn(step.result, owned)
            self.assertEqual(engine.fuse(step.ingredients), step)
            self.assertEqual(chosen.setdefault(step.result, step), step)
            for name in step.ingredients:
                if name in owned:
                    continue
                self.assertLess(engine.by_name[name]["level"], engine.by_name[step.result]["level"])
                self.assertGreater(stock[name], 0)
                stock[name] -= 1
            stock[step.result] += 1
        self.assertTrue(target in owned or stock[target] == 1)

        leaves, steps = Counter(), Counter()

        def walk(name, ancestors):
            self.assertNotIn(name, ancestors)
            if name in owned:
                self.assertNotIn(name, chosen)
                return
            if recipe := chosen.get(name):
                steps[recipe] += 1
                for child in recipe.ingredients:
                    walk(child, ancestors | {name})
            else:
                self.assertFalse(engine.by_name[name]["special"])
                leaves[name] += 1

        walk(target, set())
        self.assertEqual(leaves, Counter(plan.missing))
        self.assertEqual(steps, Counter(plan.steps))

    def test_all_targets_match_independent_progression_objective(self):
        for edition, engine in self.engines.items():
            reverse_before = {n: tuple(recipes) for n, recipes in engine.recipes.items()}
            for owned in (set(), {"Ars\u00e8ne", "Pixie"}, {"Ardha", "Black Rider", "Lucifer"}):
                # Correct fixture names are edition-specific canonical data.
                self.assertTrue(owned <= engine.by_name.keys())
                expected = reference_costs(engine, owned)
                for target, cost in expected.items():
                    with self.subTest(edition=edition, target=target, owned=sorted(owned)):
                        if cost is None:
                            with self.assertRaisesRegex(ValueError, NO_ROUTE):
                                engine.optimize(target, owned, mode="progression")
                            continue
                        plan = engine.optimize(target, owned, mode="progression")
                        self.assert_progression_replays(engine, target, owned, plan)
                        self.assertEqual((len(plan.missing),
                                          sum(engine.by_name[n]["level"] for n in plan.missing),
                                          sum(sum(engine.by_name[n]["stats"]) for n in plan.missing),
                                          plan.operations), cost)
            self.assertEqual(reverse_before, {n: tuple(recipes) for n, recipes in engine.recipes.items()})

    def test_alilat_pair_is_valid_but_missing_higher_ingredient_is_not_progression(self):
        engine = self.engines["p5r"]
        ingredients = ("Ariadne Picaro", "Ardha")
        recipe = engine.fuse(ingredients)
        self.assertEqual(recipe.result, "Alilat")
        self.assertEqual([engine.by_name[n]["level"] for n in ingredients], [42, 84])
        self.assertEqual(engine.by_name[recipe.result]["level"], 81)
        self.assertIn(recipe, engine.recipes[recipe.result])
        self.assertFalse(progression_recipe_allowed(recipe, engine.by_name, set()))
        self.assertTrue(progression_recipe_allowed(recipe, engine.by_name, {"Ardha"}))

        lower = engine.fuse(("Black Rider", "Black Frost"))
        self.assertEqual(lower.result, "Alilat")
        self.assertTrue(progression_recipe_allowed(lower, engine.by_name, set()))
        plan = engine.optimize("Alilat", set(), mode="progression")
        self.assertEqual((len(plan.missing), sum(engine.by_name[n]["level"] for n in plan.missing),
                          plan.operations), (2, 71, 1))
        self.assertEqual(set(plan.missing), {"Queen's Necklace", "Titania"})
        # The lower level score is deliberate; this is NOT proof that a
        # treasure is easier to obtain or costs fewer yen in a player save.
        self.assert_progression_replays(engine, "Alilat", set(), plan)
        owned = set(ingredients)
        direct = engine.optimize("Alilat", owned, mode="progression")
        self.assertEqual(direct.missing, [])
        self.assertEqual(direct.operations, 1)
        self.assertEqual(set(direct.steps[0].ingredients), owned)
        self.assert_progression_replays(engine, "Alilat", owned, direct)

    def test_actual_five_stats_break_equal_missing_count_and_level_sum_tie(self):
        for engine in self.engines.values():
            # Both valid Silky recipes need two missing components with total
            # base level 5. The latter requires lower total actual base stats.
            stronger = ("Jack-o'-Lantern", "Agathion")
            weaker = ("Ars\u00e8ne", "Bicorn")
            for pair, stat_total in ((stronger, 35), (weaker, 29)):
                recipe = engine.fuse(pair)
                self.assertEqual(recipe.result, "Silky")
                self.assertTrue(progression_recipe_allowed(recipe, engine.by_name, set()))
                self.assertEqual(sum(engine.by_name[n]["level"] for n in pair), 5)
                self.assertEqual(sum(sum(engine.by_name[n]["stats"]) for n in pair), stat_total)
            plan = engine.optimize("Silky", set(), mode="progression")
            self.assertEqual(set(plan.missing), set(weaker))
            self.assertEqual(plan.operations, 1)
            self.assert_progression_replays(engine, "Silky", set(), plan)

        # Original P5: equal missing count/level sum, but two fusions with
        # lower-stat leaves beat a one-fusion higher-stat treasure recipe.
        engine = self.engines["p5"]
        owned = {"Ardha"}
        direct = ("Regent", "Lachesis")
        self.assertEqual(engine.fuse(direct).result, "Atropos")
        self.assertEqual(sum(engine.by_name[n]["level"] for n in direct), 44)
        self.assertEqual(sum(sum(engine.by_name[n]["stats"]) for n in direct), 159)
        plan = engine.optimize("Atropos", owned, mode="progression")
        self.assertEqual((len(plan.missing),
                          sum(engine.by_name[n]["level"] for n in plan.missing),
                          sum(sum(engine.by_name[n]["stats"]) for n in plan.missing),
                          plan.operations), (2, 44, 146, 2))
        self.assert_progression_replays(engine, "Atropos", owned, plan)

    def test_equal_level_and_original_high_level_input_can_be_owned(self):
        royal = self.engines["p5r"]
        same = royal.fuse(("Ars\u00e8ne", "Kodama"))
        self.assertEqual(same.result, "Jack Frost")
        self.assertEqual(royal.by_name["Kodama"]["level"], royal.by_name[same.result]["level"])
        self.assertFalse(progression_recipe_allowed(same, royal.by_name, set()))
        self.assertTrue(progression_recipe_allowed(same, royal.by_name, {"Kodama"}))
        original = self.engines["p5"]
        high = original.fuse(("Vishnu", "Yoshitsune"))
        self.assertEqual(high.result, "Mother Harlot")
        self.assertGreater(original.by_name["Vishnu"]["level"], original.by_name[high.result]["level"])
        self.assertFalse(progression_recipe_allowed(high, original.by_name, set()))
        self.assertTrue(progression_recipe_allowed(high, original.by_name, {"Vishnu"}))
        for engine, recipe in ((royal, same), (original, high)):
            owned = set(recipe.ingredients)
            plan = engine.optimize(recipe.result, owned, mode="progression")
            self.assertEqual((plan.missing, plan.operations), ([], 1))
            self.assertEqual(set(plan.steps[0].ingredients), owned)
            self.assert_progression_replays(engine, recipe.result, owned, plan)

    def test_specials_are_not_exempt_from_strict_progression(self):
        for engine in self.engines.values():
            recipe, = engine.recipes["Trumpeter"]
            self.assertEqual(recipe.kind, "special")
            self.assertEqual(engine.by_name["Black Rider"]["level"], engine.by_name["Trumpeter"]["level"])
            self.assertFalse(progression_recipe_allowed(recipe, engine.by_name, set()))
            for target in ("Trumpeter", "Lucifer", "Satanael"):
                with self.assertRaisesRegex(ValueError, NO_ROUTE):
                    engine.optimize(target, set(), mode="progression")
                plan = engine.optimize(target, {"Black Rider"}, mode="progression")
                self.assert_progression_replays(engine, target, {"Black Rider"}, plan)
        royal = self.engines["p5r"]
        target = "Izanagi-no-Okami Picaro"
        recipe, = royal.recipes[target]
        self.assertIn("Lucifer", recipe.ingredients)
        self.assertGreater(royal.by_name["Lucifer"]["level"], royal.by_name[target]["level"])
        with self.assertRaisesRegex(ValueError, NO_ROUTE):
            royal.optimize(target, set(), mode="progression")
        plan = royal.optimize(target, {"Lucifer"}, mode="progression")
        self.assert_progression_replays(royal, target, {"Lucifer"}, plan)

    def test_classic_stays_available_and_no_false_target_acquisition(self):
        for engine in self.engines.values():
            self.assertTrue(engine.recipes["Pixie"])
            self.assertEqual(engine.recipes["Regent"], [])
            classic = engine.optimize("Pixie", set())
            self.assertGreater(classic.operations, 0)
            self.assertEqual(classic, engine.optimize("Pixie", set(), mode="classic"))
            with self.assertRaisesRegex(ValueError, NO_ROUTE):
                engine.optimize("Pixie", set(), mode="progression")
            # No fusion exists for a treasure target. Missing means obtain it
            # independently; this does not assert availability in the game.
            self.assertEqual(engine.optimize("Regent", set(), mode="progression"),
                             Plan(["Regent"], 0, []))
            self.assertEqual(engine.optimize("Pixie", {"Pixie"}, mode="progression"),
                             Plan([], 0, []))
