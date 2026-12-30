"""Persona 5 Strikers fixed result-menu fusion, not a Persona 5 formula.

Every modeled witness names its result, exact distinct ingredients and the
minimum CURRENT level of each ingredient. A material set can be listed under
more than one result: raising a Persona never chooses a unique result for the
player. Unknown combinations and uncertain alternatives are not synthesized.

Sources include the Japanese original GameWith fixed fusion table, the
independently documented Persona 5 Strikers GameFAQs persona database and
results/ingredient screenshots, and a pinned Strikers-only reference. The
calculator checks input identity/explicit level minima only. Joker level,
unlock, story, stock, actual capture, Yen, PP, stats accumulation, fusion
accidents, skill inheritance and skill cards are not simulated.

The separate cascade traverses only verified fixed recipes. It records
training from base as an advisory number of levels, never a PP cost; actual
owned current levels are optional and only those can produce exact deficits.
Source-backed wild/starter acquisition leaves are conditional, not guarantees.
Strict progression requires every unowned ingredient's mandatory minimum
level to be lower than its parent's base level. Classic permits documented
high-level inputs. Both plans maintain independent occurrences and no cycles.
"""
from collections import defaultdict
from copy import deepcopy
from heapq import heappop, heappush
from types import MappingProxyType
from typing import Literal, TypedDict


class StrikersIngredient(TypedDict):
    name: str
    min_level: int


class StrikersRecipe(TypedDict):
    result: str
    ingredients: list[StrikersIngredient]
    condition: str | None
    source_id: str


class StrikersRequirements(TypedDict):
    target: str
    recipes: list[StrikersRecipe]
    basis: Literal['verified_fixed_recipes']


class StrikersLevelCheck(TypedDict):
    name: str
    min_level: int
    current_level: int | None
    missing_levels: int | None


class StrikersMatch(TypedDict):
    recipe: StrikersRecipe
    level_status: Literal['met','missing','unknown']
    checks: list[StrikersLevelCheck]


class StrikersMatchResult(TypedDict):
    status: Literal['matches','no_verified_recipe']
    recipes: list[StrikersMatch]
    basis: Literal['verified_fixed_recipes']


class StrikersOwned(TypedDict):
    name: str
    current_level: int | None


class StrikersPlanNode(TypedDict):
    id: int
    persona: str
    origin: Literal['owned','acquire','fusion']
    base_level: int
    required_level: int
    current_level: int | None
    training_from_base: int
    training_levels: int | None
    ingredients: list[int]
    recipe: StrikersRecipe | None
    area: str | None


class StrikersPlan(TypedDict):
    target: str
    mode: Literal['classic','progression']
    status: Literal['found','already_owned','no_verified_route','incomplete']
    reason: Literal['progression_restricted','source_limited','search_limit'] | None
    nodes: list[StrikersPlanNode]
    root_id: int | None
    missing: list[int]
    operations: int
    basis: Literal['verified_fixed_recipes']


_BASIS='verified_fixed_recipes'
_MODES=('classic','progression')
_ARCANA=frozenset((
    'Fool','Magician','Priestess','Empress','Emperor','Hierophant','Lovers',
    'Chariot','Justice','Hermit','Fortune','Strength','Hanged','Death',
    'Temperance','Devil','Tower','Star','Moon','Sun','Judgement',
))
_RULE_KEYS={'metadata','strikers_recipes','strikers_acquisitions'}


def _text(x):
    return isinstance(x,str) and bool(x.strip())


def _source_id(x):
    return _text(x) and x.startswith('p5s-')


