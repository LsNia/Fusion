"""Independent Spell Card calculation regression across both actual P1 editions.

Source-backed card levels and Persona ranks come from the separate PS1/PSP
GKWiki reference tables, not from modern Persona fusion. The linear oracle
compares both documented threshold interpretations, and every published
reverse row is replayed. No database or game is used.
"""
from collections import Counter
from copy import deepcopy
from itertools import combinations
from pathlib import Path
import json
import unittest

from app.spell_fusion_p1 import Persona1PS1SpellFusion, Persona1PSPSpellFusion

DATA=Path(__file__).resolve().parents[1]/'data'
EDITIONS=(
    ('p1-ps1','p1_ps1_reference.json',Persona1PS1SpellFusion),
    ('p1-psp','p1_psp_reference.json',Persona1PSPSpellFusion),
)
# Independent source guides documented these specific pairs, not generated
# expected names from the adapter. Some were illustrated with skill tablets;
# tablets do not change the ordinary Persona identity.
CONTROLS=(
    ('Preta','Hoodlum','Lilim'),
    ('Jack Frost D','Cait Sith','Ame no Uzume'),
    ('Pixie D','Nacht Kobold','Urvashi'),
    ('Ihika','Mr. Zombie','Fuutai'),
    ('Slime','Mr. Zombie','Janus'),
    ('Slime','Zombie Boy','Janus'),
    ('Poltergeist','Slime','Pixie'),
    ('Nacht Kobold','Preta','Jack Frost'),
    ('Gremlin','Jack Frost D','Gozu-Tennoh'),
    ('Megaera','Kokkuri','Azrael'),
    ('Enku','Zombie Painter','Azrael'),
    ('Ocypete','Tisiphone','Yatagarasu'),
)


def read(path):
    return json.loads((DATA/path).read_text(encoding='utf-8'))


def construct(factory,snapshot):
    return factory(*(snapshot[key] for key in ('entities','skills','specials','rules')))


