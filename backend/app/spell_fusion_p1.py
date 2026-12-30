"""Edition-specific Persona 1 demon Spell Card fusion witnesses.

The original Japanese PS1 game and PSP remake each provide their own roster,
obtainable cards, order chart and Totem facts. Neither uses Persona ingredients.
Both published guide formula variants are evaluated at the base Spell Card
levels; a result is exposed only if they agree.  Independently documented
PS1 and PSP high-level combinations support saturation at the top ordinary
rank, excluding Totem-only Personas and accident-only Fool Personas.  This
is a no-item intended-result calculator, not a game-state or RNG simulator.

Exact documented fixed Totem card pairs and generic Totems with a verified
ordinary result of matching Arcana are computed.  Unresolved ordinary outcomes
do not qualify. Gems, skill inheritance, accidents, contact success,
availability, stock, level and route restrictions are not simulated. The card order is kept in direct responses because effects on
skills and stats may depend on it, even when the ordinary identity agrees.

PS1: https://w.atwiki.jp/persona1/pages/543.html
https://note.com/de_z_gorzevalus/n/ne0311d8ae532
https://game.daihouko.com/megaten/persona/64.html
PSP: https://w.atwiki.jp/persona1/pages/36.html
https://gamefaqs.gamespot.com/boards/924580-shin-megami-tensei-persona/63551971
https://kojikoji2200.blog.fc2.com/blog-entry-2450.html
https://w.atwiki.jp/persona1/pages/26.html
Conflicting strict threshold: https://wikiwiki.jp/persona/セルフ合体表
https://kouryakutsushin.com/persona/mix-basic.htm
"""
from bisect import bisect_left, bisect_right
from copy import deepcopy
from itertools import combinations
from typing import Literal, TypedDict


class SpellCardRow(TypedDict):
    name: str
    name_ja: str
    order: str
    level: int
    transfers: list[str]
    areas: list[str]
    source_id: str


class TotemRow(TypedDict):
    result: str
    item: str
    ingredients: list[str] | None
    source_id: str


class SpellCardCatalog(TypedDict):
    cards: list[SpellCardRow]
    totems: list[TotemRow]


class SpellCardResult(TypedDict):
    status: Literal['found','not_applicable','unverified']
    cards: list[str]
    totem: str | None
    result: str | None
    condition: str | None
    source_id: str | None
    basis: Literal['base_spell_cards']


class SpellCardRecipePage(TypedDict):
    recipes: list[SpellCardResult]
    total: int
    offset: int
    limit: int
    next_offset: int | None
    basis: Literal['base_spell_cards']


_ORDER_NAMES=frozenset((
    'Night','Yoma','Fairy','Divine','Fallen','Snake','Drake','Flight',
    'Raptor','Beast','Wilder','Femme','Brute','Jirae','Jaki','Haunt',
    'Spirit','Grave','Foul',
))
_ARCANA=frozenset((
    'Fool','Magician','Priestess','Empress','Emperor','Hierophant',
    'Lovers','Chariot','Strength','Hermit','Fortune','Justice','Hanged',
    'Death','Temperance','Devil','Tower','Star','Moon','Sun',
    'Judgement','World',
))
_FIXED_NAMES=frozenset((
    'Garuda','Ildanach','Indra','Kali','Lucifer','Pallas Athena','Shiva',
    'Shokuin','Skuld','Vishnu','Vohu Manah',
))
_ACCIDENT_NAMES=frozenset(('Kamakura Gongorou','Narukami','Tenjiku Tokubei'))
_CARD_KEYS={'name','name_ja','order','level','transfers','areas','source_id'}
_TOTEM_KEYS={'result','item','ingredients','source_id'}
_RULE_KEYS={'metadata','spell_cards','totems','card_fusion'}
_FUSION_KEYS={'chart','ordinary_threshold','saturate','generic_totems','source_id','threshold_source_id'}
_ORDINARY_CONDITION='Intended no-item result. Fusion accidents, character level, stock, and route access are not checked.'
_FIXED_CONDITION='Exact card pair with the required Totem. Character level, stock, route access, and accidents are not checked.'
_DISPUTED_CONDITION='Sources disagree at this exact level boundary. The intended result is not yet verified.'
_GENERIC_CONDITION='Matching verified ordinary Arcana with the required Totem. Character level, stock, route access, and accidents are not checked.'
_WRONG_ARCANA_CONDITION='The verified ordinary result has a different Arcana from this Totem.'
_WRONG_FIXED_CONDITION='These are not the documented required cards for this Totem.'
_SAME_ORDER_CONDITION='Ordinary Spell Card fusion requires two different demon Orders.'


