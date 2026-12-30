"""Bounded, witness-first ordinary native-donor skill-route planner.

This never changes an edition's fusion or legacy persona-only optimizer. It
searches the edition's complete base-level reverse index lazily, then checks
selected recipes again at the actual planned ingredient levels. A returned
witness is a conditional plan, not a save-file inspection or a probability,
acquisition, unlock, level-bonus, or currency simulation. Search exhaustion,
level-variant omissions and conservative slot estimates are never an assertion
of impossibility. Cards, network, mutation, forecast and gallows are excluded.

Transfer limits: original P5 Omoteura fusion-persona-rule; Royal Omoteura
velvet-room-guillotine; Reload ATWiki pages/450 and aqiu combat data; Golden
Privespa gousei; PS2 original P4 ATWiki pages/115; original P3 ATWiki pages/63. See
data/skill_inheritance_reference.json. Exact edition-bound profile constants
come from the source audit; conservative distinct eligible counts in P3 and
P4 families use known retained skills and free innate slots. Random inheritance
in original PS2 P3/P4 is only eligible, not a promised roll.
"""
from dataclasses import dataclass
from heapq import nsmallest
from itertools import product
from time import monotonic
from typing import Literal

from .fusion import PlanMode, Recipe
from .skill_route_profile import skill_route_profile


MAX_SECONDS = 3.0
MAX_WORK = 250_000
MAX_DEPTH = 4
MAX_NODES = 128
MAX_CANDIDATES = 160
MAX_MEMO = 4096


@dataclass(frozen=True, slots=True)
class NativeSkill:
    skill: str
    learned_at: int


@dataclass(frozen=True, slots=True)
class SkillTransfer:
    skill: str
    from_id: int


@dataclass(frozen=True, slots=True)
class CapacityEvidence:
    basis: Literal['occupied_known', 'distinct_non_native_known', 'distinct_eligible_known']
    input_occupied_count: int
    counted_skills: int
    result_innate_count: int
    conservative: bool


@dataclass(slots=True)
class BuildNode:
    id: int
    persona: str
    origin: Literal['owned', 'acquire', 'fusion']
    level: int
    initial_skills: list[str]
    skills: list[str]
    native: list[NativeSkill]
    transfers: list[SkillTransfer]
    ingredients: list[int]
    recipe: Recipe | None
    capacity: int
    capacity_evidence: CapacityEvidence | None


@dataclass(slots=True)
class BuildRoute:
    status: Literal['found', 'incomplete', 'not_found', 'unsupported']
    reason: Literal['search_limit', 'scope_limited', 'skill_unavailable', 'no_route_in_model', 'native_capacity'] | None
    target: str
    wanted: list[str]
    mode: PlanMode
    final_id: int | None
    nodes: list[BuildNode]
    operations: int
    missing: list[str]
    randomized: bool
    basis: Literal['base_recipes_actual_levels'] = 'base_recipes_actual_levels'


@dataclass(frozen=True, slots=True)
class _Witness:
    persona: str
    origin: Literal['owned', 'acquire', 'fusion']
    required: int
    level: int
    initial: tuple[str, ...]
    held: tuple[str, ...]
    native: tuple[NativeSkill, ...]
    inherited: tuple[tuple[str, int], ...]  # child position, not occurrence ID yet
    children: tuple['_Witness', ...]
    recipe: Recipe | None
    capacity: int = 0
    evidence: CapacityEvidence | None = None
    size: int = 1


class _Limit(Exception):
    pass


def _capacity(edition, initial, allowed_transfer, children):
    """Only actual known held skills count, not the global eligibility list."""
    union = set().union(*(set(child.held) for child in children))
    eligible = union & allowed_transfer
    occupied = sum(len(child.held) for child in children)
    profile = skill_route_profile(edition)
    if profile is None:
        raise ValueError('This edition has no skill-route model.')
    if profile.count_basis == 'occupied_known':
        basis, counted, conservative = profile.count_basis, occupied, False
    else:
        basis, counted, conservative = 'distinct_eligible_known', len(eligible.difference(initial)), True
    cap = _transfer_limit(edition,counted,len(initial),len(eligible))
    return cap, CapacityEvidence(basis, occupied, counted, len(initial), conservative), eligible


