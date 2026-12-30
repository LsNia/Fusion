"""Original PS2 P4 regressions against its exact offline source snapshot.

No network, game installation, live DB or production registry. Independently
captured original recipe facts are distinct from exhaustive computation of
modeled rules. Unverified Emperor/Tower triangle patterns are deliberately
excluded, not reported as impossible. All planning uses base levels only.
"""
from array import array
from collections import Counter, defaultdict
from copy import deepcopy
from itertools import combinations, permutations
import json
from pathlib import Path
import unittest

from app.fusion import Plan
from app.fusion_p4 import Persona4Fusion
from app.fusion_golden import GoldenFusion


DATA = Path(__file__).resolve().parents[1] / "data"
NO_ROUTE = r"^No lower-level fusion route is available\.$"
UNVERIFIED = r"^This fusion result is not yet verified\.$"


def load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def reference_costs(engine, owned):
    """Independent bottom-up additive DP for all strictly lower roots."""
    available = {name:(0,0,0,0) for name in owned}
    result = dict(available)
    levels = {n:p["level"]for n,p in engine.by_name.items()}
    for name in sorted(levels,key=levels.get):
        if name in owned:
            continue
        best=None
        for recipe in engine.recipes[name]:
            if any(child not in available or (child not in owned and levels[child]>=levels[name]) for child in recipe.ingredients):
                continue
            costs=[available[child]for child in recipe.ingredients]
            cost=tuple(sum(c[j]for c in costs)+(j==3)for j in range(4))
            if best is None or cost<best:
                best=cost
        independently_supplied=(1,levels[name],sum(engine.by_name[name]["stats"]),0)if not engine.by_name[name]["special"] else None
        result[name]=best if best is not None else (independently_supplied if not engine.recipes[name] else None)
        if independently_supplied is not None and (best is None or independently_supplied<best):
            best=independently_supplied
        if best is not None:
            available[name]=best
    return result