def _text(value):
    return isinstance(value,str) and bool(value.strip())


def _text_list(value):
    return isinstance(value,list) and all(_text(v) for v in value)


class _Persona1SpellFusion:
    """Shared proven two-card mechanics; independent edition inputs."""

    edition: str
    label: str

    def __init__(self,entities:list[dict],skills:list[dict],specials:list[dict],rules:dict):
        self.by_name={row['name']:row for row in entities}
        meta=rules.get('metadata')
        if (set(rules) not in (_RULE_KEYS,_RULE_KEYS|{'source_id'})
                or not isinstance(meta,dict) or specials!=[]
                or meta.get('mechanics')!='spell_card_fusion'
                or meta.get('source_id')!=self.edition+'-metadata'
                or meta.get('learned_skill_basis')!='rank'
                or type(meta.get('max_ingredients'))is not int or meta['max_ingredients']!=0
                or len(entities)!=100 or len(self.by_name)!=100
                or {r['arcana'] for r in entities}!=_ARCANA
                or any(type(r['level'])is not int or not 1<=r['level']<=99 for r in entities)
                or {r['name'] for r in entities if r['arcana']=='Fool'}!=_ACCIDENT_NAMES):
            raise ValueError(f'{self.label} requires its own Spell Card fusion data.')
        raw_cards=rules.get('spell_cards')
        if not isinstance(raw_cards,list) or len(raw_cards)!=142:
            raise ValueError(f'Invalid {self.label} Spell Card catalogue.')
        cards={}
        for row in raw_cards:
            if (not isinstance(row,dict) or row.keys()!=_CARD_KEYS
                    or not _text(row['name']) or row['name'] in cards
                    or not _text(row['name_ja']) or row['order'] not in _ORDER_NAMES
                    or type(row['level'])is not int or not 1<=row['level']<=99
                    or not _text_list(row['transfers']) or not _text_list(row['areas'])
                    or row['source_id']!=self.edition+'-cards'):
                raise ValueError(f'Invalid {self.label} Spell Card row.')
            cards[row['name']]=deepcopy(row)
        if {c['order'] for c in cards.values()}!=_ORDER_NAMES:
            raise ValueError(f'Incomplete {self.label} demon Orders.')
        self._cards=cards
        self.card_names=frozenset(cards)

        raw_totems=rules.get('totems')
        if not isinstance(raw_totems,list) or len(raw_totems)!=40:
            raise ValueError(f'Invalid {self.label} Totem catalogue.')
        totems={}; targets=set(); fixed=set()
        for row in raw_totems:
            if (not isinstance(row,dict) or row.keys()!=_TOTEM_KEYS
                    or not _text(row['result']) or row['result'] not in self.by_name
                    or row['result'] in targets or row['result'] in _ACCIDENT_NAMES
                    or not _text(row['item']) or row['item'] in totems
                    or row['source_id']!=self.edition+'-totems'):
                raise ValueError(f'Invalid {self.label} Totem row.')
            ingredients=row['ingredients']
            if ingredients is not None:
                if (not _text_list(ingredients) or len(ingredients)!=2
                        or len(set(ingredients))!=2
                        or not set(ingredients)<=cards.keys()
                        or row['result'] not in _FIXED_NAMES):
                    raise ValueError(f'Invalid {self.label} fixed Totem recipe.')
                fixed.add(row['result'])
            targets.add(row['result'])
            totems[row['item']]=deepcopy(row)
        if fixed!=_FIXED_NAMES:
            raise ValueError(f'Incomplete {self.label} fixed Totem recipes.')
        self._totems=totems
        self.totem_items=frozenset(totems)

        fusion=rules.get('card_fusion')
        if (not isinstance(fusion,dict) or fusion.keys()!=_FUSION_KEYS
                or fusion['ordinary_threshold']!='intersection_inclusive_strict'
                or fusion['saturate'] is not True
                or fusion['generic_totems']!='verified_ordinary_arcana'
                or fusion['source_id']!=self.edition+'-chart'
                or fusion['threshold_source_id']!=self.edition+'-threshold'):
            raise ValueError(f'Invalid {self.label} ordinary formula policy.')
        chart=fusion['chart']
        if (not isinstance(chart,dict) or set(chart)!=_ORDER_NAMES
                or any(not isinstance(others,dict) or set(others)!=_ORDER_NAMES-{order}
                       for order,others in chart.items())):
            raise ValueError(f'Invalid {self.label} demon Order chart.')
        for order,others in chart.items():
            for other,arcana in others.items():
                if arcana not in _ARCANA-{'Fool'} or chart[other][order]!=arcana:
                    raise ValueError(f'Invalid {self.label} demon Order chart.')
        self._chart=deepcopy(chart)
        self._source=fusion['source_id']
        self._threshold_source=fusion['threshold_source_id']
        pools={a:[] for a in _ARCANA-{'Fool'}}
        for row in entities:
            if row['name'] not in targets|_ACCIDENT_NAMES:
                pools[row['arcana']].append((row['level'],row['name']))
        if (any(not pool for pool in pools.values())
                or sum(map(len,pools.values()))!=57
                or any(len({lv for lv,_ in pool})!=len(pool) for pool in pools.values())):
            raise ValueError(f'Incomplete or ambiguous {self.label} ordinary ranks.')
        self._pools={arcana:tuple(sorted(pool)) for arcana,pool in pools.items()}
        self._levels={arcana:tuple(lv for lv,_ in pool) for arcana,pool in self._pools.items()}

        # There are fewer than 10,011 unordered pairs even with all 142 cards.
        # Build the complete verified *identity* reverse index. The documented
        # input order is retained for fixed recipes. Generic Totems add one row
        # per known target item and matching verified ordinary pair, never
        # extrapolating across an unresolved ordinary result.
        generic_by_arcana={a:[] for a in self._pools}
        for item,totem in totems.items():
            if totem['ingredients'] is None:
                generic_by_arcana[self.by_name[totem['result']]['arcana']].append((totem['result'],item))
        self._recipes={name:[] for name in self.by_name}
        self._disputed_count=0
        self._overflow_count=0
        names=sorted(cards,key=lambda name:(cards[name]['level'],name))
        for a,b in combinations(names,2):
            result=self._ordinary(a,b)
            if result is None:
                continue
            inclusive,strict,overflow=result
            if overflow:
                self._overflow_count+=1
            if inclusive!=strict:
                self._disputed_count+=1
                continue
            self._recipes[inclusive].append((a,b,None))
            for target,item in generic_by_arcana[self.by_name[inclusive]['arcana']]:
                self._recipes[target].append((a,b,item))
        for item,totem in totems.items():
            if totem['ingredients'] is not None:
                a,b=totem['ingredients']
                self._recipes[totem['result']].append((a,b,item))
        self._recipes={target:tuple(sorted(rows,key=lambda row:(
            max(self._cards[row[0]]['level'],self._cards[row[1]]['level']),
            self._cards[row[0]]['level']+self._cards[row[1]]['level'],
            row[0],row[1],row[2] or '',
        ))) for target,rows in self._recipes.items()}

    def _ordinary(self,a:str,b:str)->tuple[str,str,bool]|None:
        x,y=self._cards[a],self._cards[b]
        if x['order']==y['order']:
            return None
        arcana=self._chart[x['order']][y['order']]
        threshold=(x['level']+y['level'])//2+3
        ranks=self._pools[arcana];levels=self._levels[arcana]
        # Independently sourced inclusive >= and strict >. Both top-rank
        # outcomes saturate when the next ordinary rank does not exist.
        left=bisect_left(levels,threshold)
        right=bisect_right(levels,threshold)
        last=len(ranks)-1
        return ranks[min(left,last)][1],ranks[min(right,last)][1],left>last

    @staticmethod
    def _result(cards,totem,status,result,condition,source_id)->SpellCardResult:
        return {'status':status,'cards':list(cards),'totem':totem,'result':result,
                'condition':condition,'source_id':source_id,'basis':'base_spell_cards'}

    def card_catalog(self)->SpellCardCatalog:
        return {'cards':deepcopy(list(self._cards.values())),
                'totems':deepcopy(list(self._totems.values()))}

    def spell_fuse(self,cards:tuple[str,str],totem:str|None=None)->SpellCardResult:
        if (not isinstance(cards,(tuple,list)) or len(cards)!=2
                or any(not isinstance(name,str) or name not in self.card_names for name in cards)):
            raise ValueError('Unknown Spell Card in this edition.')
        if totem is not None and (not isinstance(totem,str) or totem not in self.totem_items):
            raise ValueError('Unknown Totem in this edition.')
        if totem is not None:
            row=self._totems[totem]
            if row['ingredients'] is not None:
                if set(cards)==set(row['ingredients']):
                    return self._result(cards,totem,'found',row['result'],_FIXED_CONDITION,row['source_id'])
                return self._result(cards,totem,'not_applicable',None,_WRONG_FIXED_CONDITION,row['source_id'])
            # Generic Totem overrides the ordinary rank only when the exact
            # no-item pair has a verified result with matching Arcana.
            ordinary=self._ordinary(*cards)
            if ordinary is None:
                return self._result(cards,totem,'not_applicable',None,_SAME_ORDER_CONDITION,self._source)
            inclusive,strict,_=ordinary
            if inclusive!=strict:
                return self._result(cards,totem,'unverified',None,_DISPUTED_CONDITION,self._threshold_source)
            if self.by_name[inclusive]['arcana']!=self.by_name[row['result']]['arcana']:
                return self._result(cards,totem,'not_applicable',None,_WRONG_ARCANA_CONDITION,row['source_id'])
            return self._result(cards,totem,'found',row['result'],_GENERIC_CONDITION,row['source_id'])
        result=self._ordinary(*cards)
        if result is None:
            return self._result(cards,None,'not_applicable',None,_SAME_ORDER_CONDITION,self._source)
        inclusive,strict,_=result
        if inclusive!=strict:
            return self._result(cards,None,'unverified',None,_DISPUTED_CONDITION,self._threshold_source)
        return self._result(cards,None,'found',inclusive,_ORDINARY_CONDITION,self._source)

    def recipe_page(self,target:str,offset:int,limit:int)->SpellCardRecipePage:
        if not isinstance(target,str) or target not in self.by_name:
            raise ValueError('Unknown Persona in this edition.')
        if type(offset)is not int or offset<0 or type(limit)is not int or not 1<=limit<=200:
            raise ValueError('Invalid recipe page.')
        rows=self._recipes[target]; total=len(rows)
        page=[self.spell_fuse((a,b),item) for a,b,item in rows[offset:offset+limit]]
        return {'recipes':page,'total':total,'offset':offset,'limit':limit,
                'next_offset':offset+limit if offset+limit<total else None,
                'basis':'base_spell_cards'}


class Persona1PS1SpellFusion(_Persona1SpellFusion):
    """Original Japanese PS1 (not the cut Western Revelations release)."""
    edition='p1-ps1'
    label='original Persona'


class Persona1PSPSpellFusion(_Persona1SpellFusion):
    """Persona PSP remake data, including its own native rank additions."""
    edition='p1-psp'
    label='Persona PSP'
