"""Original P3 PS2 source and exhaustive compact engine regressions.

Source facts from original 2006-08 guides are separate from mathematical
reference enumeration. No FES/Portable/Reload, live game, DB, or network.
"""
from collections import Counter, defaultdict
from itertools import combinations, permutations
from pathlib import Path
from copy import deepcopy
from types import SimpleNamespace
import json
import unittest

from app.fusion_p3 import Persona3Fusion, P3_ARCANA_ORDER
from app.fusion_build import plan_build, _actual_recipe

DATA=Path(__file__).resolve().parents[1]/'data'
UNVERIFIED='UNVERIFIED'

def load(name):return json.loads((DATA/name).read_text(encoding='utf-8'))


class OriginalReference:
    """Independent linear rank selection, not the adapter's bisect tables."""
    def __init__(self):
        data=load('p3_reference.json'); self.roster=data['roster']; self.normal=data['normal_chart']; self.triangle=deepcopy(data['triangle_chart'])
        # Original ATWiki 2006 chart supports Moon, not Daihouko's asymmetric reverse cell.
        self.triangle['Sun']['Tower']='Moon'
        self.fixed={frozenset(r['ingredients']):name for name,r in data['specials'].items()}
        self.level={n:r['level'] for n,r in self.roster.items()}; self.arc={n:r['arcana'] for n,r in self.roster.items()}
        self.ranks={a:sorted((self.level[n],n) for n in self.roster if self.arc[n]==a and n not in self.fixed.values())
                    for a in P3_ARCANA_ORDER}
        self.priority={n:(self.level[n],-P3_ARCANA_ORDER.index(self.arc[n]))for n in self.roster}

    def calc(self,parts,leader=None):
        key=frozenset(parts)
        if len(parts)!=len(key):return None
        if key in self.fixed:return self.fixed[key]
        if len(parts)==2:
            a,b=(self.arc[n]for n in parts); pool=self.ranks.get(self.normal[a].get(b),[])
            threshold=sum(self.level[n]for n in parts)//2+1
            if a==b:return next((n for lv,n in reversed(pool)if lv<=threshold and n not in key),None)
            found=next((n for lv,n in pool if lv>=threshold and n not in key),None)
            if found is not None:return found
            if not pool:return None
            return UNVERIFIED if pool[-1][1]in key else pool[-1][1]
        if len(parts)!=3:return None
        lead=leader if leader is not None else max(parts,key=self.priority.__getitem__)
        x,y=(n for n in parts if n!=lead); intermediate=self.normal[self.arc[x]].get(self.arc[y])
        if intermediate is None:return None
        pool=self.ranks[self.triangle[intermediate][self.arc[lead]]]
        threshold=sum(self.level[n] for n in parts)//3+5
        found=next((n for lv,n in pool if lv>=threshold and n not in key),None)
        if found is not None:return found
        if len({self.arc[n]for n in parts})==1:return None
        return UNVERIFIED if pool[-1][1]in key else pool[-1][1]