class StrikersFusion:
    """One exact-edition, immutable fixed recipe index."""

    edition='p5s'

    def __init__(self,entities:list[dict],skills:list[dict],specials:list[dict],rules:dict):
        self.by_name={row['name']:row for row in entities}
        meta=rules.get('metadata')
        if (set(rules) not in (_RULE_KEYS,_RULE_KEYS|{'source_id'})
                or not isinstance(meta,dict) or specials!=[]
                or meta.get('mechanics')!='strikers_fusion'
                or meta.get('source_id')!='p5s-metadata'
                or meta.get('learned_skill_basis')!='level'
                or meta.get('default_persona')!='Arsene'
                or type(meta.get('max_ingredients'))is not int or meta['max_ingredients']!=0
                or type(meta.get('strikers_max_ingredients'))is not int or meta['strikers_max_ingredients']!=5
                or len(entities)!=67 or len(self.by_name)!=67
                or {r['arcana'] for r in entities}!=_ARCANA
                or any(type(r['level'])is not int or not 1<=r['level']<=99
                       or r.get('treasure') is not False for r in entities)):
            raise ValueError('Persona 5 Strikers requires its own fixed recipe data.')
        raw=rules.get('strikers_recipes')
        if not isinstance(raw,dict) or raw.keys()!=self.by_name.keys():
            raise ValueError('Invalid Strikers fixed recipe catalogue.')
        recipes={name:[] for name in self.by_name}
        variants=defaultdict(list)
        consumers=defaultdict(list)
        for target,rows in raw.items():
            if not isinstance(rows,list):
                raise ValueError('Invalid Strikers recipe rows.')
            seen=set()
            condition=self.by_name[target].get('condition') or None
            if condition is not None and not _text(condition):
                raise ValueError('Invalid Strikers result condition.')
            for row in rows:
                if (not isinstance(row,dict) or row.keys()!={'ingredients','source_id'}
                        or not _source_id(row['source_id'])
                        or not isinstance(row['ingredients'],list)
                        or not 2<=len(row['ingredients'])<=5):
                    raise ValueError('Invalid Strikers fixed recipe.')
                names=[]
                for ing in row['ingredients']:
                    if (not isinstance(ing,dict) or ing.keys()!={'name','min_level'}
                            or not _text(ing['name']) or ing['name'] not in self.by_name
                            or ing['name']==target or ing['name'] in names
                            or type(ing['min_level'])is not int
                            or not self.by_name[ing['name']]['level']<=ing['min_level']<=99):
                        raise ValueError('Invalid Strikers ingredient level requirement.')
                    names.append(ing['name'])
                key=frozenset(names)
                # Same species set may have *different* intended results,
                # but contradictory minima for one target are not accepted.
                if key in seen:
                    raise ValueError('Duplicate Strikers result recipe.')
                seen.add(key)
                recipe={'result':target,'ingredients':deepcopy(row['ingredients']),
                        'condition':condition,'source_id':row['source_id']}
                recipes[target].append(recipe)
        def recipe_rank(row):
            return (max(i['min_level'] for i in row['ingredients']),
                    sum(i['min_level'] for i in row['ingredients']),
                    len(row['ingredients']),
                    tuple(sorted((i['name'],i['min_level']) for i in row['ingredients'])),
                    row['result'])
        for target in sorted(recipes):
            recipes[target].sort(key=recipe_rank)
            for row in recipes[target]:
                key=frozenset(i['name'] for i in row['ingredients'])
                variants[key].append(row)
                for name in sorted(key):
                    consumers[name].append(row)
        self._recipes={k:tuple(v) for k,v in recipes.items()}
        self._variants={k:tuple(sorted(v,key=recipe_rank)) for k,v in variants.items()}
        self._consumers={k:tuple(sorted(v,key=recipe_rank)) for k,v in consumers.items()}

        raw_acquire=rules.get('strikers_acquisitions')
        if not isinstance(raw_acquire,dict) or not raw_acquire.keys()<=self.by_name.keys():
            raise ValueError('Invalid Strikers acquisition sources.')
        acquisitions={}
        for name,row in raw_acquire.items():
            if (not isinstance(row,dict) or row.keys()!={'area','source_id'}
                    or not _text(row['area']) or not _source_id(row['source_id'])):
                raise ValueError('Invalid Strikers acquisition source.')
            acquisitions[name]=deepcopy(row)
        if 'Arsene' not in acquisitions:
            raise ValueError('Missing Strikers initial Persona source.')
        self._acquisitions=acquisitions
        self.acquisitions=MappingProxyType({name:MappingProxyType(row) for name,row in acquisitions.items()})

    def _target(self,target):
        if not isinstance(target,str) or target not in self.by_name:
            raise ValueError('Unknown Persona in this edition.')

    def requirements(self,target:str)->StrikersRequirements:
        self._target(target)
        return {'target':target,'recipes':deepcopy(list(self._recipes[target])),
                'basis':_BASIS}

    def _current_level(self,name,level):
        if level is not None and (
                type(level)is not int or not self.by_name[name]['level']<=level<=99):
            raise ValueError('Current levels cannot be lower than base levels or exceed 99.')

    def match(self,ingredients:tuple[str,...],
              current_levels:tuple[int|None,...]|None=None,
              target:str|None=None)->StrikersMatchResult:
        if target is not None:
            self._target(target)
        if (not isinstance(ingredients,(tuple,list)) or not 2<=len(ingredients)<=5
                or any(not isinstance(n,str) or n not in self.by_name for n in ingredients)):
            raise ValueError('Unknown or invalid Strikers ingredients.')
        if len(set(ingredients))!=len(ingredients):
            raise ValueError('Strikers ingredients must be distinct.')
        if current_levels is None:
            current_levels=(None,)*len(ingredients)
        if (not isinstance(current_levels,(tuple,list))
                or len(current_levels)!=len(ingredients)):
            raise ValueError('Current levels must align with ingredients.')
        levels=dict(zip(ingredients,current_levels))
        for name,lv in levels.items():
            self._current_level(name,lv)
        matches=[]
        for row in self._variants.get(frozenset(ingredients),()):
            if target is not None and row['result']!=target:
                continue
            checks=[]
            for ing in row['ingredients']:
                actual=levels[ing['name']]
                checks.append({'name':ing['name'],'min_level':ing['min_level'],
                               'current_level':actual,
                               'missing_levels':None if actual is None else max(0,ing['min_level']-actual)})
            status=('missing' if any((c['missing_levels'] or 0)>0 for c in checks)
                    else 'unknown' if any(c['current_level'] is None for c in checks)
                    else 'met')
            matches.append({'recipe':deepcopy(row),'level_status':status,'checks':checks})
        return {'status':'matches' if matches else 'no_verified_recipe',
                'recipes':matches,'basis':_BASIS}

    def _validate_owned(self,owned):
        if not isinstance(owned,dict) or len(owned)>len(self.by_name):
            raise ValueError('Invalid Strikers owned Personas.')
        levels={}
        for name,lv in owned.items():
            if not isinstance(name,str) or name not in self.by_name:
                raise ValueError('Invalid Strikers owned Persona.')
            self._current_level(name,lv)
            levels[name]=lv
        return levels

    def _solve(self,target,owned,mode):
        """Finite additive-cost hypergraph over species, not current levels.

        Fusing a species always creates its base record; training required
        by the consuming recipe is an edge cost independent of the recipe
        that produced it. All edge costs are nonnegative and each operation
        adds one, so a parent lexicographic cost strictly exceeds each child.
        Settling least cost first cannot choose a cyclic dependency. An
        acquired external input costs one missing occurrence. Source-based
        availability is conditional; actual battle availability isn't modeled.
        """
        queue=[];best={};via={};settled=set()
        def relax(name,price,recipe,origin):
            if name not in settled and (name not in best or price<best[name]):
                best[name]=price
                via[name]=(recipe,origin)
                heappush(queue,(price,name))
        for name in sorted(self.by_name):
            if name in owned:
                relax(name,(0,0,0,0,0),None,'owned')
            elif name!=target and name in self._acquisitions:
                row=self.by_name[name]
                relax(name,(1,0,row['level'],sum(row['stats']),0),None,'acquire')
        while queue:
            _,name=heappop(queue)
            if name in settled:
                continue
            settled.add(name)
            if name==target:
                return via
            for recipe in self._consumers.get(name,()):
                result=recipe['result']
                ing=recipe['ingredients']
                if result in settled or not all(i['name'] in settled for i in ing):
                    continue
                if mode=='progression' and any(
                    i['name'] not in owned and i['min_level']>=self.by_name[result]['level']
                    for i in ing
                ):
                    continue
                prices=[best[i['name']] for i in ing]
                train=sum(max(0,i['min_level']-(
                    owned.get(i['name']) if owned.get(i['name']) is not None
                    else self.by_name[i['name']]['level']
                )) for i in ing)
                relax(result,(
                    sum(p[0] for p in prices),
                    sum(p[1] for p in prices)+train,
                    sum(p[2] for p in prices),
                    sum(p[3] for p in prices),
                    sum(p[4] for p in prices)+1,
                ),recipe,'fusion')
        return None

    def plan(self,target:str,owned:dict[str,int|None],
             mode:Literal['classic','progression']='progression')->StrikersPlan:
        self._target(target)
        if mode not in _MODES:
            raise ValueError('Unknown planning mode.')
        levels=self._validate_owned(owned)
        nodes=[];missing=[];ops=0
        result={'target':target,'mode':mode,'status':'no_verified_route',
                'reason':'source_limited','nodes':nodes,'root_id':None,
                'missing':missing,'operations':0,'basis':_BASIS}
        if target in levels:
            via={target:(None,'owned')}
            result['status']='already_owned'
        else:
            via=self._solve(target,levels,mode)
            if via is None:
                if mode=='progression' and self._solve(target,levels,'classic') is not None:
                    result['reason']='progression_restricted'
                return result
            result['status']='found'
        result['reason']=None
        class ExpansionLimit(Exception):
            pass

        def emit(name,required,lineage):
            nonlocal ops
            if len(nodes)>=1024:
                raise ExpansionLimit
            if name in lineage:
                # The proven settled-state ordering prevents this. A guard
                # is retained at the output boundary; never return a cycle.
                raise ValueError('Cyclic Strikers recipe witness.')
            base=self.by_name[name]['level']
            recipe,origin=via[name]
            actual=levels.get(name) if origin=='owned' else None
            children=[]
            if recipe is not None:
                children=[emit(i['name'],i['min_level'],lineage|{name})
                          for i in recipe['ingredients']]
                ops+=1
            if len(nodes)>=1024:
                raise ExpansionLimit
            id_=len(nodes)+1
            nodes.append({'id':id_,'persona':name,'origin':origin,
                          'base_level':base,'required_level':required,
                          'current_level':actual,'training_from_base':max(0,required-base),
                          'training_levels':None if actual is None else max(0,required-actual),
                          'ingredients':children,'recipe':deepcopy(recipe),
                          'area':self._acquisitions[name]['area'] if origin=='acquire' else None})
            if origin=='acquire':
                missing.append(id_)
            return id_
        try:
            result['root_id']=emit(target,self.by_name[target]['level'],frozenset())
        except ExpansionLimit:
            # No partial or unvalidated witness is returned at the bound.
            result.update(status='incomplete',reason='search_limit',nodes=[],
                          missing=[],root_id=None,operations=0)
            return result
        result['operations']=ops
        return result
