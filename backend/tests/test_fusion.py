"""Royal-only, all-DLC cases; the fixture is the shipped edition snapshot, not an API cache."""
import json
from collections import Counter
from pathlib import Path
import unittest

from app.fusion import RoyalFusion


class RoyalFusionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        snapshot = Path(__file__).resolve().parents[1] / "data" / "p5r.json"
        data = json.loads(snapshot.read_text(encoding="utf-8"))
        cls.engine = RoyalFusion(*(data[key] for key in ("entities", "skills", "specials", "rules")))

    def check_pair(self, base, treasure, level, target):
        for ingredients in ((base, treasure), (treasure, base)):
            with self.subTest(ingredients=ingredients, level=level):
                recipe = self.engine.fuse(ingredients, level)
                if target is None:
                    self.assertIsNone(recipe)
                else:
                    self.assertIsNotNone(recipe)
                    self.assertEqual(recipe.result, target)
                    self.assertEqual(recipe.kind, "treasure")
                    self.assertEqual(recipe.ingredients, ingredients)

    def test_used_persona_does_not_consume_a_rank(self):
        # Paltheos GUTD and Omoteura's Royal candidate exclusions / Vishnu example.
        self.check_pair("Jack Frost", "Orichalcum", 15, "Jack-o'-Lantern")
        self.check_pair("Vishnu", "Regent", 89, "Raoul")

    def test_equal_level_is_not_a_rank_in_either_direction(self):
        self.check_pair("Jack-o'-Lantern", "Regent", 5, "Jack Frost")
        self.check_pair("Jack-o'-Lantern", "Queen's Necklace", 5, None)

    def test_not_enough_eligible_ranks(self):
        self.check_pair("Cait Sith", "Orichalcum", 6, None)

    def test_royal_levels_and_default_reverse_index(self):
        self.check_pair("Jack Frost", "Orichalcum", 10, None)  # Below Royal base Lv11.
        self.check_pair("Jack Frost", "Orichalcum", 100, None)
        self.check_pair("Jack Frost", "Orichalcum", None, "Jack-o'-Lantern")
        recipes = self.engine.recipes["Jack-o'-Lantern"]
        matching = [r for r in recipes if set(r.ingredients) == {"Jack Frost", "Orichalcum"}]
        self.assertEqual(len(matching), 1)
        self.assertEqual(matching[0].condition, "Jack Frost at Lv. 11.")

    def check_normal_pair(self, a, b, target):
        for ingredients in ((a, b), (b, a)):
            with self.subTest(ingredients=ingredients):
                recipe = self.engine.fuse(ingredients)
                if target is None:
                    self.assertIsNone(recipe)
                else:
                    self.assertIsNotNone(recipe)
                    self.assertEqual(recipe.result, target)
                    self.assertEqual(recipe.kind, "normal")
                    self.assertEqual(recipe.ingredients, ingredients)

    def test_same_arcana_even_sum_includes_next_level(self):
        # Omoteura's Royal example explicitly includes Raoul at Lv76 with DLC.
        self.check_normal_pair("Black Frost", "Vishnu", "Raoul")
        # Independent published Royal recipe calculators give these results too.
        self.check_normal_pair("Agathion", "Cerberus", "Ara Mitama")
        self.check_normal_pair("Bicorn", "Kumbhanda", "Naga")
        self.check_normal_pair("Slime", "White Rider", "Kin-Ki")

    def test_same_arcana_odd_sum_and_no_eligible_rank(self):
        # Paltheos' odd-sum case and Omoteura's no-result example.
        self.check_normal_pair("Ardha", "Raja Naga", "Byakko")
        self.check_normal_pair("Arsène", "Obariyon", None)

    def test_boundary_pair_in_reverse_index_and_optimizer(self):
        ingredients = {"Black Frost", "Vishnu"}
        recipes = [r for choices in self.engine.recipes.values() for r in choices
                   if set(r.ingredients) == ingredients]
        self.assertEqual(len(recipes), 1)
        self.assertEqual(recipes[0].result, "Raoul")
        plan = self.engine.optimize("Raoul", ingredients)
        self.assertEqual(plan.missing, [])
        self.assertEqual(plan.operations, 1)
        self.assertEqual(plan.steps, recipes)


    def test_maria_manual_cycle_is_not_an_optimized_plan(self):
        # Each local edge is valid in Royal. Chaining the three backward
        # would require Maria to create Maria; that is not an acquisition plan.
        for target, ingredients in (
            ("Maria", ("Baal", "Futsunushi")),
            ("Futsunushi", ("Alice", "Cybele")),
            ("Cybele", ("King Frost", "Maria")),
            # Separate sibling branches may both use a registered Persona.
            ("Baal", ("Queen Mab", "Metatron")),
            ("Futsunushi", ("Fafnir", "Metatron")),
        ):
            recipe = self.engine.fuse(ingredients)
            self.assertIsNotNone(recipe)
            self.assertEqual(recipe.result, target)
            self.assertEqual(recipe.kind, "normal")
            self.assertTrue(any(set(r.ingredients) == set(ingredients)
                                for r in self.engine.recipes[target]))

        # The optimizer minimizes independently supplied leaves, then fusions.
        # Empty inventory is NOT a promise that the two high-level missing
        # Personas can be obtained immediately in a player's current save.
        # Owned names model resummonable Compendium entries; missing and
        # intermediate non-owned occurrences are consumed individually.
        cases = (
            (set(), ["Baal", "Futsunushi"], 1),
            ({"Baal", "Futsunushi"}, [], 1),
            ({"Alice", "Cybele"}, [], 8),
            ({"King Frost"}, ["Baal", "Futsunushi"], 1),
            ({"Baal", "Alice", "King Frost"}, [], 6),
            ({"Arsène", "Pixie"}, [], 80),
            ({"Maria"}, [], 0),
        )
        for owned, missing, operations in cases:
            with self.subTest(owned=sorted(owned)):
                plan = self.engine.optimize("Maria", owned)
                self.assertEqual(plan.missing, missing)
                self.assertEqual(plan.operations, operations)

                self.assert_plan_replays("Maria", owned, plan)

    def test_all_royal_targets_have_acyclic_derivations(self):
        # Exercise every target under two finite fixtures. No game save,
        # live database, unlock assumption beyond the catalog, or network.
        for owned in (set(), {"Arsène", "Pixie"}):
            for target in self.engine.by_name:
                with self.subTest(target=target, owned=sorted(owned)):
                    self.assert_plan_replays(target, owned, self.engine.optimize(target, owned))

    def assert_plan_replays(self, target, owned, plan):
        self.assertEqual(plan.operations, len(plan.steps))

        chosen = {}
        stock = Counter(plan.missing)
        for step in plan.steps:
            # Each produced name has one chosen derivation, though it
            # may be required more than once in independent branches.
            self.assertEqual(chosen.setdefault(step.result, step), step)
            self.assertEqual(self.engine.fuse(step.ingredients), step)
            for ingredient in step.ingredients:
                if ingredient not in owned:
                    self.assertGreater(stock[ingredient], 0)
                    stock[ingredient] -= 1
            stock[step.result] += 1
        self.assertTrue(target in owned or stock[target] == 1)

        leaves = Counter()
        expanded_steps = Counter()

        def visit(name, ancestors):
            self.assertNotIn(name, ancestors)
            if step := chosen.get(name):
                expanded_steps[step] += 1
                for ingredient in step.ingredients:
                    visit(ingredient, ancestors | {name})
            elif name not in owned:
                leaves[name] += 1

        visit(target, set())
        self.assertEqual(leaves, Counter(plan.missing))
        self.assertEqual(expanded_steps, Counter(plan.steps))


