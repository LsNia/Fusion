"""Reload-only regressions, against the offline candidate and independent references.

No network, game installation, live DB, production registry or player save.
"""
from collections import Counter, defaultdict
from copy import deepcopy
from itertools import combinations, permutations
import json
from pathlib import Path
import unittest

from app.fusion import Plan, progression_recipe_allowed
from app.fusion_reload import ReloadFusion, _normal_result


DATA = Path(__file__).resolve().parents[1] / "data"
NO_ROUTE = r"^No lower-level fusion route is available\.$"


def load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def reference_costs(engine, owned):
    """Independent bottom-up DP for strictly lower unowned dependencies."""
    leaves = {n: (0, 0, 0, 0) for n in owned}
    roots = {}
    for name, row in sorted(engine.by_name.items(), key=lambda item: item[1]["level"]):
        if name in owned:
            roots[name] = (0, 0, 0, 0)
            continue
        choices = []
        for recipe in engine.recipes[name]:
            if any(child not in leaves or (child not in owned and
                   engine.by_name[child]["level"] >= row["level"]) for child in recipe.ingredients):
                continue
            costs = [leaves[child] for child in recipe.ingredients]
            choices.append(tuple(sum(cost[i] for cost in costs) + (i == 3) for i in range(4)))
        independently_supplied = (1, row["level"], sum(row["stats"]), 0) if not row["special"] else None
        roots[name] = min(choices) if choices else (
            independently_supplied if not engine.recipes[name] else None
        )
        if independently_supplied is not None:
            choices.append(independently_supplied)
        if choices:
            leaves[name] = min(choices)
    return roots


class ReloadFusionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load("p3r.json")
        if cls.data["edition"] != "p3r":
            raise ValueError("Wrong edition for Reload tests.")
        cls.engine = ReloadFusion(*(cls.data[key] for key in ("entities", "skills", "specials", "rules")))
        cls.reference = load("p3r_reference_recipes.json")

    def check_pair(self, a, b, expected, kind="normal", level=None):
        for pair in ((a, b), (b, a)):
            with self.subTest(pair=pair, level=level):
                result = self.engine.fuse(pair, level)
                if expected is None:
                    self.assertIsNone(result)
                else:
                    self.assertIsNotNone(result)
                    self.assertEqual((result.result, result.kind, result.ingredients), (expected, kind, pair))
                    self.assertEqual(result.condition, self.engine.by_name[expected]["condition"])

    def test_reload_normal_and_dlc_boundaries(self):
        # Gameludens /p3re/4171/ documented no-DLC examples also hold with all DLC.
        self.check_pair("Apsaras", "Silky", "Jack Frost")
        self.check_pair("Apsaras", "Tam Lin", "Jack Frost")
        self.check_pair("Apsaras", "Narcissus", "Jack-o'-Lantern")
        self.check_pair("Pixie", "Apsaras", "Nekomata")
        # Average 14 exactly equals Zouchouten's base level; strictly higher
        # result Captain Kidd18 occupies the DLC rank. Do not select Zouchouten14.
        self.check_pair("Jack-o'-Lantern", "Tam Lin", "Captain Kidd")
        # Raised current levels do not affect Reload's ordinary base-level rule.
        self.check_pair("Apsaras", "Silky", "Jack Frost", level=99)
        # Reload-only chart omits Death x Aeon (independently checked Japanese chart).
        self.check_pair("Pisaca", "Nidhoggr", None)
        self.check_pair("Jack Frost", "Jack Frost", None)
        self.check_pair("Jack Frost", "Regent", None)
        self.check_pair("Jack Frost", "Orichalcum", None)
        self.assertIsNone(self.engine.fuse(("Orpheus", "Apsaras", "Pixie")))

    def test_same_arcana_downward_and_inclusive(self):
        # Gameludens screenshots and actual reverse examples, not its speculative
        # rank-index explanation. PowerPyx independently lists the Garuda example.
        self.check_pair("Jack Frost", "Jack-o'-Lantern", "Nekomata")
        self.check_pair("Nekomata", "Jack Frost", None)
        self.check_pair("Nekomata", "Jack-o'-Lantern", "Jack Frost")
        self.check_pair("Nekomata", "Futsunushi", "Orobas")
        self.check_pair("Garuda", "Helel", "Saturnus")
        # Equality to floor(mean)+1 is allowed for descent; pinned code and
        # Gameludens' Sarasvati result list explicitly support this boundary.
        self.check_pair("Apsaras", "Kikuri-Hime", "Sarasvati")
        self.assertEqual(self.engine.by_name["Sarasvati"]["level"], (2 + 61) // 2 + 1)
        self.check_pair("Archangel", "Throne", "Virtue")
        # Firsthand 2024 Steam guide includes these three Orpheus examples.
        for partner in ("Legion", "Black Frost", "Arsene"):
            self.check_pair("Slime", partner, "Orpheus")
        # Independently quantify the source disagreement under the speculative
        # rank-index rule, only for pairs of ordinary (non-special) ranks.
        conflicts = 0
        for ranks in self.engine.ranks.values():
            for i, j in combinations(range(len(ranks)), 2):
                a, b = ranks[i]["name"], ranks[j]["name"]
                alt = next((p["name"] for p in reversed(ranks[:(i + j) // 2 + 1])
                            if p["name"] not in {a, b}), None)
                recipe = self.engine.fuse((a, b))
                conflicts += alt != (recipe.result if recipe else None)
        self.assertEqual(conflicts, 109)

    def test_source_supported_saturation(self):
        # Ten independent PowerPyx examples are above the last ordinary result
        # rank (same outcome with / without all 21 DLC). No hardware claim.
        cases = (
            ("Metatron", "Asura", "Alilat"), ("Mara", "Lakshmi", "Ananta"),
            ("Susano-o", "Abaddon", "Arahabaki"), ("Susano-o", "Lakshmi", "Atavaka"),
            ("Futsunushi", "Lakshmi", "Cybele"), ("Saturnus", "Odin", "Daisoujou"),
            ("Scathach", "Odin", "Melchizedek"), ("Mara", "Futsunushi", "Thor"),
            ("Metatron", "Shiva", "Vishnu"), ("Abaddon", "Futsunushi", "Yurlungur"),
        )
        for a, b, expected in cases:
            self.check_pair(a, b, expected)
            winner = self.engine.by_name[expected]
            threshold = (self.engine.by_name[a]["level"] + self.engine.by_name[b]["level"]) // 2 + 1
            self.assertLess(winner["level"], threshold)
            self.assertEqual(winner, self.engine.ranks[winner["arcana"]][-1])
        overflow = [r for rs in self.engine.recipes.values() for r in rs if r.kind == "normal"
                    and self.engine.by_name[r.ingredients[0]]["arcana"] != self.engine.by_name[r.ingredients[1]]["arcana"]
                    and self.engine.by_name[r.result]["level"] <
                    sum(self.engine.by_name[n]["level"] for n in r.ingredients) // 2 + 1]
        self.assertEqual(len(overflow), 961)

    def test_every_independent_compendium_reference(self):
        # The guide is a non-DLC roster. Test its 173 explicit recipes using
        # the same pure rule with a filtered reference pool, not a feature or
        # a second unverified published DLC configuration. The actual engine
        # must match all 163 non-DLC-invariant cases and 10 computed alternatives.
        e = self.engine
        reference = self.reference["recipes"]
        alternatives = self.reference["computed_all_dlc_differences"]
        self.assertEqual(len(reference), 173)
        self.assertEqual(len(alternatives), 10)
        self.assertEqual(set(reference), {n for n, p in e.by_name.items() if not p["dlc"]})
        ranks = {arc: [row for row in values if not row["dlc"]] for arc, values in e.ranks.items()}
        matched = 0
        for expected, ingredients in reference.items():
            with self.subTest(expected=expected):
                pair = tuple(ingredients)
                self.assertTrue(all(not e.by_name[n]["dlc"] for n in pair))
                if frozenset(pair) in e.specials:
                    no_dlc = e.specials[frozenset(pair)]
                else:
                    self.assertEqual(len(pair), 2)
                    no_dlc = _normal_result(*(e.by_name[n] for n in pair), ranks, e.rules["arcana"])["name"]
                self.assertEqual(no_dlc, expected)
                actual = e.fuse(pair)
                self.assertIsNotNone(actual)
                self.assertEqual(actual.result, alternatives.get(expected, expected))
                self.assertEqual(e.fuse(pair[::-1]).result, actual.result)
                matched += actual.result == expected
        self.assertEqual(matched, 163)

    def test_all_specials_match_exact_source_and_override_normal(self):
        raw = load("raw_p3r/special-recipes.json")
        fixed = {n: frozenset(v) for n, v in raw.items()}
        self.assertEqual({row["result"]: frozenset(row["ingredients"]) for row in self.data["specials"]}, fixed)
        self.assertEqual(len(fixed), 22)
        self.assertEqual(sum(len(x) == 2 for x in fixed.values()), 2)
        for expected, ingredients in fixed.items():
            with self.subTest(expected=expected):
                recipes = self.engine.recipes[expected]
                self.assertEqual(len(recipes), 1)
                self.assertEqual((recipes[0].kind, frozenset(recipes[0].ingredients)), ("special", ingredients))
                self.assertNotIn(expected, [r["name"] for ranks in self.engine.ranks.values() for r in ranks])
                for pair in permutations(ingredients):
                    recipe = self.engine.fuse(pair)
                    self.assertEqual((recipe.result, recipe.kind, recipe.ingredients), (expected, "special", pair))
                subset = tuple(ingredients - {next(iter(ingredients))})
                if len(subset) >= 3:
                    self.assertIsNone(self.engine.fuse(subset))
                for other in ("Orpheus", "Apsaras"):
                    invalid = (*ingredients, other)
                    if len(invalid) > 6 or other in ingredients:
                        self.assertIsNone(self.engine.fuse(invalid))
        # Two dyad special results take precedence, regardless of sorting or current level.
        self.check_pair("Rangda", "Barong", "Shiva", kind="special", level=99)
        self.check_pair("Orpheus", "Thanatos", "Messiah", kind="special")
        for expected, info in self.reference["dlc_special_references"].items():
            self.assertEqual(frozenset(info["ingredients"]), fixed[expected])

    def test_skill_flags_and_reload_inheritance_masks(self):
        e = self.engine
        skills = {s["name"]: s for s in self.data["skills"]}
        raw_config = load("raw_p3r/comp-config.json")
        raw_skills = {s["a"][0]: s for s in load("raw_p3r/skill-data.json").values()}
        school_elems = ("slash", "strike", "pierce", "fire", "ice", "electric", "wind", "light", "dark",
                        "ailment", "healing", "support")
        # Independent exact bitset and donor flag comparison. Natural skills
        # remain available even if a school forbids inheriting that element.
        self.assertEqual(len(skills), 333)
        self.assertEqual(sum(s["transferable"] for s in skills.values()), 306)
        for name, row in e.by_name.items():
            mask = raw_config["inheritTypes"][row["inherits"]]
            rule = {"passive", "almighty"} | {school_elems[i] for i, bit in enumerate(mask) if bit == "1"}
            expected = set(row["skills"]) | {n for n, s in skills.items()
                       if s["element"] in rule and 1 <= raw_skills[n]["b"][0] <= 9}
            self.assertEqual(set(e.allowed[name]), expected)
        self.assertIn("Bufu", e.allowed["Jack Frost"])
        self.assertNotIn("Agi", e.allowed["Jack Frost"])
        self.assertIn("Power Slash", e.allowed["Futsunushi"])
        self.assertIn("Megido", e.allowed["Futsunushi"])
        self.assertNotIn("Agi", e.allowed["Futsunushi"])
        self.assertNotIn("Dia", e.allowed["Futsunushi"])
        self.assertIn("Unshaken Will", e.allowed["Orpheus"])
        # Reload Black Viper is Satan's native-only signature; DLC Drivers
        # are not transferable. Vanilla Persona 5 rules are never consulted.
        for skill, donors in (("Black Viper", {"Satan"}), ("Die For Me!", {"Alice"}),
                              ("Dark Driver", {"Arsene"}), ("Slash Driver", {"Cendrillon"}),
                              ("Sinful Shell", {"Satanael"}), ("Heaven's Blade", {"Michael", "Uriel"})):
            self.assertFalse(skills[skill]["transferable"])
            self.assertEqual({n for n, values in e.allowed.items() if skill in values}, donors)
        # Source-only Theurgy, cards and mutation-only skills aren't available
        # in ordinary native-donor builds. That is not an in-game impossibility.
        self.assertFalse({"Jack Brothers", "Cadenza", "Scarlet Havoc", "Magic Mastery", "Almighty Amp"} & skills.keys())
        self.assertTrue(all(0 <= level <= 99 for row in e.by_name.values() for level in row["skills"].values()))

    def test_all_pair_forward_reverse_consistency(self):
        e = self.engine
        index = {frozenset(r.ingredients): r for rs in e.recipes.values() for r in rs}
        self.assertEqual(len(index), 18684)
        self.assertEqual(Counter(r.kind for r in index.values()), {"normal": 18662, "special": 22})
        for pair in combinations(e.by_name, 2):
            actual = e.fuse(pair)
            self.assertEqual(actual, index.get(frozenset(pair)))
            reversed_recipe = e.fuse(pair[::-1])
            self.assertEqual(actual.result if actual else None, reversed_recipe.result if reversed_recipe else None)
            if actual:
                self.assertNotIn(actual.result, pair)
                self.assertIn(actual, e.recipes[actual.result])

    def assert_replay(self, target, owned, plan, progression=False):
        e = self.engine
        stock = Counter(plan.missing)
        chosen = {}
        self.assertEqual(len(plan.steps), plan.operations)
        for step in plan.steps:
            self.assertNotIn(step.result, owned)
            self.assertEqual(e.fuse(step.ingredients), step)
            self.assertEqual(chosen.setdefault(step.result, step), step)
            for name in step.ingredients:
                if name in owned:
                    continue
                if progression:
                    self.assertLess(e.by_name[name]["level"], e.by_name[step.result]["level"])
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
                self.assertFalse(e.by_name[name]["special"])
                leaves[name] += 1

        walk(target, set())
        self.assertEqual(leaves, Counter(plan.missing))
        self.assertEqual(steps, Counter(plan.steps))

    def test_progression_no_fake_leaves_and_owned_higher_terminal(self):
        e = self.engine
        target = "Orpheus"
        recipe = e.fuse(("Slime", "Legion"))
        cycle = e.fuse(("Orpheus", "Legion"))
        self.assertEqual((recipe.result, cycle.result), (target, "Slime"))
        # Both local recipes are valid; together they are cyclic. Planner
        # must not turn a blocked target into a fictitious acquisition leaf.
        self.assertTrue(e.recipes[target])
        self.assertFalse(progression_recipe_allowed(recipe, e.by_name, set()))
        with self.assertRaisesRegex(ValueError, NO_ROUTE):
            e.optimize(target, set(), mode="progression")
        classic = e.optimize(target, set(), mode="classic")
        self.assert_replay(target, set(), classic)
        owned = {"Slime", "Legion"}
        self.assertTrue(progression_recipe_allowed(recipe, e.by_name, owned))
        direct = e.optimize(target, owned, mode="progression")
        self.assertEqual((direct.missing, direct.operations), ([], 1))
        self.assert_replay(target, owned, direct, progression=True)
        self.assertEqual(e.optimize(target, {target}, mode="progression"), Plan([], 0, []))
        for blocked, ingredient in (("Orpheus Telos", "Messiah"), ("Satanael", "Lucifer")):
            with self.subTest(target=blocked):
                self.assertFalse(progression_recipe_allowed(e.recipes[blocked][0], e.by_name, set()))
                with self.assertRaisesRegex(ValueError, NO_ROUTE):
                    e.optimize(blocked, set(), mode="progression")
                owned = {ingredient}
                plan = e.optimize(blocked, owned, mode="progression")
                self.assert_replay(blocked, owned, plan, progression=True)
                self.assertIn(ingredient, plan.steps[-1].ingredients)

    def test_every_target_classic_and_progression_replay(self):
        e = self.engine
        before = {n: tuple(v) for n, v in e.recipes.items()}
        for target in e.by_name:
            with self.subTest(target=target, mode="classic"):
                self.assertTrue(e.recipes[target])
                plan = e.optimize(target, set())
                self.assertEqual(plan, e.optimize(target, set(), mode="classic"))
                self.assert_replay(target, set(), plan)
        for owned in (set(), {"Slime", "Legion"}, {"Messiah", "Lucifer", "Futsunushi"}):
            for target, cost in reference_costs(e, owned).items():
                with self.subTest(target=target, owned=sorted(owned), mode="progression"):
                    if cost is None:
                        with self.assertRaisesRegex(ValueError, NO_ROUTE):
                            e.optimize(target, owned, mode="progression")
                    else:
                        plan = e.optimize(target, owned, mode="progression")
                        self.assert_replay(target, owned, plan, progression=True)
                        self.assertEqual((len(plan.missing), sum(e.by_name[n]["level"] for n in plan.missing),
                                          sum(sum(e.by_name[n]["stats"]) for n in plan.missing), plan.operations), cost)
        self.assertEqual(before, {n: tuple(v) for n, v in e.recipes.items()})

    def test_wrong_edition_and_incomplete_data_fail_closed(self):
        for edition in ("p5", "p5r"):
            data = load(edition + ".json")
            with self.assertRaises(ValueError):
                ReloadFusion(*(data[k] for k in ("entities", "skills", "specials", "rules")))
        for mutation in ("masked", "arcana", "specials", "theurgy", "no_dlc"):
            broken = deepcopy(self.data)
            if mutation == "masked":
                broken["rules"]["inheritance"]["iceA"].append("fire")
            elif mutation == "arcana":
                broken["rules"]["arcana"]["Death"]["Aeon"] = "Fool"
            elif mutation == "specials":
                broken["specials"].pop()
            elif mutation == "theurgy":
                broken["entities"][0]["skills"][next(iter(broken["entities"][0]["skills"]))] = 5217
            else:
                broken["entities"] = [p for p in broken["entities"] if not p["dlc"]]
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                ReloadFusion(*(broken[k] for k in ("entities", "skills", "specials", "rules")))
        with self.assertRaisesRegex(ValueError, "Unknown Persona in this edition"):
            self.engine.optimize("Regent", set())
        with self.assertRaisesRegex(ValueError, "Unknown Persona in this edition"):
            self.engine.optimize("Orpheus", {"Regent"})


if __name__ == "__main__":
    unittest.main()