def _transfer_limit(edition, counted, initial_count, eligible_count):
    profile = skill_route_profile(edition)
    if profile is None:
        raise ValueError('This edition has no skill-route model.')
    cap = max((value for threshold,value in profile.thresholds if counted>=threshold),default=0)
    return max(0,min(cap,8-initial_count,eligible_count))


def _actual_recipe(engine, edition, recipe, children):
    """A base-index recipe is merely a candidate until levels are rechecked."""
    parts = tuple(child.persona for child in children)
    if parts != recipe.ingredients:
        return None
    profile = skill_route_profile(edition)
    if profile is None:
        return None
    try:
        if profile.treasure_scalar and recipe.kind == 'treasure':
            base = next(child for child in children if not engine.by_name[child.persona]['treasure'])
            result = engine.fuse(parts, level=base.level)
        elif profile.current_triples and recipe.kind == 'normal' and len(parts) == 3:
            result = engine.fuse(parts, current_levels=tuple(child.level for child in children))
        else:
            result = engine.fuse(parts)
    except (ValueError, StopIteration):
        return None  # includes explicitly disputed chart cells
    return result if result and result.result == recipe.result and result.kind == recipe.kind else None


class _Search:
    def __init__(self, engine, edition, target, wanted, owned, mode):
        self.engine, self.edition, self.target = engine, edition, target
        self.profile = skill_route_profile(edition)
        self.wanted, self.owned, self.mode = tuple(wanted), set(owned), mode
        self.by_name = engine.by_name
        self.names = {name: 1 << i for i, name in enumerate(wanted)}
        self.deadline, self.work, self.memo = monotonic()+MAX_SECONDS, 0, {}
        self.native = {name: row['skills'] for name,row in self.by_name.items()}
        self.initial = {name: tuple(sorted(s for s,lv in native.items() if lv <= self.by_name[name]['level']))
                        for name,native in self.native.items()}
        self.levels = {name: row['level'] for name,row in self.by_name.items()}
        self.stats = {name: sum(row['stats']) for name,row in self.by_name.items()}
        self.native_mask = {name: self.mask(skills) for name,skills in self.native.items()}
        self.allowed_mask = {name: self.mask(skills) for name,skills in engine.allowed.items()}
        # Excluding all result native skills is conservative: later native
        # skills can be learned instead; allowed alone cannot establish that a
        # native-exclusive skill is transferable. Never invent filler donors.
        self.transferable = {name: set(skills).difference(self.native[name])
                             for name,skills in engine.allowed.items()}

    def tick(self):
        self.work += 1
        if self.work > MAX_WORK or (self.work & 63) == 0 and monotonic() >= self.deadline:
            raise _Limit

    def mask(self, skills):
        return sum(self.names.get(s, 0) for s in set(skills))

    def skills(self, mask):
        return tuple(skill for skill in self.wanted if self.names[skill] & mask)

    def train(self, node, level):
        """Retain required skills, choosing only actual native learned fillers.

        Pre-training starting skills and all selected inheritance are recorded;
        subsequent skill replacements are reflected by the final known held set.
        No forgotten skills are available to downstream fusions.
        """
        native = self.native[node.persona]
        required = set(self.skills(node.required))
        held = set(node.initial) | {skill for skill,_ in node.inherited}
        for skill, learned_at in sorted(native.items(), key=lambda x:(x[1],x[0])):
            if learned_at > level or skill in held:
                continue
            if len(held) == 8:
                if skill not in required:
                    continue
                discard = sorted(held-required)
                if not discard:
                    return None
                held.remove(discard[0])
            held.add(skill)
        if not required <= held or len(held)>8:
            return None
        learned = tuple(NativeSkill(skill,native[skill]) for skill in sorted(held&native.keys()))
        return _Witness(node.persona,node.origin,node.required,level,node.initial,tuple(sorted(held)),learned,
                        node.inherited,node.children,node.recipe,node.capacity,node.evidence,node.size)

    def min_level(self,name,mask):
        return max(self.levels[name], *(self.native[name][s] for s in self.skills(mask & self.native_mask[name])), 0)

    def leaf(self,name,mask):
        if mask & ~self.native_mask[name]:
            return None
        node = _Witness(name,'owned' if name in self.owned else 'acquire',mask,self.levels[name],
                        self.initial[name],(),(),(),(),None)
        return self.train(node,self.min_level(name,mask))

    def variants(self,node):
        yield node
        for level in sorted(set(self.native[node.persona].values())):
            if level > node.level:
                self.tick()
                if variant := self.train(node,level):
                    yield variant

    def combine(self,recipe,mask,children):
        self.tick()
        size = 1 + sum(child.size for child in children)
        if size > MAX_NODES:
            return None
        result = recipe.result
        want_transfer = set(self.skills(mask & ~self.native_mask[result]))
        initial = self.initial[result]
        # No arbitrary raising to change the outcome; consider only actual
        # native skill-learning levels. Exact same recipe must replay.
        variants = [tuple(self.variants(child)) for child in children]
        minimum = tuple(group[0] for group in variants)
        maximum = tuple(group[-1] for group in variants)
        # Every variant after minimum only adds retained optional native
        # skills until full: all required native skills have already been
        # learned and transfers remain fixed. Its known held set is therefore
        # a subset of the maximum-level variant. Capacity is monotone in these
        # held sets. If even that exact upper bound cannot carry the requested
        # skills, no intermediate level combination can do so.
        ceiling,_,possible = _capacity(self.edition,initial,self.transferable[result],maximum)
        if len(want_transfer)>ceiling or not want_transfer<=possible:
            return None
        def options():
            yield minimum
            if maximum == minimum:
                return
            if len(children) <= 3:
                # Small Cartesian product: try the least additional training
                # first, rather than automatically max-training every donor.
                rest = (parts for parts in product(*variants) if parts != minimum)
                for parts in sorted(rest, key=lambda ps:(sum(p.level-m.level for p,m in zip(ps,minimum)),
                                                          max(p.level-m.level for p,m in zip(ps,minimum)),
                                                          tuple(p.level for p in ps))):
                    yield parts
            else:
                # Fixed sets' arithmetic is level-independent. Additional
                # known native filler held skills only increase before slots
                # are full; advance the least-cost next learn level at a time.
                positions = [0]*len(variants)
                while True:
                    choices = [i for i,group in enumerate(variants) if positions[i]+1<len(group)]
                    if not choices:
                        break
                    i=min(choices,key=lambda j:(variants[j][positions[j]+1].level-variants[j][positions[j]].level,j))
                    positions[i]+=1
                    yield tuple(group[pos] for group,pos in zip(variants,positions))
        for parts in options():
            self.tick()
            actual = _actual_recipe(self.engine,self.edition,recipe,parts)
            if actual is None:
                continue
            cap,evidence,eligible = _capacity(self.edition,initial,self.transferable[result],parts)
            if len(want_transfer)>cap or not want_transfer<=eligible:
                continue
            # Select concrete known filler skills up to the conservative cap.
            # If the game offers additional slots, preserve the displayed ones;
            # unmodeled extra filler never counts toward later capacity.
            select = sorted(want_transfer) + sorted(eligible-want_transfer)[:cap-len(want_transfer)]
            inherited = tuple((s,next(i for i,child in enumerate(parts) if s in child.held)) for s in select)
            node = _Witness(result,'fusion',mask,self.levels[result],initial,(),(),inherited,parts,actual,
                            cap,evidence,size)
            if planned := self.train(node,self.min_level(result,mask)):
                return planned
        return None

    def candidates(self,name,transfer,depth,path):
        """Scan current target's complete index lazily; never page-prefix."""
        for i,recipe in enumerate(self.engine.recipes[name]):
            self.tick()
            potential, native, terminal = [],[],[]
            for child in recipe.ingredients:
                own = child in self.owned
                if child in path and not own:
                    break
                high = self.mode=='progression' and self.levels[child]>=self.levels[name]
                if high and not own:
                    break
                can_leaf = own or not self.by_name[child]['special']
                forced = child in path or high or depth==1
                if forced and not can_leaf:
                    break
                terminal.append(forced)
                native.append(self.native_mask[child] if can_leaf else 0)
                potential.append(native[-1] if forced else self.allowed_mask[child])
            else:
                possible = direct = 0
                for mask in potential:
                    possible |= mask
                for mask in native:
                    direct |= mask
                if transfer & ~possible:
                    continue
                if depth==1 and any(not (child in self.owned or not self.by_name[child]['special'])
                                    for child in recipe.ingredients):
                    continue
                if depth==1 and transfer:
                    # No recursive carrier is possible in this round. Even
                    # every future native skill (including those that cannot
                    # be held simultaneously) is an overestimate of native-
                    # only leaf capacity. Never use this bound in deeper rounds.
                    occupied = sum(min(8,len(self.native[c])) for c in recipe.ingredients)
                    eligible = set().union(*(self.native[c].keys() for c in recipe.ingredients)) & self.transferable[name]
                    counted = occupied if self.profile.count_basis == 'occupied_known' else min(occupied,len(eligible))
                    if transfer.bit_count()>_transfer_limit(self.edition,counted,len(self.initial[name]),len(eligible)):
                        continue
                missing = [c for c in recipe.ingredients if c not in self.owned]
                score = ((transfer & ~direct).bit_count(),sum(self.by_name[c]['special'] for c in missing),
                         len(missing),sum(self.levels[c] for c in missing) if self.mode=='progression' else 0,
                         sum(self.stats[c] for c in missing) if self.mode=='progression' else 0,i)
                yield score,recipe,tuple(potential),tuple(native),tuple(terminal)

    def assignments(self,transfer,potential,native,children):
        masks = [0]*len(children)
        choices = []
        for skill in self.skills(transfer):
            bit = self.names[skill]
            possible = [i for i,p in enumerate(potential) if p&bit]
            possible.sort(key=lambda i:(not bool(native[i]&bit),children[i] not in self.owned,
                                        self.levels[children[i]],i))
            choices.append((bit,possible))
        choices.sort(key=lambda x:(len(x[1]),x[0]))
        def walk(at):
            self.tick()
            if at==len(choices):
                yield tuple(masks)
                return
            bit,possible=choices[at]
            for i in possible:
                masks[i]|=bit
                yield from walk(at+1)
                masks[i]^=bit
        yield from walk(0)

    def search(self,name,mask,depth,path=frozenset(),root=False,forced=False):
        self.tick()
        key = name,mask,depth,path,root,forced
        if key in self.memo:
            return self.memo[key]
        result = self._search(name,mask,depth,path,root,forced)
        if len(self.memo)<MAX_MEMO:
            self.memo[key]=result
        return result

    def _search(self,name,mask,depth,path,root,forced):
        if mask & ~self.allowed_mask[name]:
            return None
        own = name in self.owned
        if (own or (not self.by_name[name]['special'] and name not in path
                   and (not root or not self.engine.recipes[name]))) and not mask & ~self.native_mask[name]:
            return self.leaf(name,mask)
        if depth==0 or forced or name in path:
            return None
        transfer = mask & ~self.native_mask[name]
        if transfer.bit_count()>8-len(self.initial[name]):
            return None
        path = path|{name}
        candidates = self.candidates(name,transfer,depth,path)
        # Depth-one considers every eligible candidate; deeper rounds use a
        # bounded priority frontier. Exhaustion is always 'incomplete', not
        # 'impossible'. No full million-recipe graph is materialized.
        if depth>1:
            candidates = nsmallest(MAX_CANDIDATES,candidates,key=lambda x:x[0])
        elif self.owned:
            # Rank this target's eligible direct routes (not the whole graph)
            # so known owned native copies come before missing donors.
            candidates = sorted(candidates,key=lambda x:x[0])
        for _,recipe,potential,native,terminal in candidates:
            self.tick()
            for assignment in self.assignments(transfer,potential,native,recipe.ingredients):
                children=[]
                for child,needed,end in zip(recipe.ingredients,assignment,terminal):
                    child_plan=self.search(child,needed,depth-1,path,forced=end)
                    if child_plan is None:
                        break
                    children.append(child_plan)
                else:
                    if node:=self.combine(recipe,mask,tuple(children)):
                        return node
        return None


