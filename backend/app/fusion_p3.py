"""Original 2006-07 Persona 3 PS2, not FES/Journey expansion or Portable.

Original source references (see data/P3_README.md for full provenance):
* Pinned aqiu 3f1444f `src/app/p3/data/van-*` and `pair-special-recipes`.
* https://game.daihouko.com/persona/3/53.html, original-only chart; and
  https://w.atwiki.jp/wiki10_persona3/pages/95.html (Aug 2006 triple chart).
* https://gamefaqs.gamespot.com/ps2/932312-shin-megami-tensei-persona-3/faqs/49926
  (original Arthellinus, base floor(avg)+1/+5, current lead, ties, same-arc).
* https://gamefaqs.gamespot.com/ps2/932312-shin-megami-tensei-persona-3/faqs/44370
  (2007 original recipes, pair overflow and distinct triple Seth overflow).
* https://gamefaqs.gamespot.com/boards/932312-shin-megami-tensei-persona-3/41011639
  (original Mot generic-top ordinary pair/triangle behavior).

Source-supported all unlocks, not game-hardware verification. Distinct dyads
rise from floor(base average)+1 and saturate at ordinary top rank; same Arcana
selects downwards inclusively, excluding both inputs. Ordinary triangle uses
normal-chart intermediate of the two lower CURRENT levels, then independent
triangle chart with highest CURRENT level; lower Arcana index wins a tie.
Result cutoff is floor(BASE average)+5. Ascend skipping all operands and fixed
results. Mixed-Arcana triangles saturate at ordinary top rank (original Seth
example and Mot source), unlike the pinned generic triple shortcut. If that
mixed top is itself an ingredient and no ascending nonoperand candidate exists,
there is insufficient original evidence for a lower fallback: report unverified
and exclude from reverse/planning. All-same Arcana has no saturation (original
strongest-three invalid example). The 18 exact fixed sets override arithmetic.

Original inheritance is randomized potential eligibility, not a promised roll.
Only ordinary native donors are modeled, no fusion spells (3883 sentinel),
Heart item generation, cards, skill mutation, accident, incense, party, unlock
simulation or FES/Portable/ReLoad data. Recovery->Dark and Trafuri transfer are
conservatively outside verified scope. No other adapter supplies these rules.
Only the generic compact reverse index/planning storage is shared.
"""
from bisect import bisect_left, bisect_right

from .fusion import Recipe
from .fusion_compact import CompactFusionIndex, _FIXED, _pair_code, _triple_code


P3_ARCANA_ORDER = (
    'Fool', 'Magician', 'Priestess', 'Empress', 'Emperor', 'Hierophant',
    'Lovers', 'Chariot', 'Justice', 'Hermit', 'Fortune', 'Strength',
    'Hanged', 'Death', 'Temperance', 'Devil', 'Tower', 'Star', 'Moon',
    'Sun', 'Judgement',
)
P3_AFFINITIES = ('slash','strike','pierce','fire','ice','electric','wind','light','dark','almighty')
P3_SKILL_ELEMENTS = frozenset((*P3_AFFINITIES,'ailment','healing','support','passive','special'))
# 13 original profiles: positive source ratio = possible, not guaranteed.
# Old raw `spa`/`spb` aren't the canonical ordinary 'special' school; no
# unsupported inference from these columns. Passive explicit source eligibility.
_P3_INHERITANCE_WORDS = {
    'slash': 'slash strike pierce almighty healing support passive',
    'strike': 'slash strike pierce almighty healing support passive',
    'pierce': 'slash strike pierce almighty healing support passive',
    'fire': 'slash strike pierce fire light dark almighty ailment healing support passive',
    'ice': 'slash strike pierce ice light dark almighty ailment healing support passive',
    'elec': 'slash strike pierce electric light dark almighty ailment healing support passive',
    'wind': 'slash strike pierce wind light dark almighty ailment healing support passive',
    'light': 'fire ice electric wind light almighty healing support passive',
    'dark': 'slash strike pierce fire ice electric wind dark almighty ailment passive',
    'lidark': 'fire ice electric wind light dark almighty ailment healing support passive',
    'ailment': 'fire ice electric wind dark almighty ailment support passive',
    # Original ATWiki says Dark prohibited while pinned/Arthellinus show
    # low positive, so use the conservative intersection for this cell.
    'recovery': 'fire ice electric wind light almighty ailment healing support passive',
    'all': 'slash strike pierce fire ice electric wind light dark almighty ailment healing support passive',
}
P3_INHERITANCE = {name:frozenset(words.split()) for name,words in _P3_INHERITANCE_WORDS.items()}
_UNVERIFIED = -2