class Persona1SpellFusionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.snapshots={edition:read(edition+'.json') for edition,_,_ in EDITIONS}
        cls.adapters={edition:construct(factory,cls.snapshots[edition]) for edition,_,factory in EDITIONS}
        cls.references={edition:read(ref) for edition,ref,_ in EDITIONS}
        cls.raw_chart=read('raw_p1_core/fusion-chart.json')
        cls.raw_fixed=read('raw_p1_core/special-recipes.json')
        cls.raw_totems=read('raw_p1_core/fusion-prereqs.json')

    def test_exact_editions_and_no_persona_fusion_fallback(self):
        for edition,_,factory in EDITIONS:
            with self.subTest(edition=edition):
                adapter=self.adapters[edition]
                self.assertEqual(len(adapter.by_name),100)
                self.assertEqual(len(adapter.card_names),142)
                self.assertEqual(len(adapter.totem_items),40)
                self.assertEqual(self.snapshots[edition]['specials'],[])
                for attr in ('fuse','recipes','optimize','preferred_recipe','allowed','requirements','plan'):
                    self.assertFalse(hasattr(adapter,attr))
                other='p1-psp' if edition=='p1-ps1' else 'p1-ps1'
                with self.assertRaises(ValueError):
                    construct(factory,self.snapshots[other])
                with self.assertRaises(ValueError):
                    construct(factory,read('p5r.json'))

    def test_independent_roster_orders_levels_and_totem_references(self):
        for edition,_,_ in EDITIONS:
            adapter=self.adapters[edition];ref=self.references[edition]
            rows={r['name']:r for r in adapter.card_catalog()['cards']}
            with self.subTest(edition=edition):
                independent=ref['enemies']
                expected={name for name,row in independent.items()
                          if row['order'] in self.raw_chart['races']}
                self.assertEqual(set(rows),expected)
                for name,row in rows.items():
                    self.assertEqual((row['level'],row['order']),
                                     (independent[name]['level'],independent[name]['order']))
                self.assertEqual(set(adapter.by_name),set(ref['roster']))
                for name,row in adapter.by_name.items():
                    self.assertEqual((row['level'],row['arcana']),
                                     (ref['roster'][name]['level'],ref['roster'][name]['arcana']))
                self.assertEqual({row['result'] for row in adapter.card_catalog()['totems']},
                                 set(ref['totems']))
                # The two original Japanese source guides independently
                # corroborate exactly the same identity roster/card levels,
                # while the separate snapshots retain port-specific other fields.

    def test_actual_ordinary_source_controls_and_overflow(self):
        for edition,_,_ in EDITIONS:
            a=self.adapters[edition]
            for first,second,expected in CONTROLS:
                with self.subTest(edition=edition,cards=(first,second)):
                    for cards in ((first,second),(second,first)):
                        r=a.spell_fuse(cards)
                        self.assertEqual(r['status'],'found')
                        self.assertEqual(r['result'],expected)
                        self.assertEqual(r['cards'],list(cards))
                        self.assertIsNone(r['totem'])
            # Original PS1 firsthand high Fallen + Zombie Painter,
            # https://note.com/de_z_gorzevalus/n/ne0311d8ae532
            # PSP firsthand Cherub + Moh Shuvuu intended Yatagarasu before
            # a documented unexpected fusion accident:
            # https://kojikoji2200.blog.fc2.com/blog-entry-2450.html
            cards={r['name']:r for r in a.card_catalog()['cards']}
            for one,two,target in (('Paimon','Zombie Painter','Loki'),
                                    ('Cherub','Moh Shuvuu','Yatagarasu')):
                self.assertGreater((cards[one]['level']+cards[two]['level'])//2+3,
                                   a.by_name[target]['level'])
                self.assertEqual(a.spell_fuse((one,two))['result'],target)
            # Strict/inclusive conflict at non-top Justice rank, not globally
            # impossible and never inserted as either candidate recipe.
            disputed=a.spell_fuse(('Aello','Enku'))
            self.assertEqual(disputed['status'],'unverified')
            self.assertIsNone(disputed['result'])

    def test_exact_fixed_totem_pairs_and_explicit_out_of_scope(self):
        for edition,_,_ in EDITIONS:
            a=self.adapters[edition]
            catalog=a.card_catalog()
            by_result={row['result']:row for row in catalog['totems']}
            self.assertEqual(len(by_result),40)
            fixed={name:cards for name,cards in self.raw_fixed.items() if cards}
            self.assertEqual(len(fixed),11)
            for name,cards in fixed.items():
                with self.subTest(edition=edition,target=name):
                    row=by_result[name]
                    self.assertEqual(set(row['ingredients']),set(cards))
                    self.assertEqual(row['item'],self.raw_totems[name])
                    for order in (cards,list(reversed(cards))):
                        r=a.spell_fuse(tuple(order),row['item'])
                        self.assertEqual((r['status'],r['result']),('found',name))
                    self.assertNotEqual(a.spell_fuse(tuple(cards))['result'],name)
                    wrong=next(n for n in a.card_names if n not in cards)
                    r=a.spell_fuse((cards[0],wrong),row['item'])
                    self.assertEqual(r['status'],'not_applicable')
                    self.assertIsNone(r['result'])
                    self.assertEqual(a.recipe_page(name,0,200)['total'],1)
            self.assertEqual(sum(row['ingredients'] is None for row in by_result.values()),29)
            for name in ('Kamakura Gongorou','Narukami','Tenjiku Tokubei'):
                self.assertEqual(a.recipe_page(name,0,200)['total'],0)

    def test_generic_totem_source_examples_and_unverified_boundary(self):
        # Original PS1 separate guide: https://game.daihouko.com/megaten/persona/64.html
        # and PS ATWiki /561, /562 (Fallen+Hanako with Suitengu; Haunt or
        # Divine+Zombie Painter with Amber Glasses). PSP contemporary firsthand
        # diary https://kojikoji2200.blog.fc2.com/blog-entry-2449.html and
        # /blog-entry-2452.html gives the following exact card/item examples.
        # The source rule is an explicit ordinary Arcana match, not a rank
        # equality requirement. Each adapter independently uses its own data.
        controls=(
            ('Eligor','Hanako','Hermod','Suitengu Talisman','Varuna'),
            ('Miyasudokoro','Zombie Painter','Armaiti','Amber Glasses','Yamaoka'),
            ('Vetala','Kuchisake-Onna','Ankou','Babylonian Coffin','Mot'),
            ('Gdon','Tengu','Baal','Rosetta Stone','Amen Ra'),
            ('Yaksa','Crom Cruach','Seiten Taisei','Purified Water','Susanoo'),
            # PSP source also explicitly permits any weak Priestess pair
            # with Present to make Urd; equivalent PS1 Arcana rule.
            ('Jack Frost D','Cait Sith','Ame no Uzume','Present','Urd'),
        )
        for edition,_,_ in EDITIONS:
            a=self.adapters[edition]
            for first,second,base,item,target in controls:
                with self.subTest(edition=edition,cards=(first,second),item=item):
                    self.assertEqual(a.spell_fuse((first,second))['result'],base)
                    for inputs in ((first,second),(second,first)):
                        r=a.spell_fuse(inputs,item)
                        self.assertEqual((r['status'],r['result']),('found',target))
                        self.assertEqual(r['cards'],list(inputs))
                        self.assertEqual(r['source_id'],edition+'-totems')
                    self.assertNotEqual(base,target)
                    self.assertEqual(a.by_name[base]['arcana'],a.by_name[target]['arcana'])
            self.assertEqual(a.spell_fuse(('Preta','Hoodlum'),'Present')['status'],'not_applicable')
            self.assertEqual(a.spell_fuse(('Preta','Preta'),'Present')['status'],'not_applicable')
            # Justice threshold conflict: don't bypass uncertainty solely
            # because chart Arcana matches the generic Totem's Arcana.
            r=a.spell_fuse(('Aello','Enku'),'Victorian Rune')
            self.assertEqual((r['status'],r['result']),('unverified',None))
            self.assertEqual(a.spell_fuse(('Aello','Enku'))['status'],'unverified')
            self.assertEqual(a.recipe_page('Urd',0,200)['total'],509)
            self.assertEqual(a.recipe_page('Mot',0,200)['total'],239)

    def test_all_pairs_independent_linear_oracle_and_complete_reverse_pages(self):
        races=self.raw_chart['races']
        positions={order:i for i,order in enumerate(races)}
        for edition,_,_ in EDITIONS:
            a=self.adapters[edition];ref=self.references[edition]
            cards={n:ref['enemies'][n] for n in a.card_names}
            normal={}
            for name,row in ref['roster'].items():
                if name not in ref['totems'] and row['arcana']!='Fool':
                    normal.setdefault(row['arcana'],[]).append((row['level'],name))
            for pool in normal.values():
                pool.sort()
            expected={name:set() for name in a.by_name}
            generic={name:item for name,item in self.raw_totems.items() if not self.raw_fixed.get(name)}
            self.assertEqual(len(generic),29)
            counts=Counter();generic_found=0
            for one,two in combinations(sorted(cards),2):
                x,y=cards[one],cards[two]
                if x['order']==y['order']:
                    status,target='not_applicable',None
                else:
                    i,j=sorted((positions[x['order']],positions[y['order']]))
                    arcana=self.raw_chart['table'][i][j-i]
                    rank=normal[arcana]
                    threshold=(x['level']+y['level'])//2+3
                    # This deliberately uses linear scans, not adapter bisect.
                    include=next((name for lv,name in rank if lv>=threshold),rank[-1][1])
                    strict=next((name for lv,name in rank if lv>threshold),rank[-1][1])
                    if threshold>rank[-1][0]:
                        counts['overflow']+=1
                    status,target=('found',include) if include==strict else ('unverified',None)
                counts[status]+=1
                for inputs in ((one,two),(two,one)):
                    actual=a.spell_fuse(inputs)
                    self.assertEqual((actual['status'],actual['result']),(status,target),(edition,inputs))
                    self.assertEqual(actual['cards'],list(inputs))
                if status=='found':
                    expected[target].add((frozenset((one,two)),None))
                # All 29 generic Totems are also checked for every pair;
                # no-item ambiguity never becomes a generic witness.
                for totem_target,item in generic.items():
                    if status=='found' and ref['roster'][target]['arcana']==ref['roster'][totem_target]['arcana']:
                        generic_status,generic_target='found',totem_target
                        expected[totem_target].add((frozenset((one,two)),item))
                        generic_found+=1
                    elif status=='unverified':
                        generic_status,generic_target='unverified',None
                    else:
                        generic_status,generic_target='not_applicable',None
                    actual=a.spell_fuse((two,one),item)
                    self.assertEqual((actual['status'],actual['result']),
                                     (generic_status,generic_target),(edition,(one,two),item))
            self.assertEqual(generic_found,14072)
            self.assertEqual(counts,{'found':9234,'unverified':307,'not_applicable':470,'overflow':2825})
            for name,cards_ in self.raw_fixed.items():
                if cards_:
                    expected[name].add((frozenset(cards_),self.raw_totems[name]))
            for name in a.by_name:
                seen=set();offset=0
                all_rows=[]
                while True:
                    page=a.recipe_page(name,offset,37)
                    self.assertEqual(page['total'],len(expected[name]))
                    self.assertEqual(page['offset'],offset)
                    self.assertEqual(page['limit'],37)
                    self.assertLessEqual(len(page['recipes']),37)
                    for row in page['recipes']:
                        self.assertEqual((row['status'],row['result']),('found',name))
                        self.assertEqual(row,a.spell_fuse(tuple(row['cards']),row['totem']))
                        key=(frozenset(row['cards']),row['totem'])
                        self.assertNotIn(key,seen)
                        seen.add(key)
                        all_rows.append(row)
                    if page['next_offset'] is None:
                        break
                    self.assertEqual(page['next_offset'],offset+37)
                    offset=page['next_offset']
                self.assertEqual(seen,expected[name])
                ordered=sorted(all_rows,key=lambda row:(
                    max(cards[n]['level'] for n in row['cards']),
                    sum(cards[n]['level'] for n in row['cards']),
                    *row['cards'], row['totem'] or '',
                ))
                self.assertEqual(all_rows,ordered)
                self.assertEqual(a.recipe_page(name,len(seen)+100,37)['recipes'],[])
            self.assertEqual(sum(map(len,expected.values())),23317)
            self.assertEqual(a.recipe_page('Pyro Jack',0,200)['total'],600)

    def test_structural_validation_and_immutable_outputs(self):
        for edition,_,factory in EDITIONS:
            a=self.adapters[edition]
            with self.subTest(edition=edition):
                for args in ((('missing','Hoodlum'),), (('Preta',),),
                             (('Preta','Hoodlum'),'missing')):
                    with self.assertRaises(ValueError):
                        a.spell_fuse(*args)
                self.assertEqual(a.spell_fuse(('Preta','Preta'))['status'],'not_applicable')
                for target,offset,limit in (('missing',0,10),('Lilim',-1,10),('Lilim',0,0),('Lilim',0,201)):
                    with self.assertRaises(ValueError):
                        a.recipe_page(target,offset,limit)
                cards=a.card_catalog();cards['cards'].clear();cards['totems'][0]['item']='not real'
                self.assertEqual(len(a.card_catalog()['cards']),142)
                self.assertNotIn('not real',a.totem_items)
                page=a.recipe_page('Pyro Jack',0,1)
                page['recipes'][0]['cards'].clear()
                self.assertEqual(len(a.recipe_page('Pyro Jack',0,1)['recipes'][0]['cards']),2)
                for field,value in (('ordinary_threshold','inclusive'),('saturate',False),('generic_totems','chart_only')):
                    malformed=deepcopy(self.snapshots[edition]);malformed['rules']['card_fusion'][field]=value
                    with self.assertRaises(ValueError):
                        construct(factory,malformed)
                malformed=deepcopy(self.snapshots[edition])
                malformed['rules']['spell_cards'].pop()
                with self.assertRaises(ValueError):
                    construct(factory,malformed)
