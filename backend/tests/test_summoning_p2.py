"""Persona 2 independent acquisition controls, not fusion simulator tests.

Actual title snapshots, original/PSP source examples and exhaustive card
arithmetic across all method rows. No live save, database, network or game.
"""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import json
import unittest

from app.summoning_p2 import InnocentSinSummoning, EternalPunishmentSummoning

DATA=Path(__file__).resolve().parents[1]/'data'
CASES=(
    ('p2-is','raw_p2_is',InnocentSinSummoning,152),
    ('p2-ep','raw_p2_ep',EternalPunishmentSummoning,163),
)
NULL_FIELDS=('arcana','required_tarot','direct_tarot_used','free_tarot_used',
             'missing_tarot','material_required','material_present')


def load(name):
    return json.loads((DATA/name).read_text(encoding='utf-8'))


class Persona2SummoningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data={edition:load(edition+'.json')for edition,*_ in CASES}
        cls.adapters={edition:factory(*(cls.data[edition][k]for k in ('entities','skills','specials','rules')))
                      for edition,_,factory,_ in CASES}

    def tarot(self,adapter,target):
        return next(m for m in adapter.requirements(target)['methods']if m['kind']=='tarot')

    def test_title_bound_adapter_no_fake_fusion_methods(self):
        for edition,raw,factory,count in CASES:
            a=self.adapters[edition];data=self.data[edition]
            with self.subTest(edition=edition):
                self.assertEqual(len(a.by_name),count)
                self.assertEqual(set(a.by_name),set(data['rules']['summoning']))
                self.assertEqual(data['specials'],[])
                self.assertEqual(data['rules']['metadata']['max_ingredients'],0)
                self.assertEqual(data['rules']['metadata']['learned_skill_basis'],'rank')
                for attr in ('fuse','recipes','optimize','preferred_recipe','allowed'):
                    self.assertFalse(hasattr(a,attr))
                other='p2-ep' if edition=='p2-is'else 'p2-is'
                wrong=self.data[other]
                with self.assertRaises(ValueError):
                    factory(*(wrong[k]for k in ('entities','skills','specials','rules')))
                wrong=load('p3r.json')
                with self.assertRaises(ValueError):
                    factory(*(wrong[k]for k in ('entities','skills','specials','rules')))
                with self.assertRaisesRegex(ValueError,'Unknown Persona'):
                    a.requirements('Arsene')

    def test_source_controls_title_specific_tarot_counts_and_materials(self):
        i=self.adapters['p2-is']; e=self.adapters['p2-ep']
        # Original GameCoder PS1 and contemporaneous PSP guides report
        # exact Pixie x8. The contrary 6-card MtWildwood report is kept in
        # snapshot provenance, not extrapolated to all combinations.
        for a in (i,e):
            self.assertEqual(a.by_name['Pixie']['level'],2)
            m=self.tarot(a,'Pixie')
            self.assertEqual((m['arcana'],m['count'],m['material_card']),('Lovers',8,None))
        # Japanese original level-order table + original title-specific
        # guides; do not generate costs by the Persona's level.
        self.assertEqual(i.by_name['Airgetlam']['level'],9)
        self.assertEqual((self.tarot(i,'Airgetlam')['arcana'],self.tarot(i,'Airgetlam')['count']),('Emperor',27))
        for a,lv,count in ((i,39,117),(e,33,99)):
            self.assertEqual(a.by_name['Heimdall']['level'],lv)
            self.assertEqual((self.tarot(a,'Heimdall')['arcana'],self.tarot(a,'Heimdall')['count']),('Sun',count))
        # IS Rainbow Light (Aoba Park), EP Rainbow Gleam (GOLD).
        for a,material in ((i,'Rainbow Light'),(e,'Rainbow Gleam')):
            m=self.tarot(a,'Iris')
            self.assertEqual((m['arcana'],m['count'],m['material_card']),('Star',72,material))
            p=a.plan('Iris',32,20,set())
            self.assertEqual((p['direct_tarot_used'],p['free_tarot_used'],p['missing_tarot'],
                              p['material_required'],p['material_present'],p['status']),
                             (32,20,20,material,False,'missing_cards'))
            p=a.plan('Iris',72,999,set())
            self.assertEqual((p['missing_tarot'],p['free_tarot_used'],p['material_present'],p['status']),
                             (0,0,False,'missing_cards'))
            p=a.plan('Iris',32,999,{material})
            self.assertEqual((p['missing_tarot'],p['free_tarot_used'],p['material_present'],p['status']),
                             (0,40,True,'card_requirements_met'))
            self.assertEqual(p['basis'],'card_requirements_only')
            self.assertFalse({'eligible','can_summon','level_met','ready'}&p.keys())

    def test_fool_cannot_use_free_tarot(self):
        for edition,count,material in (('p2-is',4,"Fuuma's Grimoire"),('p2-ep',5,'Book of the Fuuma')):
            a=self.adapters[edition]
            m=self.tarot(a,'Fuuma Kotarou')
            self.assertEqual((m['arcana'],m['count'],m['material_card']),('Fool',count,material))
            p=a.plan('Fuuma Kotarou',1,999,{material})
            self.assertEqual((p['direct_tarot_used'],p['free_tarot_used'],p['missing_tarot'],
                              p['material_present'],p['status']),(1,0,count-1,True,'missing_cards'))
            p=a.plan('Fuuma Kotarou',999,999,{material})
            self.assertEqual((p['direct_tarot_used'],p['free_tarot_used'],p['missing_tarot'],p['status']),
                             (count,0,0,'card_requirements_met'))
            self.assertEqual(self.tarot(a,'Sarutobi Sasuke')['count'],1)
            self.assertEqual(a.plan('Sarutobi Sasuke',0,999,set())['missing_tarot'],1)
        self.assertEqual(self.tarot(self.adapters['p2-ep'],'Junnosuke Kuroda')['count'],4)

    def test_story_mutation_and_unknown_never_fake_zero_tarot(self):
        i=self.adapters['p2-is']; e=self.adapters['p2-ep']
        def no_math(a,target,expected_kind):
            p=a.plan(target,999,999,set())
            self.assertEqual(p['status'],'not_applicable')
            self.assertTrue(all(p[k]is None for k in NULL_FIELDS))
            self.assertIn(expected_kind,{m['kind']for m in p['methods']})
            self.assertFalse(any(m['kind']=='tarot'for m in p['methods']))
        # Story gifts (Mt. Iwato mask then Caracol) and enhanced forms
        # are not a free Tarot summon or separate recipe.
        for n in ('Vulcanus','Apollo','Apollo Prime','Hades','Venus','Artemis'):
            no_math(i,n,'story')
        no_math(e,'Maia','story')
        no_math(i,'Budai','mutation')
        no_math(e,'Matsuo-sama','mutation')
        self.assertIn('Pixie',{m['from']for m in i.requirements('Budai')['methods']if m['kind']=='mutation'})
        self.assertIn('Pixie',{m['from']for m in e.requirements('Matsuo-sama')['methods']if m['kind']=='mutation'})
        # EP five rare major transformations are not directly summonable
        # until the documented initial transform (some NG+ gated).
        for name,cost,donor in [
                ('Pallas Athena',222,'Scathach'),('Mot',296,'Seth'),('Lugh',216,'Il-Dana'),
                ('Michael',332,'Ameretat'),('Shokuin',352,'Wong Long')]:
            m=self.tarot(e,name)
            self.assertEqual(m['count'],cost)
            self.assertTrue(m['condition'])
            p=e.plan(name,cost,0,set())
            self.assertEqual(p['status'],'card_requirements_met')
            self.assertTrue(any(x['kind']=='mutation'and x['from']==donor for x in p['methods']))
        # Explicit unverified methods stay null even if the user enters
        # plenty of cards. This negative-control fixture intentionally
        # replaces one test-only source method; actual snapshot unchanged.
        d=deepcopy(self.data['p2-is'])
        d['rules']['summoning']['Pixie']=[{'kind':'unknown','condition':'Test: amount unverified.',
                                          'source_id':d['rules']['metadata']['source_id']}]
        a=InnocentSinSummoning(*(d[k]for k in ('entities','skills','specials','rules')))
        p=a.plan('Pixie',999,999,set())
        self.assertEqual(p['status'],'unverified')
        self.assertTrue(all(p[k]is None for k in NULL_FIELDS))

    def test_all_actual_methods_and_bounded_arithmetic(self):
        for edition,raw,_,count in CASES:
            a=self.adapters[edition]
            pinned=load(raw+'/demon-data.json')
            self.assertEqual(set(a.by_name),set(pinned))
            source_ids={r['id']for r in self.data[edition]['sources']}
            known=0
            for name in a.by_name:
                req=a.requirements(name); rows=req['methods']
                self.assertTrue(rows)
                self.assertTrue(all(m['source_id']in source_ids for m in rows))
                self.assertEqual(req,{'target':name,'methods':self.data[edition]['rules']['summoning'][name]})
                # Mutating a prior response cannot change the cached requirements.
                req['methods'].clear()
                self.assertEqual(a.requirements(name)['methods'],self.data[edition]['rules']['summoning'][name])
                tariff=next((m for m in a.requirements(name)['methods']if m['kind']=='tarot'),None)
                if tariff is None:
                    p=a.plan(name,999,999,set())
                    self.assertIn(p['status'],('not_applicable','unverified'))
                    self.assertTrue(all(p[k]is None for k in NULL_FIELDS))
                    continue
                known+=1; q=tariff['count']
                self.assertGreater(q,0)
                # Compare explicit pinned data, not derived level formulas.
                self.assertEqual(q,80 if edition=='p2-ep' and name=='Pairika' else pinned[name]['cards'])
                self.assertEqual(tariff['arcana'],pinned[name]['race'])
                material=tariff['material_card']
                own=set() if material is None else {material}
                for direct,free in ((0,0),(0,999),(q,0),(999,999),(max(0,q-1),1),(q//2,q//3)):
                    p=a.plan(name,direct,free,own)
                    used_direct=min(q,direct)
                    used_free=0 if tariff['arcana']=='Fool'else min(q-used_direct,free)
                    self.assertEqual((p['required_tarot'],p['direct_tarot_used'],p['free_tarot_used'],
                                      p['missing_tarot']),(q,used_direct,used_free,q-used_direct-used_free))
                    self.assertEqual(p['status'],'missing_cards'if q-used_direct-used_free else 'card_requirements_met')
                    self.assertEqual(p['material_present'],None if material is None else True)
            self.assertEqual(known,121 if edition=='p2-is'else 137)

    def test_conflicting_card_counts_and_independent_reference_rows(self):
        i=self.adapters['p2-is']; e=self.adapters['p2-ep']
        # IS actual PSP player + ATWiki 223 corroborate Parvati129. A
        # combined guide printed 102 (also the exact lower Sif34 cost).
        self.assertEqual(self.tarot(i,'Parvati')['count'],129)
        # EP original PS1 table, PS/PSP ATWiki and independent PSP creator
        # twice report Pairika20 Moon80; do not retain the pinned 88 typo.
        self.assertEqual(self.tarot(e,'Pairika')['count'],80)
        self.assertEqual(e.plan('Pairika',70,5,set())['missing_tarot'],5)
        # No decisive PSP in-game support for the other conflicting values.
        for name,reported in [('Nannar',('292','301')),('Satan',('384','396'))]:
            p=e.plan(name,999,999,set())
            self.assertEqual(p['status'],'unverified')
            self.assertTrue(all(p[k]is None for k in NULL_FIELDS))
            self.assertFalse(any(m['kind']=='tarot'for m in p['methods']))
            notes=' '.join(m['condition']for m in p['methods'] if m['kind']=='unknown')
            self.assertTrue(all(x in notes for x in reported))
        # Independent title-specific captured guide data, not a level formula.
        for edition,refname in [('p2-is','p2_is_reference.json'),('p2-ep','p2_ep_reference.json')]:
            a=self.adapters[edition];ref=load(refname);matches=0
            for name,row in ref['roster'].items():
                methods=a.requirements(name)['methods']
                tariff=next((m for m in methods if m['kind']=='tarot'),None)
                if tariff is None or row['tarot']is None:continue
                if edition=='p2-is' and name=='Parvati':
                    self.assertEqual((tariff['count'],row['tarot']),(129,102))
                else:self.assertEqual(tariff['count'],row['tarot'])
                self.assertEqual(tariff['arcana'],row['arcana']);matches+=1
            self.assertGreater(matches,90)
    def test_fail_closed_invalid_counts_methods_and_cross_title_material(self):
        a=self.adapters['p2-is']
        for values in ((True,0),(0,True),(-1,0),(0,-1),(1000,0),(0,1000),(0.5,0)):
            with self.assertRaisesRegex(ValueError,'Invalid request'):
                a.plan('Pixie',*values,set())
        with self.assertRaisesRegex(ValueError,'Invalid request'):
            a.plan('Iris',72,0,{'Rainbow Gleam'})
        with self.assertRaisesRegex(ValueError,'Unknown Persona'):
            a.plan('not-in-title',0,0,set())
        data=self.data['p2-is']
        def corrupt(edit):
            rules=deepcopy(data['rules']);edit(rules)
            with self.assertRaises(ValueError):
                InnocentSinSummoning(data['entities'],data['skills'],data['specials'],rules)
        corrupt(lambda r:r['summoning'].pop('Pixie'))
        corrupt(lambda r:r['summoning']['Pixie'].append(deepcopy(r['summoning']['Pixie'][0])))
        def invalid_count(r):
            next(m for m in r['summoning']['Pixie']if m['kind']=='tarot')['count']=0
        corrupt(invalid_count)
        corrupt(lambda r:r['summoning']['Pixie'].append(
            {'kind':'mutation','from':'Pixie','condition':None,'source_id':'test'}))
        corrupt(lambda r:r['summoning']['Pixie'].append(
            {'kind':'mutation','from':'Matsuo-sama','condition':None,'source_id':'test'}))
        corrupt(lambda r:r.update(arcana={}))

