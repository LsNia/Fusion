"""Offline Golden adapter regressions: no game launch, live DB or registry.

The 205 guide recipes are independently captured factual examples. Exhaustive
base-level enumeration below verifies coverage of the modeled rules, not that
1.3 million routes were tested in-game. Three disputed self-output dyads are
explicitly outside the modeled set. Planning uses missing base-level/stat
proxies, not combat, yen, future current levels or actual acquisition gates.
"""
from array import array
from collections import Counter, defaultdict
from copy import deepcopy
from itertools import combinations, permutations
import json
from pathlib import Path
import unittest

from app.fusion import Plan
from app.fusion_golden import GoldenFusion


DATA = Path(__file__).resolve().parents[1] / "data"
NO_ROUTE = r"^No lower-level fusion route is available\.$"
UNVERIFIED = r"^This fusion result is not yet verified\.$"


def load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def reference_costs(engine, owned):
    """Independent bottom-up additive DP, one pass for all progression roots.

    An ordinary unowned dependency can be an independently supplied leaf. A
    non-owned target with actual recipes must be fused; it may not be silently
    changed to an acquisition leaf. A special cannot be a missing leaf.
    """
    available = {name: (0, 0, 0, 0) for name in owned}
    roots = dict(available)
    levels = {n: p["level"] for n, p in engine.by_name.items()}
    for name in sorted(levels, key=levels.get):
        if name in owned:
            continue
        best = None
        root_level = levels[name]
        for recipe in engine.recipes[name]:
            if any(child not in available or (child not in owned and levels[child] >= root_level)
                   for child in recipe.ingredients):
                continue
            costs = [available[child] for child in recipe.ingredients]
            cost = tuple(sum(c[j] for c in costs) + (j == 3) for j in range(4))
            if best is None or cost < best:
                best = cost
        independent = ((1, root_level, sum(engine.by_name[name]["stats"]), 0)
                       if not engine.by_name[name]["special"] else None)
        roots[name] = best if best is not None else (independent if not engine.recipes[name] else None)
        if independent is not None and (best is None or independent < best):
            best = independent
        if best is not None:
            available[name] = best
    return roots


class GoldenFusionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load("p4g.json")
        assert cls.data["edition"] == "p4g"
        cls.engine = GoldenFusion(*(cls.data[key] for key in ("entities", "skills", "specials", "rules")))

    def check(self, parts, expected, *, current=None, kind="normal", all_orders=True):
        orders = permutations(range(len(parts))) if all_orders else [tuple(range(len(parts)))]
        for order in orders:
            selected = tuple(parts[i] for i in order)
            levels = tuple(current[i] for i in order) if current is not None else None
            with self.subTest(parts=selected, current=levels):
                result = self.engine.fuse(selected, current_levels=levels)
                if expected is None:
                    self.assertIsNone(result)
                else:
                    self.assertIsNotNone(result)
                    self.assertEqual((result.result, result.ingredients, result.kind), (expected, selected, kind))
                    self.assertNotIn(result.result, result.ingredients)

    def test_independent_205_recipe_goldens(self):
        # Golden-only game-kouryaku.info/persona4g/persona.html. All ordinary
        # 47 triangle rows' specified lead also agrees with base-level order.
        source = load("p4g_reference_recipes.json")
        self.assertEqual((source["edition"], len(source["recipes"])), ("p4g", 205))
        counts = Counter()
        for expected, parts in source["recipes"].items():
            kind = "special" if self.engine.by_name[expected]["special"] else "normal"
            self.check(parts, expected, kind=kind, all_orders=len(parts) <= 3)
            if len(parts) > 3:
                self.check(parts[::-1], expected, kind=kind, all_orders=False)
            counts[(kind, len(parts))] += 1
        self.assertEqual(counts, {("normal", 2):141, ("normal", 3):47,
                                  ("special", 2):3, ("special", 3):1, ("special", 4):4,
                                  ("special", 5):4, ("special", 6):4, ("special", 12):1})

    def test_dyad_same_arcana_chart_and_disputed_boundaries(self):
        self.check(("Fortuna", "Yoshitsune"), "Thor")  # Omoteura Golden
        self.check(("Jack Frost", "Eligor"), "Xiezhai")  # Privespa
        self.check(("Fortuna", "Atropos"), "Lachesis")  # inclusive 51
        self.check(("Izanagi", "Obariyon"), "Yomotsu-Shikome")
        self.check(("Pixie", "Orobas"), None)
        self.check(("Yaksini", "Queen Mab"), "Yomotsu-Ikusa")  # independently corrected Hang
        self.assertEqual(self.engine.rules["arcana"]["Empress"]["Lovers"], "Hanged")
        # Golden Gameludens reverse rows independently support saturation and
        # skipping an ingredient if the next rank exists.
        self.check(("Abaddon", "Arahabaki"), "White Rider")
        self.check(("Alice", "Asura"), "Isis")
        self.check(("Baphomet", "Thor"), "Atavaka")
        self.check(("Chernobog", "Thor"), "Atavaka")
        for n in ("Chernobog", "Seiten Taisei", "Magatsu-Izanagi"):
            for parts in (("Atavaka", n), (n, "Atavaka")):
                with self.subTest(parts=parts), self.assertRaisesRegex(ValueError, UNVERIFIED):
                    self.engine.fuse(parts)
                for target in ("Thor", "Atavaka"):
                    self.assertFalse(any(frozenset(r.ingredients)==frozenset(parts) for r in self.engine.recipes[target]))
        self.check(("Jack Frost", "Jack Frost"), None)
        self.check(("Jack Frost", "Regent"), None)
        self.check(("Izanagi-no-Okami", "Izanagi"), None)

    def test_triangles_current_lead_ties_and_operand_exclusion(self):
        parts = ("Valkyrie", "Anzu", "Slime")
        self.check(parts, "Gurr")
        self.check(parts, "Taotie", current=(16, 15, 2))
        self.check(parts, "Gurr", current=(15, 15, 2))
        self.check(parts, "Gurr", current=(99, 99, 99))
        for order in permutations(range(3)):
            r = self.engine.fuse(tuple(parts[i] for i in order), current_levels=tuple((15, 15, 2)[i] for i in order))
            self.assertTrue(r.condition.startswith("Lead Persona: Anzu "))
        self.check(("Fortuna", "Atropos", "Yoshitsune"), "Surt")
        self.check(("Fortuna", "Atropos", "Yoshitsune"), "Yurlungur", current=(76, 65, 75))
        self.check(("Jack Frost", "Eligor", "Berith"), "Legion", current=(18,13,16))
        self.check(("Saki Mitama", "Obariyon", "Rakshasa"), "Titania")
        self.check(("King Frost", "Makami", "Neko Shogun"), "Decarabia", current=(32,27,32))
        self.check(("Norn", "Kartikeya", "Arahabaki"), "Baal Zebul")
        self.check(("Norn", "Kartikeya", "Arahabaki"), "Scathach", current=(77,75,73))
        self.check(("Izanagi", "Legion", "Ose"), "Decarabia")
        # Independent Golden reverse guide /combine/164/t3?mat=136 etc:
        # mixed triangles must skip BOTH input candidates, not only one.
        self.check(("Ukobach", "Nozuchi", "Yamata-no-Orochi"), "Alraune")
        self.check(("Forneus", "Nozuchi", "Yamata-no-Orochi"), "Alraune")
        self.check(("Ukobach", "Yamata-no-Orochi", "Alraune"), "Girimehkala")
        self.check(("Ukobach", "Nozuchi", "Yamata-no-Orochi"), "Alraune", current=(3,35,34))
        self.check(("Gurr", "Thor", "Atavaka"), None)  # all upward eligible operands
        self.check(("Izanagi", "White Rider", "Kartikeya"), None)  # only top candidate is an operand
        self.check(("Surt", "Thor", "Isis"), None)  # triple has no saturation
        self.check(("Izanagi", "Izanagi", "Legion"), None)
        self.check(("Izanagi-no-Okami", "Legion", "Ose"), None)
        with self.assertRaisesRegex(ValueError, "cannot be lower than base levels"):
            self.engine.fuse(parts, current_levels=(7,15,2))
        with self.assertRaisesRegex(ValueError, "ordinary three-Persona"):
            self.engine.fuse(("Fortuna", "Yoshitsune"), current_levels=(35,75))
        with self.assertRaisesRegex(ValueError, "ordinary three-Persona"):
            self.engine.fuse(parts, level=30)
        with self.assertRaisesRegex(ValueError, "ordinary three-Persona"):
            self.engine.fuse(("Clotho", "Lachesis", "Atropos"), current_levels=(44,51,65))

    def test_complete_compact_index_independent_enumeration(self):
        # Separate linear rank reference, all 204 non-World ingredient sets,
        # independent of engine bin tables/triple helper. Compare lossless
        # packed sets per target, not millions of materialized Recipe objects.
        e = self.engine
        p = e.by_name
        names = sorted(p)
        ids = {n:i for i,n in enumerate(names)}
        arcs = self.data["rules"]["arcana_order"]
        order = {a:i for i,a in enumerate(arcs)}
        level = {n:p[n]["level"] for n in names}
        race = {n:p[n]["arcana"] for n in names}
        normal, triple = (self.data["rules"][key] for key in ("arcana", "triangle"))
        ranks = {a:sorted((n for n in names if race[n]==a and not p[n]["special"]), key=level.get) for a in arcs}
        keys = {n:(level[n], -order[race[n]]) for n in names if race[n] != "World"}
        fixed = {frozenset(r["ingredients"]):i for i,r in enumerate(self.data["specials"])}
        expected = defaultdict(lambda:array("I"))
        uncertain = set()
        count = Counter()
        for arity in (2,3):
            for parts in combinations(keys,arity):
                if frozenset(parts) in fixed:
                    continue
                a,b = parts[:2]
                if arity == 2:
                    cutoff = (level[a]+level[b])//2+1
                    if race[a]==race[b]:
                        output = next((n for n in reversed(ranks[race[a]]) if level[n]<=cutoff and n not in parts), None)
                    else:
                        result_race = normal[race[a]].get(race[b])
                        if not result_race:
                            continue
                        group = ranks[result_race]
                        output = next((n for n in group if level[n]>=cutoff and n not in parts), None)
                        if output is None and group:
                            if group[-1] in parts:
                                uncertain.add(frozenset(parts))
                                continue
                            output = group[-1]
                else:
                    x,y,z = sorted(parts,key=keys.__getitem__)
                    intermediary = normal[race[x]].get(race[y])
                    if not intermediary:
                        continue
                    cutoff = sum(level[n] for n in parts)//3+5
                    group = ranks[triple[intermediary][race[z]]]
                    output = next((n for n in group if level[n]>=cutoff and n not in parts), None)
                if output:
                    packed = ids[a]*65536 + ids[b]*256 + (ids[parts[2]] if arity==3 else 255)
                    expected[output].append(packed)
                    count[arity] += 1
        for i,row in enumerate(self.data["specials"]):
            expected[row["result"]].append(255*65536+i)
            count["special"] += 1
        self.assertEqual(uncertain, {frozenset(("Atavaka",n)) for n in ("Chernobog","Seiten Taisei","Magatsu-Izanagi")})
        self.assertEqual(count, {2:20081,3:1306881,"special":17})
        self.assertEqual(sum(map(len,e.recipes.values())), 1326979)
        self.assertEqual(e.compact_index_bytes, 21151460)
        for target in names:
            with self.subTest(target=target):
                actual = e._reverse[ids[target]]
                self.assertEqual(len(actual), len(expected[target]))
                self.assertEqual(sorted(actual), sorted(expected[target]))
                self.assertEqual(len(actual), len(set(actual)))
                # Independently validate the paging/decode of every target's
                # two ends without storing millions of Python objects.
                for offset in (0,max(0,len(actual)-3)):
                    page,total = e.recipe_page(target,offset,3)
                    self.assertEqual(total,len(actual))
                    for recipe in page:
                        self.assertEqual(recipe,e.fuse(recipe.ingredients))

    def test_fixed_world_and_native_skill_inheritance(self):
        e = self.engine
        parts = tuple(next(s["ingredients"] for s in self.data["specials"] if s["result"]=="Izanagi-no-Okami"))
        self.assertEqual(len(parts),12)
        self.assertEqual(e.fuse(parts).result,"Izanagi-no-Okami")
        self.assertEqual(e.fuse(parts[::-1]).kind,"special")
        self.assertIn("True Ending",e.fuse(parts).condition)
        self.assertIsNone(e.fuse(parts[:-1]))
        self.assertIsNone(e.fuse((*parts[:-1],parts[0])))
        self.assertEqual(len(e.recipes["Izanagi-no-Okami"]),1)
        self.assertEqual(e._consumers[e._ids["Izanagi-no-Okami"]],array("I"))
        skills = {s["name"]:s for s in self.data["skills"]}
        self.assertEqual((len(skills),sum(s["transferable"] for s in skills.values())),(277,263))
        self.assertEqual(Counter(row["inherits"] for row in e.by_name.values()).keys(),self.data["rules"]["inheritance"].keys())
        self.assertIn("Black Viper",e.allowed["Satan"])
        self.assertNotIn("Black Viper",e.allowed["Izanagi"])
        self.assertIn("Hassou Tobi",e.allowed["Yoshitsune"])
        self.assertNotIn("Hassou Tobi",e.allowed["Izanagi-no-Okami"])
        self.assertIn("Heat Riser",e.allowed["Trumpeter"])
        self.assertIn("Debilitate",e.allowed["Trumpeter"])
        self.assertNotIn("Debilitate",e.allowed["Izanagi-no-Okami"])
        self.assertIn("Unshaken Will",e.allowed["Asura"])
        self.assertNotIn("Unshaken Will",e.allowed["Izanagi-no-Okami"])
        self.assertIn("Salvation",e.allowed["Izanagi-no-Okami"])  # Golden can inherit
        self.assertNotIn("Salvation",e.by_name["Izanagi-no-Okami"]["skills"])
        self.assertIn("Ziodyne",e.allowed["Yoshitsune"])  # naturally learned despite phys inheritance
        self.assertNotIn("Agidyne",e.allowed["Yoshitsune"])
        self.assertEqual(sum(row["elems"].count("s50") for row in e.by_name.values()),241)
        for name,row in e.by_name.items():
            self.assertTrue(set(row["skills"]) <= set(e.allowed[name]))
            allowed_elems = self.data["rules"]["inheritance"][row["inherits"]]
            for skill in set(e.allowed[name]) - set(row["skills"]):
                self.assertTrue(skills[skill]["transferable"])
                self.assertFalse(skills[skill]["unique"])
                self.assertIn(skills[skill]["element"],allowed_elems)

    def test_paged_reverse_and_global_preferred(self):
        e = self.engine
        self.assertEqual(len(e.recipes["Anubis"]),31589)
        self.assertEqual(len(e.recipes["Thor"]),18064)
        all_thor = list(e.recipes["Thor"])
        self.assertEqual(sum(len(r.ingredients)==2 for r in all_thor),223)
        for offset in (0,100,18000,18063,18064,30000):
            page,total = e.recipe_page("Thor",offset,200)
            self.assertEqual((page,total),(all_thor[offset:offset+200],18064))
        owned={"Throne","Uriel","Yoshitsune"}
        recipe,total = e.preferred_recipe("Thor",owned,("Thor",),"progression")
        self.assertEqual((recipe,total),(all_thor[-1],2142))
        self.assertNotIn(recipe,all_thor[:100])
        self.assertEqual(set(recipe.ingredients),owned)
        self.assertEqual(e.preferred_recipe("Thor",{"Thor"},("Loki","Thor"),"progression"),(None,0))
        for mode in ("classic","progression"):
            ancestors={"Thor","Kin-Ki"}
            choices=[]
            for r in all_thor:
                missing=[n for n in r.ingredients if n not in owned]
                if set(missing)&ancestors or (mode=="progression" and any(e.by_name[n]["level"]>=65 for n in missing)):
                    continue
                choices.append(r)
            def order(r):
                levels=[e.by_name[n]["level"] for n in r.ingredients if n not in owned]
                return (max(levels,default=0),sum(levels),sum(sum(e.by_name[n]["stats"]) for n in r.ingredients if n not in owned),len(levels))
            expected=min(choices,key=order) if mode=="progression" else choices[0]
            self.assertEqual(e.preferred_recipe("Thor",owned,("Kin-Ki","Thor"),mode),(expected,len(choices)))
        with self.assertRaisesRegex(ValueError,"Invalid recipe page"):
            e.recipe_page("Thor",0,201)

    def assert_replay(self,target,owned,plan,progression=False):
        e=self.engine
        stock=Counter(plan.missing)
        chosen={}
        self.assertEqual(len(plan.steps),plan.operations)
        for step in plan.steps:
            self.assertEqual(e.fuse(step.ingredients),step)
            self.assertNotIn(step.result,owned)
            self.assertEqual(chosen.setdefault(step.result,step),step)
            for n in step.ingredients:
                if n in owned:
                    continue
                if progression:
                    self.assertLess(e.by_name[n]["level"],e.by_name[step.result]["level"])
                self.assertGreater(stock[n],0)
                stock[n]-=1
            stock[step.result]+=1
        self.assertTrue(target in owned or stock[target]==1)
        leaves,steps=Counter(),Counter()
        def walk(name,ancestors):
            self.assertNotIn(name,ancestors)
            if name in owned:
                self.assertNotIn(name,chosen)
            elif name in chosen:
                recipe=chosen[name]
                steps[recipe]+=1
                for child in recipe.ingredients:
                    walk(child,ancestors|{name})
            else:
                self.assertFalse(e.by_name[name]["special"])
                leaves[name]+=1
        walk(target,set())
        self.assertEqual((leaves,steps),(Counter(plan.missing),Counter(plan.steps)))

    def test_progression_planner_cost_and_terminal_owned(self):
        e=self.engine
        with self.assertRaisesRegex(ValueError,NO_ROUTE):
            e.optimize("Pixie",set(),mode="progression")
        legacy=e.optimize("Pixie",set())
        self.assertEqual(legacy,e.optimize("Pixie",set(),mode="classic"))
        self.assert_replay("Pixie",set(),legacy)
        owned={"Jack Frost","Orobas"}
        direct=e.optimize("Pixie",owned,mode="progression")
        self.assertEqual((direct.missing,direct.operations),([],1))
        self.assert_replay("Pixie",owned,direct,True)
        self.assertEqual(e.optimize("Pixie",{"Pixie"},mode="progression"),Plan([],0,[]))
        world_parts=set(e.recipes["Izanagi-no-Okami"][0].ingredients)
        world=e.optimize("Izanagi-no-Okami",world_parts,mode="progression")
        self.assertEqual((world.missing,world.operations),([],1))
        self.assert_replay("Izanagi-no-Okami",world_parts,world,True)
        targets=("Gurr","Thor","Loki","Anubis","Pixie","Izanagi","Black Frost","Norn","Izanagi-no-Okami","Ose","Atavaka")
        for target in targets:
            self.assert_replay(target,set(),e.optimize(target,set()))
        for owned in (set(),{"Jack Frost","Orobas","Throne","Uriel","Yoshitsune"}):
            reference=reference_costs(e,owned)
            self.assertEqual(len(reference),205)
            for target in targets:
                cost=reference[target]
                with self.subTest(target=target,owned=sorted(owned)):
                    if cost is None:
                        with self.assertRaisesRegex(ValueError,NO_ROUTE):
                            e.optimize(target,owned,mode="progression")
                    else:
                        actual=e.optimize(target,owned,mode="progression")
                        self.assert_replay(target,owned,actual,True)
                        actual_cost=(len(actual.missing),sum(e.by_name[n]["level"] for n in actual.missing),
                            sum(sum(e.by_name[n]["stats"]) for n in actual.missing),actual.operations)
                        self.assertEqual(actual_cost,cost)

    def test_wrong_edition_and_incomplete_data_fail_closed(self):
        for edition in ("p5r","p5","p3r"):
            data=load(edition+".json")
            with self.assertRaises(ValueError):
                GoldenFusion(*(data[k] for k in ("entities","skills","specials","rules")))
        for mutation in ("arcana","triangle","order","inheritance","special","metadata","affinity"):
            data=deepcopy(self.data)
            if mutation=="arcana":data["rules"]["arcana"]["Empress"]["Lovers"]="Hang"
            elif mutation=="triangle":data["rules"]["triangle"]["Empress"].pop("Lovers")
            elif mutation=="order":data["rules"]["arcana_order"].reverse()
            elif mutation=="inheritance":data["rules"]["inheritance"]["phys"].append("fire")
            elif mutation=="special":data["specials"].pop()
            elif mutation=="metadata":data["rules"]["metadata"]["max_ingredients"]=6
            elif mutation=="affinity":data["entities"][0]["elems"].append("-")
            with self.subTest(mutation=mutation),self.assertRaises(ValueError):
                GoldenFusion(*(data[k] for k in ("entities","skills","specials","rules")))


if __name__ == "__main__":
    unittest.main()
