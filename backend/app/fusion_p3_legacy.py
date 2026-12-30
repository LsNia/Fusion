"""Persona 3 FES (The Journey) and Persona 3 Portable, edition-separated.

Both use their own checked roster, normal/triangle charts and fixed recipes.
Shared arithmetic below is limited to mechanics independently documented for
these two editions; it does not delegate to original P3, Reload or P4.

FES:
* https://w.atwiki.jp/wiki10_persona3/pages/373.html (formula/current level).
* https://game.daihouko.com/persona/3fes/53.html (normal chart and recipe guide).
* https://gamefaqs.gamespot.com/ps2/937269-shin-megami-tensei-persona-3-fes/faqs/52999
  (lead ordering and directional chart conflict).
Portable:
* https://game.daihouko.com/persona/3p/53.html (own chart/recipes).
* https://gamefaqs.gamespot.com/psp/971508-shin-megami-tensei-persona-3-portable/faqs/60516
* https://kamigame.jp/p3p/page/251378873298593509.html (ordinary triangle lead).
See edition data README/reference records for source comparisons and conflicts.

The two lower CURRENT-level materials determine the normal-chart intermediate;
the highest CURRENT level selects the leader (earlier Arcana wins a tie).
The required level is floor(BASE average)+1 for a pair or +5 for a triangle.
Pair same-Arcana descends inclusively; ordinary mixed pairs/triangles ascend,
then saturate at the highest generic result when independently supported.
Exclude every material, and never calculate a fixed-only result arithmetically.
Orpheus Telos alone is allowed in both ordinary triangle and exact six-way
result pools, under the explicitly assumed all-social-links unlock.
Mixed triangle with a top-rank ingredient and no ascending nonoperand result
is unverified, not a made-up lower-rank result. The three disputed unordered
triangle-chart cells are withheld in both directions. All-same triangles
ascend without saturation. Reverse/planning contain only verified base-level
results; current-level alternatives are direct calculation only.

Inheritance is randomized potential eligibility, not a guaranteed roll.
Only native ordinary skill donors are modeled; no fusion spells, cards,
weapons, accidents, mutation, alternate campaign or actual-save unlock checks.
"""
from bisect import bisect_left, bisect_right

from .fusion import Recipe
from .fusion_compact import CompactFusionIndex, _FIXED, _pair_code, _triple_code

ARCANA_ORDER = (
    'Fool', 'Magician', 'Priestess', 'Empress', 'Emperor', 'Hierophant',
    'Lovers', 'Chariot', 'Justice', 'Hermit', 'Fortune', 'Strength',
    'Hanged', 'Death', 'Temperance', 'Devil', 'Tower', 'Star', 'Moon',
    'Sun', 'Judgement', 'Aeon',
)
_AFFINITIES = ('slash','strike','pierce','fire','ice','electric','wind','light','dark','almighty')
_SKILL_ELEMENTS = frozenset((*_AFFINITIES,'ailment','healing','support','passive','special'))
# Original FES and Portable each corroborated the normalized nonzero masks
# and Recovery/Dark exclusion; do not infer missing special-school ratios.
_INHERITANCE_WORDS = {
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
    'recovery': 'fire ice electric wind light almighty ailment healing support passive',
    'all': 'slash strike pierce fire ice electric wind light dark almighty ailment healing support passive',
}
_INHERITANCE = {k:frozenset(v.split()) for k,v in _INHERITANCE_WORDS.items()}
_UNVERIFIED_TRIANGLE = [['Emperor','Fool'],['Fool','Justice'],['Fool','Temperance']]
_TELOS = 'Orpheus Telos'
_TELOS_PARTS = frozenset(('Thanatos','Chi You','Helel','Asura','Messiah','Metatron'))
_UNVERIFIED = -2