class Persona3Fusion(CompactFusionIndex):
    """Independent original P3 arithmetic over its own verified snapshot."""
    def __init__(self,entities:list[dict],skills:list[dict],specials:list[dict],rules:dict):
        self.by_name={row['name']:row for row in entities}
        self.rules=rules
        self.specials={frozenset(row['ingredients']):row['result'] for row in specials}
        self._validate(entities,skills,specials)
        self._names=tuple(sorted(self.by_name))
        self._ids={name:i for i,name in enumerate(self._names)}
        self._rows=tuple(self.by_name[name] for name in self._names)
        self._levels=tuple(row['level'] for row in self._rows)
        self._stats=tuple(sum(row['stats']) for row in self._rows)
        arcids={arc:i for i,arc in enumerate(P3_ARCANA_ORDER)}
        self._arcs=tuple(arcids[row['arcana']] for row in self._rows)
        self._normal_chart=tuple(tuple(arcids.get(rules['arcana'][a].get(b),-1)
                                  for b in P3_ARCANA_ORDER) for a in P3_ARCANA_ORDER)
        self._triangle_chart=tuple(tuple(arcids[rules['triangle'][a][b]]
                                    for b in P3_ARCANA_ORDER) for a in P3_ARCANA_ORDER)
        self._ranks=tuple(tuple(sorted((i for i,row in enumerate(self._rows)
                if self._arcs[i]==arc and not row['special']),key=self._levels.__getitem__))
                for arc in range(len(P3_ARCANA_ORDER)))
        rank_levels=tuple(tuple(self._levels[i] for i in rank) for rank in self._ranks)
        self._up=tuple(tuple(bisect_left(levels,q)for q in range(105))for levels in rank_levels)
        self._down=tuple(tuple(bisect_right(levels,q)-1 for q in range(105))for levels in rank_levels)
        self._priority=tuple((lv,-arc) for lv,arc in zip(self._levels,self._arcs))
        self._fixed=tuple((self._ids[row['result']],tuple(self._ids[n] for n in row['ingredients'])) for row in specials)
        self._fixed_keys={frozenset(parts):(result,_FIXED|i) for i,(result,parts) in enumerate(self._fixed)}
        self._fixed_pairs={_pair_code(*sorted(parts)):result for result,parts in self._fixed if len(parts)==2}
        self._fixed_triples={_triple_code(*sorted(parts)):result for result,parts in self._fixed if len(parts)==3}
        donor_names={s for row in entities for s in row['skills']}
        transferable=[s for s in skills if s['name'] in donor_names and s['transferable'] and not s['unique']]
        self.allowed={row['name']:sorted({*row['skills'],*(s['name'] for s in transferable
                          if s['element'] in P3_INHERITANCE[row['inherits']])},key=str.casefold) for row in entities}
        self._build_index()

    def _validate(self,entities,skills,specials):
        arcs=set(P3_ARCANA_ORDER); meta=self.rules.get('metadata',{})
        if (len(entities)!=145 or len(self.by_name)!=145 or {p['arcana'] for p in entities}!=arcs
                or self.rules.get('arcana_order')!=list(P3_ARCANA_ORDER)
                or self.rules.get('treasure')!={} or self.rules.get('unverified_boundaries')!=['mixed_triangle_top_operand']
                or meta.get('default_persona')!='Orpheus' or meta.get('max_ingredients')!=6
                or meta.get('inheritance_scope')!='ordinary_native_donor'
                or meta.get('affinity_elements')!=list(P3_AFFINITIES)):
            raise ValueError('Original Persona 3 requires its own edition data.')
        for field,size in (('arcana',357),('triangle',441)):
            chart=self.rules.get(field,{})
            if set(chart)!=arcs or sum(len(row)for row in chart.values())!=size:
                raise ValueError('Invalid original Persona 3 Arcana chart.')
            for a,row in chart.items():
                if row.get(a)!=a or (field=='triangle' and set(row)!=arcs):
                    raise ValueError('Invalid original Persona 3 Arcana chart.')
                if any(b not in arcs or value not in arcs or chart[b].get(a)!=value for b,value in row.items()):
                    raise ValueError('Invalid original Persona 3 Arcana chart.')
        if self.rules['triangle']['Tower']['Sun']!='Moon':
            raise ValueError('Invalid original Persona 3 triangle chart source decision.')
        inheritance=self.rules.get('inheritance',{})
        if (set(inheritance)!=set(P3_INHERITANCE) or {row['inherits'] for row in entities}!=set(P3_INHERITANCE)
                or any(not isinstance(allowed,list) or set(allowed)!=P3_INHERITANCE[k] or len(set(allowed))!=len(allowed)
                       for k,allowed in inheritance.items())):
            raise ValueError('Invalid original Persona 3 inheritance chart.')
        if (len({(p['arcana'],p['level']) for p in entities})!=145
                or any(row.get('treasure') is not False or row.get('dlc') is not False or row.get('trait')
                       or row.get('bonus_traits') or type(row['level']) is not int or not 1<=row['level']<=99
                       or len(row['stats'])!=5 or any(type(x)is not int or not 1<=x<=99 for x in row['stats'])
                       or len(row['elems'])!=10 or not set(row['elems'])<={'-','wk','rs','nu','rp','ab'}
                       or any(type(level)is not int or not 0<=level<=99 for level in row['skills'].values())
                       for row in entities)):
            raise ValueError('Invalid original Persona 3 Persona data.')
        donor_names={n for p in entities for n in p['skills']}; skill_names={s['name'] for s in skills}
        if (len(skills)!=247 or sum(len(p['skills']) for p in entities)!=867 or donor_names!=skill_names
                or len(skill_names)!=len(skills) or any(s['element'] not in P3_SKILL_ELEMENTS
                    or type(s['transferable']) is not bool
                    or (s['element']=='special')!=(s['name']=='Trafuri')
                    or s['transferable'] is not (s['name']!='Trafuri') or s['unique']!=''
                    for s in skills)):
            raise ValueError('Invalid original Persona 3 ordinary skill data.')
        results={s['result'] for s in specials}
        if (len(specials)!=18 or len(results)!=18 or len(self.specials)!=18
                or results!={row['name'] for row in entities if row['special']}
                or sorted(len(s['ingredients']) for s in specials)!=[2]*2+[3]+[4]*8+[5]*4+[6]*3
                or self.specials.get(frozenset(('Lilim','Vetala','Incubus','Succubus','Lilith','Abaddon')))!='Beelzebub'
                or any(s['result'] in s['ingredients'] or len(s['ingredients'])!=len(set(s['ingredients']))
                       or not set(s['ingredients'])<=self.by_name.keys() for s in specials)):
            raise ValueError('Invalid original Persona 3 fixed recipes.')

    def _upward(self,arc,cutoff,a,b,c=-1,*,saturate=False):
        if arc<0:
            return -1
        rank=self._ranks[arc]
        for pos in range(self._up[arc][cutoff],len(rank)):
            result=rank[pos]
            if result not in (a,b,c):
                return result
        if saturate and rank:
            # In original mixed triangle overflow, the highest generic result
            # is supported, but not a lower fallback if highest is a material.
            # No operand can become its own ordinary fusion result.
            return _UNVERIFIED if rank[-1] in (a,b,c) else rank[-1]
        return -1

    def _pair(self,a,b):
        ra,rb=self._arcs[a],self._arcs[b]
        if a==b:return -1
        cutoff=(self._levels[a]+self._levels[b])//2+1
        if ra==rb:
            for pos in range(self._down[ra][cutoff],-1,-1):
                result=self._ranks[ra][pos]
                if result not in (a,b):return result
            return -1
        return self._upward(self._normal_chart[ra][rb],cutoff,a,b,saturate=True)

    def _lead(self,a,b,c):
        p=self._priority
        return a if p[a]>=p[b] and p[a]>=p[c] else (b if p[b]>=p[c] else c)

    def _triple(self,a,b,c,lead=None):
        if lead is None:lead=self._lead(a,b,c)
        x,y=(b,c) if lead==a else (a,c) if lead==b else (a,b)
        ra,rb,rc=self._arcs[x],self._arcs[y],self._arcs[lead]
        intermediate=self._normal_chart[ra][rb]
        if intermediate<0:return -1
        arc=self._triangle_chart[intermediate][rc]
        cutoff=(self._levels[a]+self._levels[b]+self._levels[c])//3+5
        return self._upward(arc,cutoff,a,b,c,saturate=not ra==rb==rc)

    def _recipe(self,result,code):
        parts=self._decode(code); names=tuple(self._names[i] for i in parts)
        kind='special' if code>=_FIXED else 'normal'
        condition=self._rows[result]['condition']
        if kind=='normal' and len(parts)==3:
            no=self._lead(*parts)
            condition=(f'Lead Persona: {self._names[no]} (current level; ties follow Arcana priority). '+condition).strip()
        return Recipe(self._names[result],names,kind,condition)

    def fuse(self,ingredients:tuple[str,...],level:int|None=None,*,current_levels:tuple[int,...]|None=None)->Recipe|None:
        if level is not None:
            raise ValueError('Current levels apply only to ordinary three-Persona fusion.')
        key=frozenset(ingredients)
        if len(key)!=len(ingredients) or not key<=self.by_name.keys():return None
        parts=tuple(self._ids[n] for n in ingredients)
        fixed=self._fixed_keys.get(frozenset(parts))
        if current_levels is not None:
            if fixed or len(parts)!=3 or len(current_levels)!=3:
                raise ValueError('Current levels apply only to ordinary three-Persona fusion.')
            if any(type(lv)is not int or not self._levels[i]<=lv<=99 for i,lv in zip(parts,current_levels)):
                raise ValueError('Current levels cannot be lower than base levels.')
        if fixed:
            result,_=fixed
            return Recipe(self._names[result],ingredients,'special',self._rows[result]['condition'])
        if len(parts)==2:
            result=self._pair(*parts)
            if result==_UNVERIFIED:raise ValueError('This fusion result is not yet verified.')
            return Recipe(self._names[result],ingredients,'normal',self._rows[result]['condition']) if result>=0 else None
        if len(parts)!=3:return None
        lead=(self._lead(*sorted(parts)) if current_levels is None else
              max(zip(parts,current_levels),key=lambda p:(p[1],-self._arcs[p[0]],-p[0]))[0])
        result=self._triple(*parts,lead=lead)
        if result==_UNVERIFIED:raise ValueError('This fusion result is not yet verified.')
        if result<0:return None
        condition=(f'Lead Persona: {self._names[lead]} (current level; ties follow Arcana priority). '+self._rows[result]['condition']).strip()
        return Recipe(self._names[result],ingredients,'normal',condition)
