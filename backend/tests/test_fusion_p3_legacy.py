"""Independent FES Journey and Portable engine regressions.

Separate factual Japanese guide references, then an independent linear-rank
oracle over every pair, triple, and possible current-level leader. This is
source/arithmetic verification, not hardware validation or save simulation.
"""
from collections import Counter
from copy import deepcopy
from itertools import combinations, permutations
from pathlib import Path
from types import SimpleNamespace
import json
import unittest

from app.fusion_p3_legacy import Persona3FesFusion, Persona3PortableFusion, ARCANA_ORDER
from app.fusion_build import plan_build, _actual_recipe

DATA=Path(__file__).resolve().parents[1]/'data'
UNKNOWN='UNVERIFIED'
CHART='chart'
TOP='top'
DISPUTED={frozenset(x) for x in [('Emperor','Fool'),('Fool','Justice'),('Fool','Temperance')]}
TELOS_PARTS=('Thanatos','Chi You','Helel','Asura','Messiah','Metatron')
CASES=(
    ('p3-fes','p3_fes',Persona3FesFusion,169,255,1022,11585,664264,6748,5534,18135,17264,33150,675870,30374,1635),
    ('p3p','p3p',Persona3PortableFusion,173,251,1050,12122,710289,7278,5683,19242,17700,34654,722432,31567,1741),
)

def load(name):return json.loads((DATA/name).read_text(encoding='utf-8'))


class LinearReference:
    """Independent ordinary rank selection from *each* edition guide."""
    def __init__(self,slug):
        ref=load(slug+'_reference.json')
        self.roster=ref['roster']
        self.normal=ref['normal_chart']
        self.triangle=deepcopy(ref['triangle_chart'])
        # Separate original FES ATWiki and Portable Wazap controls resolve
        # these specific Daihouko transcription disagreements. First three
        # Fool-related pairs remain ambiguous in both directions.
        for a,b,v in (('Magician','Star','Empress'),('Empress','Judgement','Devil'),
                      ('Chariot','Hierophant','Sun')):
            self.triangle[a][b]=self.triangle[b][a]=v
        self.fixed={frozenset(x['ingredients']):name for name,x in ref['specials'].items()}
        self.level={n:r['level'] for n,r in self.roster.items()}
        self.arc={n:r['arcana'] for n,r in self.roster.items()}
        self.ranks={a:sorted((self.level[n],n) for n in self.roster
                    if self.arc[n]==a and n not in self.fixed.values())for a in ARCANA_ORDER}
        self.tranks={**self.ranks,'Fool':self.ranks['Fool']+[(90,'Orpheus Telos')]}
        self.priority={n:(self.level[n],-ARCANA_ORDER.index(self.arc[n]))for n in self.roster}

    def calc(self,parts,leader=None):
        key=frozenset(parts)
        if len(key)!=len(parts):return None
        if key in self.fixed:return self.fixed[key]
        if len(parts)==2:
            a,b=(self.arc[n]for n in parts)
            pool=self.ranks.get(self.normal[a].get(b),[])
            threshold=sum(self.level[n]for n in parts)//2+1
            if a==b:return next((n for lv,n in reversed(pool)if lv<=threshold and n not in key),None)
        elif len(parts)==3:
            lead=leader if leader is not None else max(parts,key=self.priority.__getitem__)
            x,y=(n for n in parts if n!=lead)
            intermediate=self.normal[self.arc[x]].get(self.arc[y])
            if intermediate is None:return None
            if frozenset((intermediate,self.arc[lead]))in DISPUTED:return CHART
            pool=self.tranks[self.triangle[intermediate][self.arc[lead]]]
            threshold=sum(self.level[n]for n in parts)//3+5
        else:return None
        found=next((n for lv,n in pool if lv>=threshold and n not in key),None)
        if found is not None:return found
        if not pool or (len(parts)==3 and len({self.arc[n]for n in parts})==1):return None
        return TOP if pool[-1][1]in key else pool[-1][1]


class JourneyPortableTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data={case[0]:load(case[0]+'.json')for case in CASES}
        cls.engines={case[0]:case[2](*(cls.data[case[0]][k]for k in ('entities','skills','specials','rules')))
                     for case in CASES}
        cls.references={case[0]:LinearReference(case[1])for case in CASES}

    def check(self,e,parts,expected,levels=None,kind='normal',all_orders=True):
        orders=permutations(range(len(parts)))if all_orders else [tuple(range(len(parts)))]
        for order in orders:
            p=tuple(parts[i]for i in order)
            lv=tuple(levels[i]for i in order)if levels is not None else None
            if expected==UNKNOWN:
                with self.assertRaisesRegex(ValueError,'^This fusion result is not yet verified\\.$'):
                    e.fuse(p,current_levels=lv)
            else:
                got=e.fuse(p,current_levels=lv)
                if expected is None:self.assertIsNone(got)
                else:
                    self.assertEqual((got.result,got.ingredients,got.kind),(expected,p,kind))
                    self.assertNotIn(got.result,p)

    def test_exact_independent_charts_rosters_and_all_fixed_sets(self):
        for slug,_,cls,roster,skills,links,*rest in CASES:
            with self.subTest(edition=slug):
                e=self.engines[slug]; ref=self.references[slug]; d=self.data[slug]
                self.assertEqual(e.rules['arcana'],ref.normal)
                for a,row in ref.triangle.items():
                    for b,v in row.items():
                        if frozenset((a,b))not in DISPUTED:self.assertEqual(e.rules['triangle'][a][b],v)
                self.assertEqual({frozenset(p)for p in e.rules['unverified_triangle']},DISPUTED)
                self.assertEqual(e.rules['ordinary_specials'],['Orpheus Telos'])
                self.assertEqual(e.rules['unverified_boundaries'],['mixed_triangle_top_operand'])
                self.assertEqual(e.specials,ref.fixed)
                self.assertEqual((len(e.by_name),len(d['skills']),sum(len(p['skills'])for p in e.by_name.values())),
                                 (roster,skills,links))
                self.assertEqual(Counter(map(len,ref.fixed)),{2:2,3:1,4:8,5:5,6:5})
                self.assertTrue(all((ref.level[n],ref.arc[n])==(row['level'],row['arcana'])
                                    for n,row in e.by_name.items()))
                for parts,result in ref.fixed.items():
                    ordered=tuple(sorted(parts))
                    self.check(e,ordered,result,kind='special',all_orders=len(parts)<=3)
                    if len(parts)>3:self.check(e,ordered[::-1],result,kind='special',all_orders=False)
                self.check(e,TELOS_PARTS,'Orpheus Telos',kind='special',all_orders=False)
                with self.assertRaisesRegex(ValueError,'ordinary three-Persona'):
                    e.fuse(('Clotho','Lachesis','Atropos'),current_levels=(99,99,99))
                self.assertIsNone(e.fuse(('Orpheus','Orpheus')))
                for other in ('p3.json','p3r.json','p3p.json' if slug=='p3-fes' else 'p3-fes.json'):
                    wrong=load(other)
                    with self.assertRaises(ValueError):cls(*(wrong[k]for k in ('entities','skills','specials','rules')))
                rules=deepcopy(d['rules']); rules['unverified_triangle']=[]
                with self.assertRaises(ValueError):cls(d['entities'],d['skills'],d['specials'],rules)

    def test_source_controls_and_current_level_boundaries(self):
        for slug,e in self.engines.items():
            with self.subTest(edition=slug):
                for parts,out in [
                    (('Black Frost','Narcissus'),'Ganga'),(('Slime','Legion'),'Orpheus'),
                    (('Abaddon','Raphael'),'Siegfried'),(('Orpheus Telos','Vishnu'),'Alilat'),
                    (('Angel','Pixie'),'Ara Mitama'),(('Orpheus','Unicorn'),'Archangel'),
                    (('Kohryu','Arahabaki','Siegfried'),'Odin'),
                    (('Surt','Skadi','Cybele'),'Orpheus Telos'),
                    (('Alilat','Melchizedek','Laksmi'),'Orpheus Telos'),
                    (('Trumpeter','Satan','Melchizedek'),'Orpheus Telos'),
                    (('Michael','Baal Zebul','Kartikeya'),'Orpheus Telos'),
                    (('Oumitsunu','Sati','Power'),'Quetzalcoatl'),
                    (('Flauros','Sati','Lamia'),'Quetzalcoatl'),
                    (('Decarabia','Loki','Orpheus Telos'),None),
                    (('Pixie','Apsaras','Nekomata'),'Jack Frost'),
                    (('Orpheus','Pixie','Apsaras'),'Unicorn'),
                    (('Oberon','Slime','Orpheus'),UNKNOWN),
                    (('Slime','Ara Mitama','Orpheus'),UNKNOWN),
                    (('Principality','Slime','Orpheus'),UNKNOWN),
                    (('Slime','Apsaras','Orpheus'),UNKNOWN),
                    (('Mithra','Slime','Orpheus'),UNKNOWN),
                    (('Slime','Forneus','Nekomata'),UNKNOWN),
                    (('Abaddon','Alice','Attis'),UNKNOWN),
                    (('Alilat','Abaddon','Ara Mitama'),'Thor'),
                ]:self.check(e,parts,out)
                self.check(e,('Pixie','Apsaras','Nekomata'),
                           'Narcissus' if slug=='p3-fes' else 'Tam Lin',(6,3,5))
                self.check(e,('Oberon','Slime','Orpheus'),
                           'Vetala' if slug=='p3-fes' else 'Mokoi',(15,16,1))
                self.check(e,('Abaddon','Alice','Attis'),'Kartikeya',(68,69,67))
                self.check(e,('Alilat','Abaddon','Ara Mitama'),UNKNOWN,(84,85,6))
                self.check(e,('Power','Lamia','Mithra'),'Ganga',(25,25,22))
                self.check(e,('Power','Lamia','Mithra'),'Orobas',(25,26,22))
                with self.assertRaisesRegex(ValueError,'lower than base'):
                    e.fuse(('Power','Lamia','Mithra'),current_levels=(24,25,22))
                with self.assertRaisesRegex(ValueError,'ordinary three-Persona'):
                    e.fuse(('Slime','Legion'),current_levels=(12,22))
                # Telos may be the output of ordinary triples, never dyads.
                self.assertTrue(any(r.kind=='normal' and len(r.ingredients)==3 for r in e.recipes['Orpheus Telos']))
                self.assertFalse(any(len(r.ingredients)==2 for r in e.recipes['Orpheus Telos']))

    def test_separate_japanese_guide_examples_and_explicit_deviations(self):
        expected={
            'p3-fes':(214,0,3,{'Pyro Jack','High Pixie','Yaksini'}),
            'p3p':(335,5,10,{'Pixie','Berith','Pyro Jack','Narcissus','High Pixie','Lamia',
                              'Rangda','Koumokuten','Yaksini'}),
        }
        for slug,refslug,*_ in CASES:
            e=self.engines[slug]; counts=Counter(); discrep=[]
            for row in load(refslug+'_reference_recipes.json')['recipes']:
                p=tuple(row['ingredients']); want=row['result']
                try:got=e.fuse(p)
                except ValueError:got=None
                if got and got.result==want:counts['base']+=1;continue
                found=False
                if len(p)==3 and frozenset(p)not in e.specials:
                    for i in range(3):
                        levels=[e.by_name[n]['level']for n in p];levels[i]=99
                        try:got=e.fuse(p,current_levels=tuple(levels))
                        except ValueError:continue
                        if got and got.result==want:found=True;break
                if found:counts['raised']+=1
                else:counts['mismatch']+=1;discrep.append((want,p))
            base,raised,mismatches,names=expected[slug]
            with self.subTest(edition=slug):
                self.assertEqual((counts['base'],counts['raised'],counts['mismatch']),(base,raised,mismatches))
                self.assertEqual({name for name,_ in discrep},names)

    def test_exhaustive_base_and_raised_policy(self):
        for slug,_,_,_,_,_,pair_count,triple_count,chart_base,top_base,chart_lead,top_lead,unknown_sets,total,*_ in CASES:
            e=self.engines[slug]; ref=self.references[slug]
            counts=Counter(); leads=Counter(); unknown=0; expected=Counter()
            def result_name(result):
                return UNKNOWN if result==-2 else e._names[result] if result>=0 else None
            for n in (2,3):
                for parts in combinations(e._names,n):
                    if frozenset(parts)in e.specials:continue
                    ids=tuple(e._ids[x]for x in parts)
                    want=ref.calc(parts)
                    got=result_name(e._pair(*ids)if n==2 else e._triple(*ids))
                    normalized=UNKNOWN if want in (CHART,TOP)else want
                    self.assertEqual(got,normalized)
                    key=want if want in (CHART,TOP,None)else 'good'
                    counts[n,key]+=1
                    if key=='good':expected[want]+=1
                    if n==3:
                        has_unknown=False
                        for i,lead in enumerate(parts):
                            want=ref.calc(parts,lead)
                            got=result_name(e._triple(*ids,lead=ids[i]))
                            normalized=UNKNOWN if want in (CHART,TOP)else want
                            self.assertEqual(got,normalized)
                            if want in (CHART,TOP):leads[want]+=1;has_unknown=True
                        unknown+=has_unknown
            self.assertEqual((counts[2,'good'],counts[3,'good'],counts[3,CHART],counts[3,TOP]),
                             (pair_count,triple_count,chart_base,top_base))
            self.assertEqual((leads[CHART],leads[TOP],unknown),(chart_lead,top_lead,unknown_sets))
            for name in e.specials.values():expected[name]+=1
            self.assertEqual(sum(expected.values()),total)
            for name,sequence in e.recipes.items():
                self.assertEqual(len(sequence),expected[name])
                codes=e._reverse[e._ids[name]]
                self.assertEqual(len(codes),len(set(codes)))
                if sequence:
                    for recipe in (sequence[0],sequence[-1]):
                        self.assertEqual(e.fuse(recipe.ingredients),recipe)

    def test_global_preferred_paging_and_stock_replay(self):
        for case in CASES:
            slug=case[0]; count,expected_eligible=case[-2:]; e=self.engines[slug]; target='Mot'
            first,total=e.recipe_page(target,0,100);last,total2=e.recipe_page(target,count-1,200)
            self.assertEqual((total,total2),(count,count));self.assertEqual(len(first),100)
            self.assertEqual(len(last),1);self.assertEqual(last[0].ingredients,('Chi You','Messiah','Orpheus Telos'))
            self.assertNotIn(last[0],first)
            owned=set(last[0].ingredients)
            best,eligible=e.preferred_recipe(target,owned,(target,),mode='progression')
            missing=lambda r:[n for n in r.ingredients if n not in owned]
            rows=[r for r in e.recipes[target]if all(e.by_name[n]['level']<e.by_name[target]['level']for n in missing(r))]
            key=lambda r:(max((e.by_name[n]['level']for n in missing(r)),default=0),
                          sum(e.by_name[n]['level']for n in missing(r)),
                          sum(sum(e.by_name[n]['stats'])for n in missing(r)),len(missing(r)))
            self.assertEqual(eligible,len(rows));self.assertEqual(eligible,expected_eligible)
            self.assertEqual(best,min(rows,key=key));self.assertEqual(best,last[0])
            p=e.optimize(target,owned,mode='progression')
            self.assertEqual((p.missing,p.operations),([],1));self.assertEqual(set(p.steps[0].ingredients),owned)
            for target in ('Orpheus Telos','Alice','Norn','Mot','Jack Frost'):
                for mode in ('classic','progression'):
                    p=e.optimize(target,set(),mode=mode);stock=Counter(p.missing)
                    for recipe in p.steps:
                        self.assertEqual(e.fuse(recipe.ingredients),recipe)
                        for name in recipe.ingredients:
                            self.assertGreater(stock[name],0);stock[name]-=1
                            if mode=='progression':self.assertLess(e.by_name[name]['level'],e.by_name[recipe.result]['level'])
                        stock[recipe.result]+=1
                    self.assertEqual(+stock,{target:1});self.assertEqual(p.operations,len(p.steps))

    def test_skill_route_randomized_actual_donor_capacity_and_training(self):
        for slug,e in self.engines.items():
            with self.subTest(edition=slug):
                data=self.data[slug]; skilldb={s['name']:s for s in data['skills']}
                self.assertEqual(sum(s['transferable']for s in data['skills']),251 if slug=='p3-fes'else 243)
                self.assertFalse(skilldb['Trafuri']['transferable'])
                self.assertNotIn('Trafuri',e.allowed['Orpheus'])
                self.assertNotIn('Mudo',e.allowed['Pixie'])
                self.assertFalse(any('Cadenza'in v for v in e.allowed.values()))
                self.assertEqual('Black Viper'in e.allowed['Orpheus'],slug=='p3-fes')
                self.assertEqual('Vorpal Blade'in e.allowed['Orpheus'],slug=='p3p')
                for target,wanted,owned,mode in [
                    ('Lilim',['Agi','Bufu','Garu','Zio'],{'Pixie','Nekomata','Angel'},'classic'),
                    ('Valkyrie',['Tarukaja'],{'Forneus','Yomotsu Shikome'},'progression'),
                    ('Jack Frost',['Dia'],{'Pixie','Unicorn'},'classic'),
                    ('Orpheus Telos',['Victory Cry'],{'Surt','Skadi','Cybele'},'progression'),
                ]:
                    p=plan_build(e,slug,target,wanted,owned,mode=mode)
                    self.assertEqual((p.status,p.operations,p.randomized),('found',1,True))
                    self.assertTrue(set(wanted)<=set(p.nodes[-1].skills));stock={}
                    for n in p.nodes:
                        self.assertLessEqual(len(n.skills),8)
                        if n.recipe:
                            parents=[stock.pop(i)for i in n.ingredients]
                            self.assertEqual(_actual_recipe(e,slug,n.recipe,parents),n.recipe)
                            self.assertEqual(n.capacity_evidence.basis,'distinct_eligible_known')
                            self.assertTrue(n.capacity_evidence.conservative)
                            for t in n.transfers:
                                self.assertIn(t.from_id,n.ingredients)
                                self.assertIn(t.skill,next(q.skills for q in parents if q.id==t.from_id))
                                self.assertTrue(skilldb[t.skill]['transferable'])
                        stock[n.id]=n
                    self.assertEqual(set(stock),{p.final_id})
                    if target=='Lilim':self.assertGreaterEqual(p.nodes[-1].capacity,2)
                    if target=='Orpheus Telos':self.assertEqual(p.nodes[-1].level,97)
                p=plan_build(e,slug,'Sati',['Trafuri'],{'Sati'},mode='progression')
                self.assertEqual((p.status,p.operations,p.nodes[-1].level),('found',0,31))
                p=plan_build(e,slug,'Orpheus',['Trafuri'],{'Orpheus'},mode='classic')
                self.assertEqual(p.status,'unsupported')
                parts=('Orpheus','Pixie','Apsaras');recipe=e.fuse(parts)
                self.assertEqual(recipe.result,'Unicorn')
                self.assertEqual(e.by_name['Pixie']['skills']['Pulinpa'],4)
                children=tuple(SimpleNamespace(persona=n,level=lv)for n,lv in zip(parts,(1,4,3)))
                self.assertIsNone(_actual_recipe(e,slug,recipe,children))
                children=tuple(SimpleNamespace(persona=n,level=lv)for n,lv in zip(parts,(1,2,3)))
                self.assertEqual(_actual_recipe(e,slug,recipe,children),recipe)