class _JourneyPortableFusion(CompactFusionIndex):
    """Common verified formula; concrete variants each require exact own data."""
    edition: str
    label: str
    entity_count: int
    skill_count: int
    link_count: int
    nontransferable: frozenset[str]

    def __init__(self,entities:list[dict],skills:list[dict],specials:list[dict],rules:dict):
        self.by_name={row['name']:row for row in entities}
        self.rules=rules
        self.specials={frozenset(row['ingredients']):row['result'] for row in specials}
        self._validate(entities,skills,specials)
        self._names=tuple(sorted(self.by_name))
        self._ids={n:i for i,n in enumerate(self._names)}
        self._rows=tuple(self.by_name[n] for n in self._names)
        self._levels=tuple(row['level'] for row in self._rows)
        self._stats=tuple(sum(row['stats']) for row in self._rows)
        arcids={arc:i for i,arc in enumerate(ARCANA_ORDER)}
        self._arcs=tuple(arcids[row['arcana']] for row in self._rows)
        self._normal_chart=tuple(tuple(arcids.get(rules['arcana'][a].get(b),-1)
                                  for b in ARCANA_ORDER) for a in ARCANA_ORDER)
        uncertain={frozenset(pair) for pair in rules['unverified_triangle']}
        self._triangle_chart=tuple(tuple(_UNVERIFIED if frozenset((a,b)) in uncertain
                                    else arcids[rules['triangle'][a][b]]
                                    for b in ARCANA_ORDER) for a in ARCANA_ORDER)
        def ranks(triangle):
            return tuple(tuple(sorted((i for i,row in enumerate(self._rows)
                if self._arcs[i]==arc and (not row['special'] or
                    (triangle and row['name'] in rules['ordinary_specials']))),
                key=self._levels.__getitem__)) for arc in range(len(ARCANA_ORDER)))
        self._ranks=ranks(False)
        self._triangle_ranks=ranks(True)
        def up_table(rank_sets):
            return tuple(tuple(bisect_left(tuple(self._levels[i] for i in rank),q)
                               for q in range(105))for rank in rank_sets)
        self._up=up_table(self._ranks)
        self._triangle_up=up_table(self._triangle_ranks)
        self._down=tuple(tuple(bisect_right(tuple(self._levels[i] for i in rank),q)-1
                         for q in range(105))for rank in self._ranks)
        self._priority=tuple((lv,-arc) for lv,arc in zip(self._levels,self._arcs))
        self._fixed=tuple((self._ids[row['result']],tuple(self._ids[n] for n in row['ingredients']))
                          for row in specials)
        self._fixed_keys={frozenset(parts):(result,_FIXED|i) for i,(result,parts) in enumerate(self._fixed)}
        self._fixed_pairs={_pair_code(*sorted(parts)):result for result,parts in self._fixed if len(parts)==2}
        self._fixed_triples={_triple_code(*sorted(parts)):result for result,parts in self._fixed if len(parts)==3}
        donor_names={s for row in entities for s in row['skills']}
        transferable=[s for s in skills if s['name'] in donor_names and s['transferable'] and not s['unique']]
        self.allowed={row['name']:sorted({*row['skills'],*(s['name'] for s in transferable
                          if s['element'] in _INHERITANCE[row['inherits']])},key=str.casefold)
                          for row in entities}
        self._build_index()

    def _validate(self,entities,skills,specials):
        arcs=set(ARCANA_ORDER); meta=self.rules.get('metadata',{})
        if (len(entities)!=self.entity_count or len(self.by_name)!=self.entity_count
                or {p['arcana'] for p in entities}!=arcs
                or self.rules.get('arcana_order')!=list(ARCANA_ORDER)
                or self.rules.get('treasure')!={}
                or self.rules.get('ordinary_specials')!=[_TELOS]
                or self.rules.get('unverified_triangle')!=_UNVERIFIED_TRIANGLE
                or self.rules.get('unverified_boundaries')!=['mixed_triangle_top_operand']
                or meta.get('source_id')!=self.edition+'-metadata'
                or meta.get('default_persona')!='Orpheus' or meta.get('max_ingredients')!=6
                or meta.get('inheritance_scope')!='ordinary_native_donor'
                or meta.get('affinity_elements')!=list(_AFFINITIES)):
            raise ValueError(f'{self.label} requires its own edition data.')
        for field,size in (('arcana',388),('triangle',484)):
            chart=self.rules.get(field,{})
            if set(chart)!=arcs or sum(len(row)for row in chart.values())!=size:
                raise ValueError(f'Invalid {self.label} Arcana chart.')
            for a,row in chart.items():
                if row.get(a)!=a or (field=='triangle' and set(row)!=arcs):
                    raise ValueError(f'Invalid {self.label} Arcana chart.')
                if any(b not in arcs or value not in arcs or chart[b].get(a)!=value for b,value in row.items()):
                    raise ValueError(f'Invalid {self.label} Arcana chart.')
        selected = {('Chariot','Hierophant'):'Sun',('Magician','Star'):'Empress',
                    ('Empress','Judgement'):'Devil'}
        if any(self.rules['triangle'][a][b]!=v for (a,b),v in selected.items()):
            raise ValueError(f'Invalid {self.label} triangle source decision.')
        inheritance=self.rules.get('inheritance',{})
        if (set(inheritance)!=set(_INHERITANCE) or {row['inherits'] for row in entities}!=set(_INHERITANCE)
                or any(not isinstance(allowed,list) or set(allowed)!=_INHERITANCE[k] or
                       len(set(allowed))!=len(allowed) for k,allowed in inheritance.items())):
            raise ValueError(f'Invalid {self.label} inheritance chart.')
        if (len({(p['arcana'],p['level']) for p in entities})!=self.entity_count
                or any(row.get('treasure') is not False or row.get('dlc') is not False or row.get('trait')
                       or row.get('bonus_traits') or type(row['level']) is not int or not 1<=row['level']<=99
                       or len(row['stats'])!=5 or any(type(x)is not int or not 1<=x<=99 for x in row['stats'])
                       or len(row['elems'])!=10 or not set(row['elems'])<={'-','wk','rs','nu','rp','ab'}
                       or any(type(level)is not int or not 0<=level<=99 for level in row['skills'].values())
                       for row in entities)):
            raise ValueError(f'Invalid {self.label} Persona data.')
        telos=self.by_name.get(_TELOS,{})
        if telos.get('arcana')!='Fool' or telos.get('level')!=90 or telos.get('special') is not True:
            raise ValueError(f'Invalid {self.label} Orpheus Telos.')
        donor_names={n for p in entities for n in p['skills']}; skill_names={s['name'] for s in skills}
        if (len(skills)!=self.skill_count or sum(len(p['skills']) for p in entities)!=self.link_count
                or donor_names!=skill_names or len(skill_names)!=len(skills)
                or any(s['element'] not in _SKILL_ELEMENTS or type(s['transferable']) is not bool
                    or (s['element']=='special')!=(s['name']=='Trafuri')
                    or s['transferable'] is not (s['name'] not in self.nontransferable)
                    or (s['transferable'] and s['unique'])
                    for s in skills)):
            raise ValueError(f'Invalid {self.label} ordinary skill data.')
        results={s['result'] for s in specials}
        if (len(specials)!=21 or len(results)!=21 or len(self.specials)!=21
                or results!={row['name'] for row in entities if row['special']}
                or sorted(len(s['ingredients']) for s in specials)!=[2]*2+[3]+[4]*8+[5]*5+[6]*5
                or self.specials.get(_TELOS_PARTS)!=_TELOS
                or self.specials.get(frozenset(('Pazuzu','Baal Zebul','Incubus','Succubus','Lilith','Abaddon')))!='Beelzebub'
                or any(s['result'] in s['ingredients'] or len(s['ingredients'])!=len(set(s['ingredients']))
                       or not set(s['ingredients'])<=self.by_name.keys() for s in specials)):
            raise ValueError(f'Invalid {self.label} fixed recipes.')

    @staticmethod
    def _upward(ranks,up,arc,cutoff,a,b,c=-1,*,saturate=False):
        if arc<0:
            return arc
        rank=ranks[arc]
        for pos in range(up[arc][cutoff],len(rank)):
            result=rank[pos]
            if result not in (a,b,c):
                return result
        if saturate and rank:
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
        return self._upward(self._ranks,self._up,self._normal_chart[ra][rb],cutoff,a,b,saturate=True)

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
        return self._upward(self._triangle_ranks,self._triangle_up,arc,cutoff,a,b,c,saturate=not ra==rb==rc)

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
        elif len(parts)==3:
            lead=(self._lead(*sorted(parts)) if current_levels is None else
                  max(zip(parts,current_levels),key=lambda p:(p[1],-self._arcs[p[0]],-p[0]))[0])
            result=self._triple(*parts,lead=lead)
        else:return None
        if result==_UNVERIFIED:raise ValueError('This fusion result is not yet verified.')
        if result<0:return None
        condition=self._rows[result]['condition']
        if len(parts)==3:
            condition=(f'Lead Persona: {self._names[lead]} (current level; ties follow Arcana priority). '+condition).strip()
        return Recipe(self._names[result],ingredients,'normal',condition)


class Persona3FesFusion(_JourneyPortableFusion):
    """Original FES expanded main campaign, not its separate Answer campaign."""
    edition='p3-fes'
    label='Persona 3 FES Journey'
    entity_count=169
    skill_count=255
    link_count=1022
    nontransferable=frozenset(('Maralagidyne','Vorpal Blade','Weary Thrust','Trafuri'))


class Persona3PortableFusion(_JourneyPortableFusion):
    """Persona 3 Portable PSP/faithful remaster; route unlocks assumed."""
    edition='p3p'
    label='Persona 3 Portable'
    entity_count=173
    skill_count=251
    link_count=1050
    nontransferable=frozenset(('Black Viper','Die for Me!',"Heaven's Blade",'Magic Skill Up',
                              'Maralagidyne','Weapons Master','Weary Thrust','Trafuri'))