class Persona4FusionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=load("p4.json")
        assert cls.data["edition"]=="p4"
        cls.engine=Persona4Fusion(*(cls.data[k]for k in ("entities","skills","specials","rules")))

    def check(self,parts,expected,*,levels=None,kind="normal",all_orders=True):
        orders=permutations(range(len(parts))) if all_orders else [tuple(range(len(parts)))]
        for order in orders:
            ordered=tuple(parts[i]for i in order)
            current=tuple(levels[i]for i in order)if levels is not None else None
            with self.subTest(parts=ordered,current=current):
                if expected=="UNVERIFIED":
                    with self.assertRaisesRegex(ValueError,UNVERIFIED):
                        self.engine.fuse(ordered,current_levels=current)
                    continue
                actual=self.engine.fuse(ordered,current_levels=current)
                if expected is None:
                    self.assertIsNone(actual)
                else:
                    self.assertIsNotNone(actual)
                    self.assertEqual((actual.result,actual.ingredients,actual.kind),(expected,ordered,kind))
                    self.assertNotIn(actual.result,actual.ingredients)

    def test_original_independent_controls_and_all_fixed_sets(self):
        ref=load("p4_reference_recipes.json")
        self.assertEqual((ref["edition"],len(ref["examples"]),len(ref["specials"])),("p4",16,17))
        for row in ref["examples"]:
            self.check(row["ingredients"],row["result"],levels=row.get("current_levels"))
        actual={s["result"]:frozenset(s["ingredients"])for s in self.data["specials"]}
        self.assertEqual(actual,{n:frozenset(parts)for n,parts in ref["specials"].items()})
        for target,parts in ref["specials"].items():
            self.check(parts,target,kind="special",all_orders=len(parts)<=3)
            if len(parts)>3:
                self.check(parts[::-1],target,kind="special",all_orders=False)
        self.assertEqual(Counter(map(len,actual.values())),{2:3,3:1,4:4,5:4,6:4,12:1})
        self.assertEqual(self.engine.rules["triangle"]["Hermit"]["Hanged"],"Strength")
        self.assertEqual(self.engine.rules["triangle"]["Hanged"]["Hermit"],"Strength")
        # Original direct formula: 35+55 / 2 =45, so floor(mean)+1
        # is essential to obtain Cu Chulainn46. Avg-only cannot produce it.
        self.check(("Taotie","Abaddon"),"Cu Chulainn")
        self.check(("Niddhoggr","Lamia"),"Hitokoto-Nushi")
        self.check(("Fortuna","Atropos"),"Lachesis")
        self.check(("Abaddon","Arahabaki"),"White Rider")
        self.check(("Pixie","Orobas"),None)
        self.check(("Izanagi","Izanagi"),None)
        self.check(("Izanagi-no-Okami","Izanagi"),None)

    def test_distinct_edition_and_current_lead_dispute(self):
        p4g=load("p4g.json")
        golden=GoldenFusion(*(p4g[k]for k in ("entities","skills","specials","rules")))
        trio=("Valkyrie","Anzu","Slime")
        self.check(trio,"Anubis")  # actual original Judgement chart vs Golden Jester
        self.assertEqual(golden.fuse(trio).result,"Gurr")
        self.check(trio,"Taotie",levels=(16,15,2))
        self.check(trio,"Anubis",levels=(15,15,2))
        self.assertEqual(golden.fuse(trio,current_levels=(15,15,2)).result,"Gurr")
        self.check(trio,"Anubis",levels=(99,99,99))
        for order in permutations(range(3)):
            r=self.engine.fuse(tuple(trio[i]for i in order),current_levels=tuple((15,15,2)[i]for i in order))
            self.assertTrue(r.condition.startswith("Lead Persona: Anzu "))
        # Common normal charts/levels really agree; Golden-only material is
        # distinct, not an invented divergent shared-input dyad.
        self.check(("Jack Frost","Narcissus"),None)
        self.assertEqual(golden.fuse(("Jack Frost","Narcissus")).result,"King Frost")
        self.check(("Atavaka","Chernobog"),None)
        with self.assertRaisesRegex(ValueError,UNVERIFIED):
            golden.fuse(("Atavaka","Chernobog"))
        # The same two-low+lead cell becomes uncertain or valid depending
        # on current level order. Never pick either disputed chart value.
        trio=("Ukobach","Omoikane","Taotie")
        self.check(trio,"UNVERIFIED")
        self.check(trio,"UNVERIFIED",levels=(3,7,99))
        self.check(trio,"Ares",levels=(3,36,35))
        self.check(trio,"Power",levels=(36,7,35))
        self.check(trio,"Ares",levels=(3,35,35))
        self.assertEqual(golden.fuse(trio).result,"High Pixie")
        # Pinned mixed-triangle implementation skips only its first operand;
        # exclude both because original official guide forbids self-results.
        self.check(("Alraune","Anzu","Girimehkala"),"Sui-Ki")
        self.check(("Baal Zebul","Cerberus","Sandalphon"),None)
        self.check(("Abaddon","Alilat","Arahabaki"),None)
        self.check(("Surt","Thor","Isis"),None)
        self.check(("Izanagi","Legion","Ose"),"Decarabia")
        self.check(("Izanagi-no-Okami","Legion","Ose"),None)
        self.check(("Izanagi","Izanagi","Legion"),None)
        with self.assertRaisesRegex(ValueError,"cannot be lower than base levels"):
            self.engine.fuse(trio,current_levels=(2,7,35))
        with self.assertRaisesRegex(ValueError,"ordinary three-Persona"):
            self.engine.fuse(trio,level=35)
        with self.assertRaisesRegex(ValueError,"ordinary three-Persona"):
            self.engine.fuse(("Fortuna","Masakado"),current_levels=(35,69))
        with self.assertRaisesRegex(ValueError,"ordinary three-Persona"):
            self.engine.fuse(("Clotho","Lachesis","Atropos"),current_levels=(44,51,65))

    def test_exhaustive_original_packed_index_and_current_uncertainty(self):
        # Independent rank enumeration on ORIGINAL raw square, normal upper
        # / triangle lower. Use separately selected source decisions only,
        # never Golden chart or engine's own precomputed ranks/bin methods.
        e=self.engine
        raw=load("raw_p4/demon-data.json")
        chart=load("raw_p4/fusion-chart.json")
        fixed=load("raw_p4/special-recipes.json")
        arcs=chart["races"]; pos={a:i for i,a in enumerate(arcs)}
        names=sorted(raw); ids={name:i for i,name in enumerate(names)}
        self.assertEqual(set(names),set(e.by_name))
        level={n:p["lvl"]for n,p in raw.items()}; race={n:p["race"]for n,p in raw.items()}
        self.assertEqual(level,{n:p["level"]for n,p in e.by_name.items()})
        groups={a:sorted((n for n in names if race[n]==a and n not in fixed),key=level.get)for a in arcs}
        priority={n:(level[n],-pos[race[n]])for n in names if race[n]!="World"}
        specials={frozenset(parts):n for n,parts in fixed.items()}
        normal=lambda a,b:chart["table"][min(pos[a],pos[b])][max(pos[a],pos[b])]
        def triangle(a,b):
            if {a,b}=={"Hermit","Hanged"}:return "Strength"
            return chart["table"][max(pos[a],pos[b])][min(pos[a],pos[b])]
        disputed={"Emperor","Tower"}
        packed=defaultdict(lambda:array("I")); counts=Counter(); scopes=Counter()
        for arity in (2,3):
            for parts in combinations(priority,arity):
                if frozenset(parts)in specials:continue
                a,b=parts[:2]
                if arity==2:
                    cutoff=(level[a]+level[b])//2+1
                    if race[a]==race[b]:
                        result=next((n for n in reversed(groups[race[a]])if level[n]<=cutoff and n not in parts),None)
                    else:
                        j=normal(race[a],race[b]);
                        if j=="-":continue
                        group=groups[j]
                        result=next((n for n in group if level[n]>=cutoff and n not in parts),None)
                        if result is None and group:
                            self.assertNotIn(group[-1],parts)  # zero original self-output overflow
                            result=group[-1];scopes["dyad overflow"]+=1
                else:
                    # Any ingredient may be the highest current level after
                    # leveling to 99; verify exact ambiguity scope for all.
                    hits=0
                    for i,j,k in ((0,1,2),(1,0,2),(2,0,1)):
                        intermediate=normal(race[parts[j]],race[parts[k]])
                        if {intermediate,race[parts[i]]}==disputed:
                            hits+=1
                            current=tuple(99 if m==i else level[n]for m,n in enumerate(parts))
                            with self.assertRaisesRegex(ValueError,UNVERIFIED):e.fuse(parts,current_levels=current)
                    if hits:
                        scopes["any disputed set"]+=1
                        scopes["disputed lead scenarios"]+=hits
                    x,y,z=sorted(parts,key=priority.__getitem__)
                    intermediary=normal(race[x],race[y])
                    if intermediary=="-":continue
                    if {intermediary,race[z]}==disputed:
                        scopes["base disputed"]+=1
                        with self.assertRaisesRegex(ValueError,UNVERIFIED): e.fuse(parts)
                        continue
                    cutoff=sum(level[n]for n in parts)//3+5
                    group=groups[triangle(intermediary,race[z])]
                    result=next((n for n in group if level[n]>=cutoff and n not in parts),None)
                    if {intermediary,race[z]}=={"Hermit","Hanged"}:
                        scopes["corrected base"]+=1
                        self.assertIsNotNone(result)
                if result:
                    code=ids[a]*65536+ids[b]*256+(ids[parts[2]]if arity==3 else 255)
                    packed[result].append(code);counts[arity]+=1
        for i,row in enumerate(self.data["specials"]):
            self.assertEqual(frozenset(row["ingredients"]),frozenset(fixed[row["result"]]))
            packed[row["result"]].append(255*65536+i);counts["fixed"]+=1
        self.assertEqual(scopes,{"dyad overflow":594,"base disputed":3200,"any disputed set":6083,
                         "disputed lead scenarios":6293,"corrected base":6089})
        self.assertEqual(counts,{2:16585,3:978474,"fixed":17})
        self.assertEqual(sum(map(len,e.recipes.values())),995076)
        self.assertEqual(e.compact_index_bytes,15854996)
        for target in names:
            actual=e._reverse[ids[target]]
            self.assertEqual(len(actual),len(packed[target]))
            self.assertEqual(sorted(actual),sorted(packed[target]))
            self.assertEqual(len(actual),len(set(actual)))
            for offset in (0,max(0,len(actual)-3)):
                page,total=e.recipe_page(target,offset,3)
                self.assertEqual(total,len(actual))
                for recipe in page:
                    self.assertEqual(recipe,e.fuse(recipe.ingredients))

    def test_world_and_randomized_inheritance_eligibility(self):
        e=self.engine
        root=e.recipes["Izanagi-no-Okami"][0]
        self.assertEqual(len(root.ingredients),12)
        self.assertIn("True Ending",root.condition)
        self.assertEqual(e.fuse(root.ingredients),root)
        self.assertIsNone(e.fuse(root.ingredients[:-1]))
        self.assertIsNone(e.fuse((*root.ingredients[:-1],root.ingredients[0])))
        self.assertEqual(e._consumers[e._ids["Izanagi-no-Okami"]],array("I"))
        skills={s["name"]:s for s in self.data["skills"]}
        self.assertEqual((len(skills),sum(s["transferable"]for s in skills.values())),(275,261))
        self.assertEqual(set(e.allowed["Izanagi-no-Okami"]),set(e.by_name["Izanagi-no-Okami"]["skills"]))
        self.assertEqual(len(e.allowed["Izanagi-no-Okami"]),12)
        self.assertNotIn("Salvation",e.allowed["Izanagi-no-Okami"])
        self.assertIn("Black Viper",e.allowed["Satan"])
        self.assertNotIn("Black Viper",e.allowed["Izanagi"])
        self.assertIn("Hassou Tobi",e.allowed["Yoshitsune"])
        self.assertIn("Ziodyne",e.allowed["Yoshitsune"])
        self.assertNotIn("Agidyne",e.allowed["Yoshitsune"])
        self.assertIn("Heat Riser",e.allowed["Trumpeter"])
        self.assertIn("Debilitate",e.allowed["Trumpeter"])
        self.assertNotIn("Debilitate",e.allowed["Izanagi"])
        self.assertIn("Unshaken Will",e.allowed["Asura"])
        self.assertNotIn("Unshaken Will",e.allowed["Izanagi"])
        self.assertEqual(sum(row["elems"].count("s50")for row in e.by_name.values()),241)
        for name,row in e.by_name.items():
            self.assertTrue(set(row["skills"])<=set(e.allowed[name]))
            for skill in set(e.allowed[name])-set(row["skills"]):
                self.assertTrue(skills[skill]["transferable"])
                self.assertFalse(skills[skill]["unique"])
                self.assertIn(skills[skill]["element"],self.data["rules"]["inheritance"][row["inherits"]])
                self.assertTrue(any(skill in p["skills"]for n,p in e.by_name.items()if n!="Izanagi-no-Okami"))

    def test_paginated_reverse_complete_global_preferred(self):
        e=self.engine
        self.assertEqual(len(e.recipes["Anubis"]),28435)
        all_thor=list(e.recipes["Thor"])
        self.assertEqual(len(all_thor),13928)
        for offset in (0,100,13900,13927,13928,50000):
            self.assertEqual(e.recipe_page("Thor",offset,200),(all_thor[offset:offset+200],13928))
        owned={"Throne","Uriel","Yoshitsune"}
        recipe,total=e.preferred_recipe("Thor",owned,("Thor",),"progression")
        self.assertEqual((recipe,total),(all_thor[-1],1583))
        self.assertNotIn(recipe,all_thor[:100]);self.assertEqual(set(recipe.ingredients),owned)
        self.assertEqual(e.preferred_recipe("Thor",{"Thor"},("Loki","Thor"),"progression"),(None,0))
        for mode in ("classic","progression"):
            path={"Kin-Ki","Thor"}; choices=[]
            for r in all_thor:
                missing=[n for n in r.ingredients if n not in owned]
                if set(missing)&path or (mode=="progression" and any(e.by_name[n]["level"]>=65 for n in missing)):
                    continue
                choices.append(r)
            def order(r):
                lv=[e.by_name[n]["level"]for n in r.ingredients if n not in owned]
                return (max(lv,default=0),sum(lv),sum(sum(e.by_name[n]["stats"])for n in r.ingredients if n not in owned),len(lv))
            predicted=min(choices,key=order)if mode=="progression"else choices[0]
            self.assertEqual(e.preferred_recipe("Thor",owned,("Kin-Ki","Thor"),mode),(predicted,len(choices)))
        with self.assertRaisesRegex(ValueError,"Invalid recipe page"):
            e.recipe_page("Thor",0,201)

    def assert_replay(self,target,owned,plan,progression=False):
        e=self.engine; stock=Counter(plan.missing); chosen={}
        self.assertEqual(len(plan.steps),plan.operations)
        for step in plan.steps:
            self.assertEqual(e.fuse(step.ingredients),step)
            self.assertNotIn(step.result,owned)
            self.assertEqual(chosen.setdefault(step.result,step),step)
            for n in step.ingredients:
                if n in owned:continue
                if progression:self.assertLess(e.by_name[n]["level"],e.by_name[step.result]["level"])
                self.assertGreater(stock[n],0); stock[n]-=1
            stock[step.result]+=1
        self.assertTrue(target in owned or stock[target]==1)
        leaves,steps=Counter(),Counter()
        def walk(name,ancestors):
            self.assertNotIn(name,ancestors)
            if name in owned:self.assertNotIn(name,chosen)
            elif name in chosen:
                recipe=chosen[name];steps[recipe]+=1
                for child in recipe.ingredients:walk(child,ancestors|{name})
            else:
                self.assertFalse(e.by_name[name]["special"]);leaves[name]+=1
        walk(target,set())
        self.assertEqual((leaves,steps),(Counter(plan.missing),Counter(plan.steps)))

    def test_exact_progression_cost_and_classic_replay(self):
        e=self.engine
        with self.assertRaisesRegex(ValueError,NO_ROUTE):e.optimize("Pixie",set(),mode="progression")
        legacy=e.optimize("Pixie",set());self.assertEqual(legacy,e.optimize("Pixie",set(),mode="classic"))
        self.assert_replay("Pixie",set(),legacy)
        owned={"Jack Frost","Orobas"};p=e.optimize("Pixie",owned,mode="progression")
        self.assertEqual((p.missing,p.operations),([],1));self.assert_replay("Pixie",owned,p,True)
        self.assertEqual(e.optimize("Pixie",{"Pixie"},mode="progression"),Plan([],0,[]))
        world=set(e.recipes["Izanagi-no-Okami"][0].ingredients);p=e.optimize("Izanagi-no-Okami",world,mode="progression")
        self.assertEqual((p.missing,p.operations),([],1)); self.assert_replay("Izanagi-no-Okami",world,p,True)
        targets=("Anubis","Thor","Kali","Taotie","Izanagi","Pixie","Loki","Black Frost","Norn","Izanagi-no-Okami")
        for target in targets:self.assert_replay(target,set(),e.optimize(target,set()))
        for owned in (set(),{"Jack Frost","Orobas","Throne","Uriel","Yoshitsune"}):
            ref=reference_costs(e,owned);self.assertEqual(len(ref),187)
            for target in targets:
                cost=ref[target]
                with self.subTest(target=target,owned=sorted(owned)):
                    if cost is None:
                        with self.assertRaisesRegex(ValueError,NO_ROUTE):e.optimize(target,owned,mode="progression")
                    else:
                        p=e.optimize(target,owned,mode="progression");self.assert_replay(target,owned,p,True)
                        actual=(len(p.missing),sum(e.by_name[n]["level"]for n in p.missing),sum(sum(e.by_name[n]["stats"])for n in p.missing),p.operations)
                        self.assertEqual(actual,cost)

    def test_fail_closed_edition_and_source_marker(self):
        for edition in ("p5r","p5","p3r","p4g"):
            data=load(edition+".json")
            with self.assertRaises(ValueError):
                Persona4Fusion(*(data[k]for k in ("entities","skills","specials","rules")))
        for mutation in ("arcana","triangle","selected","marker","order","inheritance","special","metadata","affinity"):
            d=deepcopy(self.data)
            if mutation=="arcana":d["rules"]["arcana"]["Empress"]["Lovers"]="Hang"
            elif mutation=="triangle":d["rules"]["triangle"]["Empress"].pop("Lovers")
            elif mutation=="selected":d["rules"]["triangle"]["Hermit"]["Hanged"]=d["rules"]["triangle"]["Hanged"]["Hermit"]="Death"
            elif mutation=="marker":d["rules"]["unverified_triangle"]=[]
            elif mutation=="order":d["rules"]["arcana_order"].reverse()
            elif mutation=="inheritance":d["rules"]["inheritance"]["phys"].append("fire")
            elif mutation=="special":d["specials"].pop()
            elif mutation=="metadata":d["rules"]["metadata"]["max_ingredients"]=6
            elif mutation=="affinity":d["entities"][0]["elems"].append("-")
            with self.subTest(mutation=mutation),self.assertRaises(ValueError):
                Persona4Fusion(*(d[k]for k in ("entities","skills","specials","rules")))


if __name__=="__main__":
    unittest.main()
