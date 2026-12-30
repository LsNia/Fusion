"""Strikers fixed-recipe and separate cascade regression.

The oracle never computes a Persona 5 Arcana result. It checks every
published row against the fixed-identity and minimum-level APIs, and
independently finds graph reachability and replays all plan occurrences.
No database, actual game state, PP price or skill-route assumptions.
"""
from collections import Counter
from copy import deepcopy
from itertools import combinations, permutations
from pathlib import Path
import json
import random
import unittest

from app.fusion_strikers import StrikersFusion


DATA=Path(__file__).resolve().parents[1]/'data'
BASIS='verified_fixed_recipes'


def read(name):
    return json.loads((DATA/name).read_text(encoding='utf-8'))


def construct(snapshot):
    return StrikersFusion(*(snapshot[k] for k in ('entities','skills','specials','rules')))


class StrikersFusionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.snapshot=read('p5s.json')
        cls.engine=construct(cls.snapshot)
        cls.names=set(cls.engine.by_name)
        cls.source_rows=cls.snapshot['rules']['strikers_recipes']
        cls.acquisitions=cls.snapshot['rules']['strikers_acquisitions']
        cls.source_recipe_keys={
            target:{tuple(sorted((i['name'],i['min_level']) for i in row['ingredients']))
                    for row in rows}
            for target,rows in cls.source_rows.items()
        }

    def test_exact_edition_no_generic_formula_or_skill_route(self):
        e=self.engine
        self.assertEqual(len(e.by_name),67)
        self.assertEqual(self.snapshot['specials'],[])
        self.assertEqual(set(self.source_rows),self.names)
        for attr in ('fuse','recipes','optimize','preferred_recipe','allowed',
                     'spell_fuse','card_catalog','material_cards'):
            self.assertFalse(hasattr(e,attr))
        for name in ('p5r.json','p5.json','p3r.json','p1-psp.json'):
            with self.assertRaises(ValueError):
                construct(read(name))
        self.assertIn('Arsene',e.acquisitions)
        for name,source in self.acquisitions.items():
            self.assertEqual(dict(e.acquisitions[name]),source)
            self.assertTrue(source['area'])
        with self.assertRaises(TypeError):
            e.acquisitions['Arsene']['area']='not a source'

    def test_independent_source_minimum_controls_and_result_selection(self):
        e=self.engine
        # Original Japanese GameWith fixed result list:
        # https://gamewith.jp/p5s/article/show/187306
        # Same species set different RESULT selection and minima; independent
        # Prison Mail guide https://www.rpgsite.net/feature/10783-persona-5-strikers-prison-mail-all-solutions-for-lavenzas-fusion-requests
        # documents the two target choices. Additional skill-learning levels
        # in that guide are not substituted for the actual recipe minima.
        result=e.match(('Setanta','Principality'),(26,27))
        rows={r['recipe']['result']:r for r in result['recipes']}
        self.assertEqual(rows['Kaiwan']['level_status'],'met')
        self.assertEqual(rows['Mitra']['level_status'],'missing')
        self.assertEqual(next(c for c in rows['Mitra']['checks'] if c['name']=='Setanta')['missing_levels'],5)
        raised=e.match(('Principality','Setanta'),(27,31))
        raised_rows={r['recipe']['result']:r for r in raised['recipes']}
        self.assertEqual(raised_rows['Kaiwan']['level_status'],'met')
        self.assertEqual(raised_rows['Mitra']['level_status'],'met')
        forced=e.match(('Setanta','Principality'),(31,27),target='Kaiwan')
        self.assertEqual([r['recipe']['result'] for r in forced['recipes']],['Kaiwan'])
        unknown=e.match(('Setanta','Principality'))
        self.assertTrue(all(r['level_status']=='unknown' for r in unknown['recipes']))
        # Both high-minimum and low-minimum choices with the same pair.
        r=e.match(('Slime','Succubus'),(12,11))
        by_target={m['recipe']['result']:m for m in r['recipes']}
        self.assertEqual(by_target['High Pixie']['level_status'],'met')
        self.assertEqual(by_target['Unicorn']['level_status'],'missing')
        self.assertEqual({c['name']:c['min_level'] for c in by_target['Unicorn']['checks']},
                         {'Slime':35,'Succubus':33})
        # Distinguish level gate from exact species identity and do not infer
        # other P5 Arcana combinations from the actual level.
        controls=(
            ('Arsene',(('High Pixie',16),("Jack-o'-Lantern",2))),
            ('King Frost',(('Jack Frost',40),("Jack-o'-Lantern",40))),
            ('Black Frost',(("Jack-o'-Lantern",45),('King Frost',65),('Jack Frost',45))),
            ('Alice',(('Nebiros',65),('Lilith',65),('Bugs',65),('Dominion',65))),
            ('Metatron',(('Archangel',60),('Principality',60),('Trumpeter',65),('Dominion',65))),
            ('Lucifer',(('Black Frost',67),('Mara',72),('Metatron',80),('Alice',75),('Yoshitsune',78))),
        )
        for target,ingredients in controls:
            with self.subTest(target=target):
                row=e.match(tuple(n for n,lv in ingredients),tuple(lv for n,lv in ingredients),target)
                self.assertEqual(row['status'],'matches')
                self.assertEqual(row['recipes'][0]['level_status'],'met')
                self.assertEqual({(i['name'],i['min_level']) for i in row['recipes'][0]['recipe']['ingredients']},
                                 set(ingredients))
        self.assertIn('New Game',e.requirements('Lucifer')['recipes'][0]['condition'] or '')

    def test_every_documented_recipe_all_permutations_and_levels(self):
        e=self.engine
        all_pairs={}
        row_count=0;direct_count=0
        for target in sorted(self.names):
            response=e.requirements(target)
            self.assertEqual(response['target'],target)
            self.assertEqual(response['basis'],BASIS)
            self.assertEqual({tuple(sorted((i['name'],i['min_level'])for i in r['ingredients']))
                              for r in response['recipes']},self.source_recipe_keys[target])
            for row in response['recipes']:
                row_count+=1
                self.assertEqual(row['result'],target)
                self.assertEqual(row['condition'],e.by_name[target].get('condition') or None)
                all_pairs.setdefault(frozenset(i['name'] for i in row['ingredients']),set()).add(target)
                for order in permutations(row['ingredients']):
                    direct_count+=1
                    result=e.match(tuple(i['name']for i in order),
                                   tuple(i['min_level'] for i in order),target)
                    self.assertEqual(result['status'],'matches')
                    self.assertEqual(len(result['recipes']),1)
                    self.assertEqual(result['recipes'][0]['recipe'],row)
                    self.assertEqual(result['recipes'][0]['level_status'],'met')
                    self.assertEqual([c['missing_levels'] for c in result['recipes'][0]['checks']],
                                     [0]*len(order))
                names=tuple(i['name']for i in row['ingredients'])
                minima=tuple(i['min_level']for i in row['ingredients'])
                for idx,i in enumerate(row['ingredients']):
                    if i['min_level']>e.by_name[i['name']]['level']:
                        levels=list(minima);levels[idx]-=1
                        result=e.match(names,tuple(levels),target)['recipes'][0]
                        self.assertEqual(result['level_status'],'missing')
                        self.assertEqual(result['checks'][idx]['missing_levels'],1)
                # Omitted levels are UNKNOWN, never silently equal base.
                unknown=e.match(names,target=target)['recipes'][0]
                self.assertEqual(unknown['level_status'],'unknown')
                self.assertTrue(all(c['current_level'] is None and c['missing_levels'] is None
                                    for c in unknown['checks']))
        self.assertEqual(row_count,sum(map(len,self.source_rows.values())))
        self.assertGreater(direct_count,row_count*2)
        for ingredients in combinations(sorted(self.names),2):
            result=e.match(ingredients)
            expected=all_pairs.get(frozenset(ingredients),set())
            self.assertEqual({m['recipe']['result'] for m in result['recipes']},expected)
            self.assertEqual(result['status'],'matches' if expected else 'no_verified_recipe')
        # High current levels cannot conjure an unlisted recipe.
        absent=next(pair for pair in combinations(sorted(self.names),2)
                    if frozenset(pair) not in all_pairs)
        self.assertEqual(e.match(absent,(99,99))['status'],'no_verified_recipe')

    def test_invalid_inputs_and_immutable_response(self):
        e=self.engine
        for args in (
            (('Arsene','missing'),),
            (('Arsene','Arsene'),),
            (('Arsene',),),
            (('Arsene','Silky'),(None,)),
            (('Arsene','Silky'),(0,6)),
            (('Arsene','Silky'),(True,6)),
            (('Arsene','Silky'),(100,6)),
        ):
            with self.assertRaises(ValueError):
                e.match(*args)
        with self.assertRaises(ValueError):
            e.requirements('missing')
        with self.assertRaises(ValueError):
            e.plan('Arsene',{'Silky':1})
        with self.assertRaises(ValueError):
            e.plan('Arsene',{'missing':None})
        with self.assertRaises(ValueError):
            e.plan('Arsene',{},mode='unsupported')
        r=e.requirements('Lucifer');r['recipes'][0]['ingredients'].clear()
        self.assertEqual(len(e.requirements('Lucifer')['recipes'][0]['ingredients']),5)
        m=e.match(('Setanta','Principality'),(31,27))
        m['recipes'][0]['recipe']['ingredients'].clear()
        self.assertTrue(e.match(('Setanta','Principality'),(31,27))['recipes'][0]['recipe']['ingredients'])
        bad=deepcopy(self.snapshot)
        row=next(r for r in bad['rules']['strikers_recipes']['Lucifer'])
        row['ingredients'][0]['min_level']=1
        with self.assertRaises(ValueError):
            construct(bad)
        bad=deepcopy(self.snapshot)
        recipes=bad['rules']['strikers_recipes']['Lucifer']
        recipes.append(deepcopy(recipes[0]))
        with self.assertRaises(ValueError):
            construct(bad)

    def _reachable(self,target,owned,mode):
        # Independent cold fixed-point oracle. It uses no engine search or
        # price/heap state and treats only named source acquisition leaves.
        if target in owned:
            return True
        reached=set(owned)|({*self.acquisitions}-{target})
        while True:
            prev=len(reached)
            for result,rows in self.source_rows.items():
                if result in reached:
                    continue
                for recipe in rows:
                    if all(i['name'] in reached for i in recipe['ingredients']) and (
                            mode=='classic' or all(i['name'] in owned
                              or i['min_level']<self.engine.by_name[result]['level']
                              for i in recipe['ingredients'])):
                        reached.add(result);break
            if len(reached)==prev:
                return target in reached

    def _replay(self,plan,target,owned,mode):
        e=self.engine
        self.assertEqual((plan['target'],plan['mode'],plan['basis']),(target,mode,BASIS))
        ok=plan['status'] in {'found','already_owned'}
        self.assertEqual(ok,self._reachable(target,owned,mode))
        if not ok:
            self.assertEqual(plan['status'],'no_verified_route')
            self.assertIn(plan['reason'],('progression_restricted','source_limited'))
            expected='progression_restricted' if mode=='progression' and self._reachable(
                target,owned,'classic') else 'source_limited'
            self.assertEqual(plan['reason'],expected)
            self.assertEqual((plan['nodes'],plan['missing'],plan['root_id'],plan['operations']),([],[],None,0))
            return
        self.assertIsNone(plan['reason'])
        nodes={row['id']:row for row in plan['nodes']}
        self.assertEqual(list(nodes),list(range(1,len(nodes)+1)))
        self.assertEqual(plan['root_id'],len(nodes))
        self.assertEqual(nodes[plan['root_id']]['persona'],target)
        self.assertEqual(nodes[plan['root_id']]['required_level'],e.by_name[target]['level'])
        self.assertEqual(plan['operations'],sum(n['origin']=='fusion' for n in nodes.values()))
        self.assertEqual(plan['missing'],[n['id'] for n in nodes.values() if n['origin']=='acquire'])
        self.assertEqual(nodes[plan['root_id']]['origin'],'owned' if target in owned else 'fusion')
        self.assertEqual(plan['status'],'already_owned' if target in owned else 'found')
        used=Counter()
        for row in nodes.values():
            name=row['persona'];base=e.by_name[name]['level']
            self.assertEqual(row['base_level'],base)
            self.assertGreaterEqual(row['required_level'],base)
            self.assertEqual(row['training_from_base'],row['required_level']-base)
            if row['origin']=='owned':
                self.assertIn(name,owned)
                current=owned[name]
                self.assertEqual(row['current_level'],current)
                self.assertEqual(row['training_levels'],None if current is None else max(0,row['required_level']-current))
                self.assertIsNone(row['area'])
                self.assertEqual(row['ingredients'],[])
                self.assertIsNone(row['recipe'])
            elif row['origin']=='acquire':
                self.assertIn(name,self.acquisitions)
                self.assertNotIn(name,owned)
                self.assertEqual(row['area'],self.acquisitions[name]['area'])
                self.assertIsNone(row['current_level'])
                self.assertIsNone(row['training_levels'])
                self.assertIsNone(row['recipe'])
                self.assertEqual(row['ingredients'],[])
            else:
                self.assertEqual(row['origin'],'fusion')
                self.assertNotIn(name,owned)
                self.assertIsNone(row['current_level'])
                self.assertIsNone(row['training_levels'])
                self.assertIsNone(row['area'])
                recipe=row['recipe']
                self.assertEqual(recipe['result'],name)
                self.assertEqual(len(row['ingredients']),len(recipe['ingredients']))
                k=tuple(sorted((i['name'],i['min_level']) for i in recipe['ingredients']))
                self.assertIn(k,self.source_recipe_keys[name])
                for child_id,ing in zip(row['ingredients'],recipe['ingredients']):
                    self.assertLess(child_id,row['id'])
                    used[child_id]+=1
                    child=nodes[child_id]
                    self.assertEqual((child['persona'],child['required_level']),(ing['name'],ing['min_level']))
                    if mode=='progression' and child['origin']!='owned':
                        self.assertLess(child['required_level'],base)
                actual=e.match(tuple(i['name'] for i in recipe['ingredients']),
                               tuple(i['min_level'] for i in recipe['ingredients']),name)
                self.assertEqual(actual['recipes'][0]['recipe'],recipe)
                self.assertEqual(actual['recipes'][0]['level_status'],'met')
        self.assertEqual(used,Counter({id_:1 for id_ in nodes if id_!=plan['root_id']}))
        def walk(id_,lineage):
            n=nodes[id_]
            self.assertNotIn(n['persona'],lineage)
            for child in n['ingredients']:
                walk(child,lineage|{n['persona']})
        walk(plan['root_id'],set())

    def test_all_targets_classic_progression_and_ownership_replay(self):
        e=self.engine
        rng=random.Random(505)
        names=sorted(self.names)
        inventories=(
            {},
            {'High Pixie':None,"Jack-o'-Lantern":2,'Setanta':31,'Principality':27},
            {name:(e.by_name[name]['level'] if i%2 else None)
             for i,name in enumerate(rng.sample(names,15))},
            {name:99 for name in names},
        )
        for owned in inventories:
            for mode in ('classic','progression'):
                for target in names:
                    with self.subTest(target=target,mode=mode,owned=len(owned)):
                        plan=e.plan(target,owned,mode)
                        self._replay(plan,target,owned,mode)

    def test_explicit_training_gates_and_owned_higher_exception(self):
        e=self.engine
        # A low-level intended result can require much higher materials.
        # These are genuine classic recipes, not a bug or progression recipe.
        strict=e.plan('Arsene',{},'progression')
        self.assertEqual((strict['status'],strict['reason']),('no_verified_route','progression_restricted'))
        classic=e.plan('Arsene',{},'classic')
        self._replay(classic,'Arsene',{},'classic')
        owned={'High Pixie':None,"Jack-o'-Lantern":2}
        strict=e.plan('Arsene',owned,'progression')
        self._replay(strict,'Arsene',owned,'progression')
        self.assertEqual((strict['status'],strict['operations']),('found',1))
        self.assertTrue(all(n['origin']=='owned' for n in strict['nodes'][:-1]))
        self.assertTrue(next(n for n in strict['nodes'] if n['persona']=='High Pixie')['training_levels'] is None)
        owned={'Jack Frost':25,"Jack-o'-Lantern":2}
        king=e.plan('King Frost',owned,'progression')
        self._replay(king,'King Frost',owned,'progression')
        inputs={n['persona']:n for n in king['nodes'] if n['origin']=='owned'}
        self.assertEqual(inputs['Jack Frost']['required_level'],40)
        self.assertEqual(inputs['Jack Frost']['training_levels'],15)
        self.assertEqual(inputs["Jack-o'-Lantern"]['training_from_base'],38)
        self.assertEqual(inputs["Jack-o'-Lantern"]['training_levels'],38)
        already=e.plan('King Frost',{'King Frost':None},'progression')
        self._replay(already,'King Frost',{'King Frost':None},'progression')
        self.assertEqual(already['operations'],0)

    def _best_score(self,target,owned,mode):
        # Independent repeated linear relaxation over the published
        # hyperedges (no heap or engine planner reuse). Every fusion increases
        # at least operation cost; cycles cannot give a smaller additive score.
        if target in owned:
            return (0,0,0,0,0)
        e=self.engine
        prices={n:(0,0,0,0,0) for n in owned}
        for n in self.acquisitions:
            if n not in owned and n!=target:
                base=e.by_name[n]
                prices[n]=(1,0,base['level'],sum(base['stats']),0)
        for _ in range(len(self.names)+1):
            changed=False
            for result,rows in self.source_rows.items():
                for recipe in rows:
                    ing=recipe['ingredients']
                    if not all(i['name'] in prices for i in ing):
                        continue
                    if mode=='progression' and any(
                        i['name'] not in owned and i['min_level']>=e.by_name[result]['level'] for i in ing
                    ):
                        continue
                    train=sum(max(0,i['min_level']-(
                        owned[i['name']] if i['name'] in owned and owned[i['name']] is not None
                        else e.by_name[i['name']]['level']))for i in ing)
                    children=[prices[i['name']]for i in ing]
                    score=(sum(x[0]for x in children),sum(x[1]for x in children)+train,
                           sum(x[2]for x in children),sum(x[3]for x in children),
                           sum(x[4]for x in children)+1)
                    if result not in prices or score<prices[result]:
                        prices[result]=score;changed=True
            if not changed:
                return prices.get(target)
        self.fail('Independent finite relaxation did not settle')

    def test_plan_objective_matches_independent_linear_cost_oracle(self):
        e=self.engine
        for owned in ({},{'High Pixie':None,"Jack-o'-Lantern":2,'Setanta':31,'Principality':27}):
            for mode in ('classic','progression'):
                for target in sorted(self.names):
                    plan=e.plan(target,owned,mode)
                    expected=self._best_score(target,owned,mode)
                    if expected is None:
                        self.assertEqual(plan['status'],'no_verified_route')
                        continue
                    self.assertIn(plan['status'],('found','already_owned'))
                    nodes=plan['nodes'];missing=[n for n in nodes if n['origin']=='acquire']
                    score=(len(missing),
                           sum(n['training_levels'] if n['training_levels'] is not None
                               else n['training_from_base'] for n in nodes),
                           sum(n['base_level']for n in missing),
                           sum(sum(e.by_name[n['persona']]['stats'])for n in missing),
                           plan['operations'])
                    self.assertEqual(score,expected,(target,mode,owned))

    def test_synthetic_policy_control_uses_required_minimum_not_species_base(self):
        # Deliberately synthetic isolated test (NOT a gameplay claim). Real
        # source rows are unchanged. Raising only one required level to the
        # parent's base isolates the progression predicate, even though
        # both species have strictly lower base levels.
        mock=deepcopy(self.snapshot)
        rows=mock['rules']['strikers_recipes']['Bicorn']
        chosen=next(r for r in rows if {i['name'] for i in r['ingredients']}=={
            "Jack-o'-Lantern",'Pixie'})
        changed=deepcopy(chosen)
        next(i for i in changed['ingredients'] if i['name']=='Pixie')['min_level']=4
        mock['rules']['strikers_recipes']['Bicorn']=[changed]
        engine=construct(mock)
        strict=engine.plan('Bicorn',{},'progression')
        self.assertEqual((strict['status'],strict['reason']),('no_verified_route','progression_restricted'))
        self.assertEqual(engine.plan('Bicorn',{},'classic')['status'],'found')
        owned=engine.plan('Bicorn',{'Pixie':2},'progression')
        self.assertEqual(owned['status'],'found')
        pixie=next(n for n in owned['nodes'] if n['persona']=='Pixie')
        self.assertEqual((pixie['origin'],pixie['required_level'],pixie['training_levels']),
                         ('owned',4,2))

    def test_exact_independent_source_table_and_adjudicated_corrections(self):
        # The factual independently captured GameWith source is separate from
        # the generated snapshot. Apply only the separately sourced documented
        # adjudications (no inferred Arcana or synthetic down-fusions).
        ref=read('p5s_reference.json')
        adjudications=read('p5s_recipe_adjudications.json')
        normalize=lambda ingredients:tuple(sorted(tuple(i) for i in ingredients))
        expected={t:{normalize(recipe)for recipe in rows}
                  for t,rows in ref['gamewith_recipes'].items()}
        self.assertEqual(sum(map(len,expected.values())),342)
        for row in adjudications['rows']:
            target=row['result']
            self.assertTrue(row['sources'])
            if 'replaces' in row:
                expected[target].discard(normalize(row['replaces']))
            expected[target].add(normalize(row['ingredients']))
        self.assertEqual(sum(map(len,expected.values())),352)
        self.assertEqual(expected,self.source_recipe_keys)
        self.assertEqual(set(ref['roster']),self.names)
        for name,row in ref['roster'].items():
            actual=self.engine.by_name[name]
            self.assertEqual((actual['level'],actual['arcana']),(row['level'],row['arcana']))
        self.assertEqual(len(self.acquisitions),42)
        self.assertEqual(self.acquisitions['Arsene']['area'],'Initial Persona')
        self.assertNotIn('Archangel',self.acquisitions)
        # 11 exact fixed minima independent pinned raw and GameWith
        # references; additional independently documented routes stay allowed.
        specials=read('raw_p5s/special-recipes.json')
        self.assertEqual(len(specials),11)
        for target,ingredients in specials.items():
            parsed=normalize((s.rsplit(' ',1)[0],int(s.rsplit(' ',1)[1]))for s in ingredients)
            self.assertIn(parsed,expected[target])