class RoyalFusionApiTests(unittest.TestCase):
    def test_edition_scope_and_route(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from sqlalchemy.orm import Session

        from app import catalog
        from app.db import Base, get_db, make_engine
        from app.seed import seed

        # No local app database or user's records are opened by these requests.
        engine = make_engine("sqlite:///:memory:")
        self.addCleanup(engine.dispose)
        self.addCleanup(catalog._published.cache_clear)
        Base.metadata.create_all(engine)
        with Session(engine) as db, db.begin():
            seed(db)

        def test_db():
            with Session(engine) as db:
                yield db

        app = FastAPI()
        app.include_router(catalog.router, prefix="/api")
        app.dependency_overrides[get_db] = test_db
        pair = ["Black Frost", "Vishnu"]
        with TestClient(app, headers={"x-velvet": "1"}) as client:
            response = client.post("/api/games/p5r/fuse", json={"ingredients": pair})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["result"], "Raoul")
            response = client.get("/api/games/p5r/recipes", params={"target": "Raoul"})
            self.assertEqual(response.status_code, 200)
            self.assertTrue(any(set(r["ingredients"]) == set(pair) for r in response.json()))
            response = client.post("/api/games/p5r/optimize",
                                   json={"target": "Raoul", "owned": pair})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["missing"], [])
            self.assertEqual(response.json()["operations"], 1)
            self.assertEqual(response.json()["steps"][0]["result"], "Raoul")
            for edition in ("p5", "smt5"):
                with self.subTest(edition=edition):
                    response = client.post(f"/api/games/{edition}/fuse", json={"ingredients": pair})
                    self.assertEqual(response.status_code, 404)
