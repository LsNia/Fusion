"""Offline witnesses on all five published edition snapshots.

Replay is independent of planner internal capacity/level helpers, except for
focused negative tests of the helper which checks a base-index candidate.
No live save, database, network, or game execution. A witness is conditional
on native copies, unlocks, actual level checks and PS2 random eligibility.
"""
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
import json
from time import monotonic

from app.fusion import RoyalFusion
from app.fusion_vanilla import VanillaFusion
from app.fusion_reload import ReloadFusion
from app.fusion_golden import GoldenFusion
from app.fusion_p4 import Persona4Fusion
from app.fusion_build import plan_build, _actual_recipe

DATA = Path(__file__).resolve().parents[1] / 'data'
EDITIONS = {'p5r':RoyalFusion,'p5':VanillaFusion,'p3r':ReloadFusion,'p4g':GoldenFusion,'p4':Persona4Fusion}


class SkillBuildTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = {edition:json.loads((DATA/(edition+'.json')).read_text(encoding='utf-8')) for edition in EDITIONS}
        cls.engines = {edition:factory(*(cls.data[edition][k]for k in ('entities','skills','specials','rules')))
                       for edition,factory in EDITIONS.items()}

    def replay(self,g,plan,owned):
        e=self.engines[g]
        self.assertEqual((plan.status,plan.reason,plan.basis,plan.randomized),('found',None,'base_recipes_actual_levels',g=='p4'))
        self.assertEqual(plan.final_id,len(plan.nodes))
        self.assertLessEqual(len(plan.nodes),128)
        stock={}; consumed=[]; missing=[]; all_nodes={}
        skilldb={s['name']:s for s in self.data[g]['skills']}
        for i,node in enumerate(plan.nodes,1):
            self.assertEqual(node.id,i)
            row=e.by_name[node.persona]; natural=row['skills']; held=set(node.skills)
            initial={s for s,lv in natural.items() if lv<=row['level']}
            self.assertEqual(set(node.initial_skills),initial)
            self.assertEqual(len(node.skills),len(held)); self.assertLessEqual(len(held),8)
            self.assertGreaterEqual(node.level,row['level']); self.assertLessEqual(node.level,99)
            native={s.skill:s.learned_at for s in node.native}
            self.assertEqual(native,{s:natural[s]for s in held if s in natural})
            self.assertTrue(all(lv<=node.level for lv in native.values()))
            # Effective level only rises for explicitly modeled native learning.
            self.assertIn(node.level,{row['level'],*natural.values()})
            transfers={s.skill:s.from_id for s in node.transfers}
            self.assertEqual(len(transfers),len(node.transfers))
            self.assertTrue(held<=set(native)|set(transfers))
            if node.origin!='fusion':
                self.assertIsNone(node.recipe); self.assertFalse(node.ingredients or transfers)
                self.assertEqual(node.capacity,0); self.assertIsNone(node.capacity_evidence)
                self.assertEqual(held,set(native))
                if node.origin=='owned': self.assertIn(node.persona,owned)
                else:
                    self.assertEqual(node.origin,'acquire'); self.assertNotIn(node.persona,owned)
                    self.assertFalse(row['special']); missing.append(node.persona)
            else:
                self.assertIsNotNone(node.recipe); self.assertEqual(len(node.ingredients),len(set(node.ingredients)))
                parents=[stock.pop(j)for j in node.ingredients]; consumed.extend(node.ingredients)
                names=tuple(p.persona for p in parents)
                self.assertEqual(names,node.recipe.ingredients)
                if plan.mode=='progression':
                    for p in parents:
                        if p.origin!='owned': self.assertLess(e.by_name[p.persona]['level'],row['level'])
                if g in ('p5','p5r') and node.recipe.kind=='treasure':
                    lv=next(p.level for p in parents if not e.by_name[p.persona]['treasure'])
                    actual=e.fuse(names,level=lv)
                elif g in ('p4','p4g') and node.recipe.kind=='normal' and len(names)==3:
                    actual=e.fuse(names,current_levels=tuple(p.level for p in parents))
                else: actual=e.fuse(names)
                self.assertEqual(actual,node.recipe); self.assertEqual(actual.result,node.persona)
                present=set().union(*(set(p.skills)for p in parents))
                eligible=present.intersection(e.allowed[node.persona]).difference(natural)
                # Independently check actual transfer flags and recipient mask
                # instead of trusting planner's global allowed-list alone.
                for skill,source in transfers.items():
                    self.assertIn(source,node.ingredients)
                    self.assertIn(skill,all_nodes[source].skills)
                    self.assertIn(skill,eligible)
                    self.assertTrue(skilldb[skill]['transferable'])
                    self.assertFalse(skilldb[skill]['unique'])
                    self.assertIn(skilldb[skill]['element'],e.rules['inheritance'][row['inherits']])
                occupied=sum(len(p.skills)for p in parents)
                conservative=g in ('p3r','p4','p4g')
                counted=len(eligible)if conservative else occupied
                bins=[(1 if conservative else 3,1),(6,2),(9,3),(12,4),(24,5)]
                if g not in ('p4','p4g'): bins.append((32,6))
                cap=min(max((v for threshold,v in bins if counted>=threshold),default=0),8-len(initial),len(eligible))
                self.assertEqual(node.capacity,cap); self.assertLessEqual(len(transfers),cap)
                evidence=node.capacity_evidence; self.assertIsNotNone(evidence)
                self.assertEqual((evidence.input_occupied_count,evidence.counted_skills,evidence.result_innate_count,evidence.conservative),
                                 (occupied,counted,len(initial),conservative))
                self.assertEqual(evidence.basis,'distinct_eligible_known' if conservative else 'occupied_known')
                self.assertLessEqual(len(initial|set(transfers)),8)
            stock[i]=node; all_nodes[i]=node
        self.assertEqual(set(stock),{plan.final_id}); self.assertEqual(len(consumed),len(set(consumed)))
        self.assertEqual(plan.operations,sum(n.origin=='fusion'for n in plan.nodes)); self.assertEqual(plan.missing,missing)
        root=stock[plan.final_id]; self.assertEqual(root.persona,plan.target); self.assertTrue(set(plan.wanted)<=set(root.skills))
        def lineage(i,ancestors):
            n=all_nodes[i]
            if n.persona in ancestors:
                self.assertEqual(n.origin,'owned'); self.assertFalse(n.ingredients)
            for j in n.ingredients: lineage(j,ancestors|{n.persona})
        lineage(plan.final_id,set())
        if plan.target not in owned and e.recipes[plan.target]: self.assertEqual(root.origin,'fusion')
        return root

    def test_depth_two_native_sources_and_independent_occurrences(self):
        controls={'p5r':('Incubus','Eiha'),'p5':('Kelpie','Agi'),'p3r':('Silky','Rakunda'),
                  'p4g':('Sandman','Rakukaja'),'p4':('Sandman','Rakukaja')}
        for g,(target,skill) in controls.items():
            with self.subTest(game=g):
                e=self.engines[g]; before=e.optimize(target,set(),mode='progression')
                plan=plan_build(e,g,target,[skill],set())
                root=self.replay(g,plan,set())
                self.assertEqual(plan.operations,2)
                n=next(n for n in plan.nodes if n.id==next(t.from_id for t in root.transfers if t.skill==skill))
                self.assertEqual(n.origin,'fusion'); self.assertIn(skill,n.skills)
                if g in ('p5','p4','p4g'):
                    self.assertTrue(any(v>1 for v in Counter(x.persona for x in plan.nodes if x.origin!='fusion').values()))
                self.assertEqual(e.optimize(target,set(),mode='progression'),before)

    def test_joint_transfers_and_future_native(self):
        controls={
            'p5r':('Onmoraki',['Endure','Tarunda','Agi'],{'Agathion','Orpheus F'},13),
            'p5':('Makami',['Baisudi','Bufu','Mafrei'],{'Apsaras','Jack Frost'},17),
            'p3r':('Nigi Mitama',['Bash','Bufu','Magaru'],{'Ara Mitama','Valkyrie'},14),
            'p4g':('Orobas',['Cleave','Dia','Dodge Ice'],{'Angel','Izanagi','Pixie'},10),
            'p4':('Orobas',['Cleave','Dia','Dodge Ice'],{'Angel','Izanagi','Pixie'},10)}
        for g,(target,wanted,owned,level) in controls.items():
            with self.subTest(game=g):
                plan=plan_build(self.engines[g],g,target,wanted,owned)
                root=self.replay(g,plan,owned)
                self.assertEqual(plan.operations,1); self.assertGreaterEqual(root.capacity,2)
                self.assertEqual(root.level,level)
                inherited={x.skill:x.from_id for x in root.transfers}
                self.assertTrue(set(wanted[:2])<=inherited.keys())
                if g!='p5r': self.assertNotEqual(inherited[wanted[0]],inherited[wanted[1]])
                self.assertIn((wanted[-1],level),[(n.skill,n.learned_at)for n in root.native])

    def test_independent_guide_native_donor_controls_and_training(self):
        # Factual guide recipes captured in data/skill_inheritance_reference;
        # allow exact source roster (all DLC/unlocks) rather than assuming a
        # differently configured guide's result. The choices are actual plans.
        controls=[('p5','Shiisaa','Frei',{'Jack Frost','Makami'},'Makami',15),
                  ('p5r','Ame-no-Uzume','Frei',{'Suzaku','Berith'},'Suzaku',16),
                  ('p5r','Neko Shogun','Dekaja',{'Anzu','Kodama','Sudama'},'Anzu',28),
                  ('p3r','Titania','Matarukaja',{'Black Frost','Throne'},'Black Frost',37),
                  ('p4g','Jack Frost','Auto-Sukukaja',{'Anzu','Apsaras','Sylph'},'Anzu',20),
                  ('p4','Jack Frost','Auto-Sukukaja',{'Anzu','Apsaras','Sylph'},'Anzu',20)]
        for g,target,skill,owned,donor,level in controls:
            with self.subTest(game=g,target=target,skill=skill):
                plan=plan_build(self.engines[g],g,target,[skill],owned)
                root=self.replay(g,plan,owned)
                self.assertEqual(plan.operations,1)
                material=plan.nodes[next(t.from_id for t in root.transfers if t.skill==skill)-1]
                self.assertEqual((material.persona,material.level),(donor,level))
                self.assertIn(skill,material.skills)
        for g in ('p4','p4g'):
            # Fixed Black Frost needs a real carried skill, not merely a
            # global compatible list. Another valid donor chain can replace
            # the guide's specific Jack Frost intermediary.
            e=self.engines[g]; owned={'Pixie','Pyro Jack','King Frost','Anzu','Ghoul','Apsaras'}
            plan=plan_build(e,g,'Black Frost',['Auto-Sukukaja'],owned)
            root=self.replay(g,plan,owned)
            self.assertEqual(plan.operations,2)
            self.assertEqual(root.recipe.kind,'special')
            carrier=plan.nodes[next(t.from_id for t in root.transfers if t.skill=='Auto-Sukukaja')-1]
            self.assertEqual(carrier.origin,'fusion')

    def test_ineligible_owned_is_not_known_inherited_and_native_training(self):
        for g,e in self.engines.items():
            with self.subTest(game=g):
                for skill in ('Agi',):
                    p=plan_build(e,g,'Jack Frost',[skill],{'Jack Frost'})
                    self.assertEqual((p.status,p.reason,p.nodes),('unsupported','skill_unavailable',[]))
                p=plan_build(e,g,'Jack Frost',['Dia'],{'Jack Frost'})
                self.assertEqual(self.replay(g,p,{'Jack Frost'}).origin,'fusion')
                skill='Ice Boost' if g in ('p4','p4g') else 'Mabufu'
                p=plan_build(e,g,'Jack Frost',[skill],{'Jack Frost'})
                root=self.replay(g,p,{'Jack Frost'})
                self.assertEqual(root.origin,'owned'); self.assertEqual(root.level,e.by_name['Jack Frost']['skills'][skill])
                self.assertFalse(root.transfers)
                # Without an owned mark, target native-only still requires a
                # modeled fusion if reverse recipes exist.
                p=plan_build(e,g,'Jack Frost',[skill],set(),mode='classic')
                self.assertEqual(self.replay(g,p,set()).origin,'fusion')

    def test_actual_level_sensitive_edges_cannot_replay_base_route(self):
        cases=[('p5r',('Obariyon','Regent'),(12,10),'Arsène','Orpheus F'),
               ('p5',('Koropokguru',"Queen's Necklace"),(14,15),'Bicorn','Ippon-Datara'),
               ('p4g',('Angel','Izanagi','Pixie'),(4,5,2),'Orobas','Senri'),
               ('p4',('Angel','Izanagi','Pixie'),(4,5,2),'Orobas','Senri')]
        for g,parts,levels,base,raised in cases:
            with self.subTest(game=g):
                e=self.engines[g]; recipe=e.fuse(parts)
                self.assertEqual(recipe.result,base)
                children=tuple(SimpleNamespace(persona=n,level=lv)for n,lv in zip(parts,levels))
                actual=e.fuse(parts,current_levels=levels)if g.startswith('p4') else e.fuse(parts,level=levels[0])
                self.assertEqual(actual.result,raised)
                self.assertIsNone(_actual_recipe(e,g,recipe,children))
                # True base-level candidate remains usable.
                exact=tuple(SimpleNamespace(persona=n,level=e.by_name[n]['level'])for n in parts)
                self.assertEqual(_actual_recipe(e,g,recipe,exact),recipe)

    def test_eight_skill_proof_and_bounded_incomplete(self):
        for g,e in self.engines.items():
            wanted=[s for s in e.allowed['Jack Frost'] if s not in e.by_name['Jack Frost']['skills']][:8]
            p=plan_build(e,g,'Jack Frost',wanted,set())
            self.assertEqual((p.status,p.reason,p.nodes,p.final_id),('not_found','native_capacity',[],None))
        e=self.engines['p4g']; natural=e.by_name['Anubis']['skills']
        selected=list(natural)[:3]+[s for s in e.allowed['Anubis'] if s not in natural][:5]
        started=monotonic(); p=plan_build(e,'p4g','Anubis',selected,set())
        self.assertLess(monotonic()-started,4.0)
        if p.status=='found': self.replay('p4g',p,set())
        else: self.assertEqual(p.status,'incomplete'); self.assertFalse(p.nodes)
        with patch('app.fusion_build.MAX_WORK',1):
            p=plan_build(e,'p4g','Sandman',['Rakukaja'],set())
            self.assertEqual((p.status,p.reason,p.nodes,p.final_id),('incomplete','search_limit',[],None))

    def test_ps2_world_native_only_is_not_twelve_slots(self):
        e=self.engines['p4']; target='Izanagi-no-Okami'; native=e.by_name[target]['skills']
        self.assertEqual(len(native),12)
        p=plan_build(e,'p4',target,list(native)[-8:],{target},mode='classic')
        root=self.replay('p4',p,{target})
        self.assertEqual((root.level,len(root.skills),root.origin),(99,8,'owned'))
        self.assertTrue(set(p.wanted)<=set(root.skills)); self.assertFalse(root.transfers)
        p=plan_build(e,'p4',target,['Dia'],{target})
        self.assertEqual((p.status,p.reason),('unsupported','skill_unavailable'))