def plan_build(engine, edition, target, wanted, owned, *, mode: PlanMode='progression') -> BuildRoute:
    """Bounded verified witness over one published adapter's own recipe index.

    The inventory is species-only: each owned leaf is a separate conditional
    fresh/native copy, not an assertion about retained skills in a save. Missing
    leaves are required donors to acquire, not proof of actual availability.
    No consumed occurrence is reused; each result can be used once. Strict
    progression requires non-owned actual child occurrences below parent base
    level, which is a policy, not a game rule. All results are replay-checked.
    """
    profile = skill_route_profile(edition)
    if profile is None:
        raise ValueError('This edition has no skill-route model.')
    if mode not in ('classic','progression'):
        raise ValueError('Unknown planning mode.')
    if not {target,*owned}<=engine.by_name.keys():
        raise ValueError('Unknown Persona in this edition.')
    wanted = list(wanted)
    if not 1<=len(wanted)<=8 or len(set(wanted))!=len(wanted):
        raise ValueError('Choose one to eight distinct skills.')
    def empty(status,reason):
        return BuildRoute(status,reason,target,wanted,mode,None,[],0,[],profile.randomized)
    if not set(wanted)<=set(engine.allowed[target]):
        return empty('unsupported','skill_unavailable')
    search = _Search(engine,edition,target,wanted,owned,mode)
    mask=(1<<len(wanted))-1
    if mask & ~search.mask(s for skills in search.native.values() for s in skills):
        return empty('not_found','no_route_in_model')
    inherited_count=(mask & ~search.native_mask[target]).bit_count()
    # All modeled final fusions must retain mandatory initial skills until
    # inheritance is selected. Later training can replace them, but cannot
    # create any non-native skill. Also, a target without fixed recipes in
    # P5/R and Reload can only be made by a dyad (verified max four slots).
    if inherited_count>8-len(search.initial[target]) or (
        profile.ordinary_dyad_cap is not None and inherited_count>profile.ordinary_dyad_cap
        and target not in engine.specials.values()
    ):
        return empty('not_found','native_capacity')
    try:
        witness = None
        for depth in range(MAX_DEPTH+1):
            witness=search.search(target,mask,depth,root=True)
            if witness is not None:
                break
        if witness is None:
            return empty('incomplete','scope_limited')
    except _Limit:
        return empty('incomplete','search_limit')
    nodes=[]
    missing=[]
    def expand(node):
        ids=[expand(child) for child in node.children]
        identifier=len(nodes)+1
        if node.origin=='acquire':
            missing.append(node.persona)
        nodes.append(BuildNode(identifier,node.persona,node.origin,node.level,list(node.initial),list(node.held),
                               list(node.native),[SkillTransfer(skill,ids[i]) for skill,i in node.inherited],
                               ids,node.recipe,node.capacity,node.evidence))
        return identifier
    final=expand(witness)
    return BuildRoute('found',None,target,wanted,mode,final,nodes,sum(n.origin=='fusion' for n in nodes),
                      missing,profile.randomized)