class Persona3FusionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=load('p3.json'); cls.engine=Persona3Fusion(*(cls.data[k]for k in ('entities','skills','specials','rules')))
        cls.reference=OriginalReference()

    def check(self,parts,expected,levels=None,kind='normal',all_orders=True):
        orders=permutations(range(len(parts)))if all_orders else [tuple(range(len(parts)))]
        for order in orders:
            p=tuple(parts[i]for i in order); lv=tuple(levels[i]for i in order)if levels is not None else None
            if expected==UNVERIFIED:
                with self.assertRaisesRegex(ValueError,'^This fusion result is not yet verified\\.$'):
                    self.engine.fuse(p,current_levels=lv)
            else:
                got=self.engine.fuse(p,current_levels=lv)
                if expected is None:self.assertIsNone(got)
                else:
                    self.assertEqual((got.result,got.ingredients,got.kind),(expected,p,kind))
                    self.assertNotIn(got.result,p)

    def test_exact_source_rules_and_all_fixed_sets(self):
        e=self.engine; ref=self.reference
        self.assertEqual(e.rules['arcana'],ref.normal); self.assertEqual(e.rules['triangle'],ref.triangle)
        self.assertEqual(e.rules['unverified_boundaries'],['mixed_triangle_top_operand'])
        self.assertEqual(e.specials,ref.fixed)
        self.assertEqual((len(e.by_name),len(self.data['skills']),sum(len(p['skills'])for p in e.by_name.values())),(145,247,867))
        self.assertEqual(Counter(map(len,ref.fixed)),{2:2,3:1,4:8,5:4,6:3})
        self.assertTrue(all((ref.level[n],ref.arc[n])==(row['level'],row['arcana'])for n,row in e.by_name.items()))
        for parts,result in ref.fixed.items():
            ordered=tuple(sorted(parts)); self.check(ordered,result,kind='special',all_orders=len(parts)<=3)
            if len(parts)>3:self.check(ordered[::-1],result,kind='special',all_orders=False)
        self.check(('Lilim','Vetala','Incubus','Succubus','Lilith','Abaddon'),'Beelzebub',kind='special',all_orders=False)
        self.check(('Orpheus','Thanatos'),'Messiah',kind='special')
        self.check(('Rangda','Barong'),'Shiva',kind='special')
        self.check(('Clotho','Lachesis','Atropos'),'Norn',kind='special')
        with self.assertRaisesRegex(ValueError,'ordinary three-Persona'):
            e.fuse(('Clotho','Lachesis','Atropos'),current_levels=(33,45,54))
        self.assertIsNone(e.fuse(('Orpheus','Orpheus')))
        self.assertIsNone(e.fuse(('Orpheus','Orpheus Telos')))
        for wrong in ('p3r.json','p4.json'):
            d=load(wrong)
            with self.assertRaises(ValueError):Persona3Fusion(*(d[k]for k in ('entities','skills','specials','rules')))

    def test_contemporaneous_exact_original_boundaries(self):
        self.check(('Orpheus','Orobas'),'Flauros')
        self.check(('Power','Lamia','Mithra'),'Parvati',(25,25,22))
        self.check(('Power','Lamia','Mithra'),'Rangda',(25,26,22))
        self.check(('Yatagarasu','Jatayu'),'Quetzalcoatl')
        for a,b,out in [('Orpheus','Decarabia','Ose'),('Legion','Decarabia','Ose'),('Legion','Ose','Orpheus'),
                        ('Ose','Black Frost','Legion'),('Orpheus','Legion',None),
                        ('Chernobog','Nebiros','Surt'),('Atropos','Mother Harlot','Siegfried'),
                        ('Laksmi','Lucifer','Byakko'),('Girimehkala','Vishnu','Byakko')]:
            self.check((a,b),out)
        for parts,out in [(('Orpheus','Legion','Ose'),'Decarabia'),(('Orpheus','Legion','Black Frost'),'Ose'),
                          (('Orpheus','Legion','Decarabia'),'Loki'),(('Decarabia','Loki','Susano-o'),None),
                          (('Narasimha','Atropos','Barong'),'Siegfried'),(('Incubus','Yamatano-Orochi','Sati'),'Eligor'),
                          (('Beelzebub','Ananta','Vishnu'),'Seth')]:self.check(parts,out)
        self.check(('Abaddon','Alice','Attis'),UNVERIFIED)
        self.check(('Abaddon','Alice','Attis'),'Saturnus',(70,71,58))
        self.check(('Abaddon','Alilat','Ara Mitama'),'Thor')
        self.check(('Abaddon','Alilat','Ara Mitama'),UNVERIFIED,(85,84,6))
        with self.assertRaisesRegex(ValueError,'lower than base'):
            self.engine.fuse(('Power','Lamia','Mithra'),current_levels=(24,25,22))

    def test_200_separate_japanese_guide_examples(self):
        e=self.engine; rows=load('p3_reference_recipes.json')['recipes']; counts=Counter(); discrep=[]
        for row in rows:
            p=tuple(row['ingredients']); expected=row['result']
            try:got=e.fuse(p)
            except ValueError:got=None
            if got and got.result==expected:counts['base']+=1;continue
            found=False
            if len(p)==3 and frozenset(p) not in e.specials:
                for i in range(3):
                    levels=[e.by_name[n]['level']for n in p];levels[i]=99
                    try:got=e.fuse(p,current_levels=tuple(levels))
                    except ValueError:continue
                    if got and got.result==expected:found=True;break
            if found:counts['raised']+=1
            else:counts['mismatch']+=1;discrep.append((expected,p))
        self.assertEqual(counts,{'base':195,'raised':3,'mismatch':2})
        self.assertEqual(set(discrep),{('Seiryuu',('Naga Raja','King Frost')),
                                      ('Seiten Taisei',('Garuda','Seth','Horus'))})

    def test_exhaustive_base_and_raised_policy(self):
        e=self.engine; ref=self.reference; expected=Counter(); unverified_leads=0; unverified_sets=0
        for parts in combinations(e._names,2):
            if frozenset(parts) in e.specials:continue
            ids=tuple(e._ids[n]for n in parts); result=e._pair(*ids); expected_name=ref.calc(parts)
            actual=UNVERIFIED if result==-2 else e._names[result] if result>=0 else None
            self.assertEqual(actual,expected_name)
            if actual is not None and actual!=UNVERIFIED:expected[actual]+=1
        pairs=sum(expected.values()); self.assertEqual(pairs,8522)
        base_unknown=0; triple_good=0
        for parts in combinations(e._names,3):
            if frozenset(parts) in e.specials:continue
            ids=tuple(e._ids[n]for n in parts); result=e._triple(*ids); expected_name=ref.calc(parts)
            actual=UNVERIFIED if result==-2 else e._names[result] if result>=0 else None
            self.assertEqual(actual,expected_name)
            if actual==UNVERIFIED:base_unknown+=1
            elif actual is not None:expected[actual]+=1;triple_good+=1
            lead_unknown=False
            for i,lead in enumerate(parts):
                result=e._triple(*ids,lead=ids[i]); want=ref.calc(parts,lead)
                actual=UNVERIFIED if result==-2 else e._names[result] if result>=0 else None
                self.assertEqual(actual,want)
                if want==UNVERIFIED:
                    lead_unknown=True;unverified_leads+=1
                    levels=[e.by_name[n]['level']for n in parts];levels[i]=99
                    with self.assertRaisesRegex(ValueError,'^This fusion result is not yet verified\\.$'):
                        e.fuse(parts,current_levels=tuple(levels))
            unverified_sets+=lead_unknown
        self.assertEqual((triple_good,base_unknown,unverified_leads,unverified_sets),(424267,5138,14946,13792))
        for name in e.specials.values():expected[name]+=1
        self.assertEqual(sum(expected.values()),432807)
        for name,sequence in e.recipes.items():
            self.assertEqual(len(sequence),expected[name]); codes=e._reverse[e._ids[name]]
            self.assertEqual(len(codes),len(set(codes)))
            if sequence:
                for recipe in (sequence[0],sequence[-1]):
                    self.assertEqual(e.fuse(recipe.ingredients),recipe)
        self.assertEqual(sum(len(s)for s in e.recipes.values()),432807)

    def test_complete_paging_and_global_preferred(self):
        e=self.engine; name='Mot'; count=len(e.recipes[name]); self.assertEqual(count,19390)
        a,total=e.recipe_page(name,0,100); b,total2=e.recipe_page(name,count-1,200)
        self.assertEqual((total,total2),(count,count));self.assertEqual(len(a),100);self.assertEqual(len(b),1)
        self.assertEqual(b[0],e.recipes[name][-1]);self.assertNotIn(b[0],a)
        owned=set(b[0].ingredients); preferred,eligible=e.preferred_recipe(name,owned,(name,),mode='progression')
        missing=lambda r:[n for n in r.ingredients if n not in owned]
        rows=[r for r in e.recipes[name]if all(e.by_name[n]['level']<e.by_name[name]['level']for n in missing(r))]
        key=lambda r:(max((e.by_name[n]['level'] for n in missing(r)),default=0),sum(e.by_name[n]['level']for n in missing(r)),
                      sum(sum(e.by_name[n]['stats'])for n in missing(r)),len(missing(r)))
        self.assertEqual(eligible,len(rows));self.assertEqual(preferred,min(rows,key=key));self.assertEqual(preferred,b[0])
        p=e.optimize(name,owned,mode='progression');self.assertEqual((p.missing,p.operations),([],1))
        self.assertEqual(set(p.steps[0].ingredients),owned)

    def test_inheritance_scope_and_skill_route_profile(self):
        e=self.engine; skilldb={s['name']:s for s in self.data['skills']}
        self.assertFalse(skilldb['Trafuri']['transferable']); self.assertEqual(sum(s['transferable']for s in skilldb.values()),246)
        self.assertEqual(e.rules['inheritance']['recovery'].count('dark'),0)
        self.assertEqual(sum('Trafuri'in p['skills']for p in e.by_name.values()),4)
        self.assertFalse(any('Cadenza'in v for v in e.allowed.values()))
        self.assertNotIn('Trafuri',e.allowed['Orpheus']); self.assertIn('Trafuri',e.allowed['Sati'])
        self.assertNotIn('Mudo',e.allowed['Pixie'])  # disputed recovery-dark excluded
        self.assertNotIn('Agi',e.allowed['Jack Frost'])
        # Independent actual 2007 basic fusion and known native donor chain.
        p=plan_build(e,'p3','Lilim',['Agi','Bufu'],{'Pixie','Nekomata','Angel'},mode='classic')
        self.assertEqual(p.status,'found'); self.assertTrue(p.randomized)
        self.assertTrue({'Agi','Bufu'}<=set(p.nodes[-1].skills))
        self.assertLessEqual(len(p.nodes),128)
        stock={}
        for n in p.nodes:
            self.assertLessEqual(len(n.skills),8)
            if n.recipe:
                parents=[stock.pop(i)for i in n.ingredients]
                self.assertEqual(_actual_recipe(e,'p3',n.recipe,parents),n.recipe)
                self.assertEqual(n.capacity_evidence.basis,'distinct_eligible_known')
                for t in n.transfers:
                    self.assertIn(t.from_id,n.ingredients);self.assertIn(t.skill,next(q.skills for q in parents if q.id==t.from_id))
                    self.assertTrue(skilldb[t.skill]['transferable'])
            stock[n.id]=n
        self.assertEqual(set(stock),{p.final_id})
        # Original published Megido inheritance request: Decarabia44 naturally
        # has Megido; the intermediate Nata Taishi37 actually holds it before
        # the fixed Alice fusion. Owned marks never magically gain skills.
        owned={'Lilim','Pixie','Nata Taishi','Narcissus','Decarabia','Principality'}
        p=plan_build(e,'p3','Alice',['Megido'],owned,mode='progression')
        self.assertEqual((p.status,p.operations,p.randomized),('found',2,True))
        root=p.nodes[-1]; self.assertEqual(root.recipe.kind,'special')
        carrier=p.nodes[next(t.from_id for t in root.transfers if t.skill=='Megido')-1]
        self.assertEqual((carrier.persona,carrier.origin),('Nata Taishi','fusion'))
        self.assertIn('Megido',carrier.skills)
        origin=p.nodes[next(t.from_id for t in carrier.transfers if t.skill=='Megido')-1]
        self.assertEqual((origin.persona,origin.level),('Decarabia',44))
        # Actual source controls for training and two-source inheritance.
        p=plan_build(e,'p3','Orthrus',['Dodge Slash'],{'Titan','Ose'},mode='classic')
        self.assertEqual((p.status,p.operations),('found',1))
        donor=p.nodes[next(t.from_id for t in p.nodes[-1].transfers if t.skill=='Dodge Slash')-1]
        self.assertIn(donor.persona,{'Titan','Ose'}); self.assertEqual(donor.level,24)
        p=plan_build(e,'p3','Valkyrie',['Tarukaja'],{'Forneus','Yomotsu Shikome'},mode='progression')
        self.assertEqual((p.status,p.operations),('found',1)); self.assertIn('Tarukaja',p.nodes[-1].skills)
        p=plan_build(e,'p3','Lilim',['Agi','Bufu','Garu','Zio'],{'Pixie','Nekomata','Angel'},mode='classic')
        self.assertEqual((p.status,p.operations),('found',1)); self.assertGreaterEqual(p.nodes[-1].capacity,2)
        self.assertTrue({'Agi','Bufu','Garu','Zio'}<=set(p.nodes[-1].skills))
        p=plan_build(e,'p3','Sati',['Trafuri'],{'Sati'},mode='progression')
        self.assertEqual((p.status,p.operations,p.nodes[-1].level),('found',0,25))
        p=plan_build(e,'p3','Orpheus',['Trafuri'],{'Orpheus'},mode='classic')
        self.assertEqual(p.status,'unsupported')

    def test_p3_trained_donor_changes_actual_triple_outcome(self):
        e=self.engine; parts=('Orpheus','Pixie','Apsaras'); recipe=e.fuse(parts)
        self.assertEqual(recipe.result,'Unicorn')
        self.assertEqual(e.by_name['Pixie']['skills']['Pulinpa'],4)
        self.assertIn('Pulinpa',e.allowed['Unicorn'])
        self.assertEqual(e.fuse(parts,current_levels=(1,4,3)).result,'Inugami')
        children=tuple(SimpleNamespace(persona=n,level=lv)for n,lv in zip(parts,(1,4,3)))
        self.assertIsNone(_actual_recipe(e,'p3',recipe,children))
        children=tuple(SimpleNamespace(persona=n,level=lv)for n,lv in zip(parts,(1,2,3)))
        self.assertEqual(_actual_recipe(e,'p3',recipe,children),recipe)
