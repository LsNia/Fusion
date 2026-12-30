"""Bounded original V skill-aware recipe search with explicit material instances.
A selected route is validated by replay, never presented as global impossibility.
"""
from collections import defaultdict, Counter
from dataclasses import dataclass
from time import monotonic

@dataclass(frozen=True)
class Node:
    name:str
    level:int
    skills:tuple
    action:str
    children:tuple=()
    recipe_mode:str='ordinary'
    selected:tuple=()


def plan_build(engine,target,skills,state,owned,mode='progression'):
    state=engine.validate_state(state)
    wanted=frozenset(skills)
    if target not in engine.by_name or not wanted<=engine.skills.keys() or len(wanted)!=len(skills) or mode not in ('classic','progression'):
        raise ValueError('Unknown build target, skill or policy.')
    slots=state.get('skill_slots')
    if slots is None:return dict(status='incomplete',result=target,skills=skills,steps=[],missing=list(skills),conditions=['Confirm actual demon skill slots (4–8).'])
    if len(wanted)>slots:return dict(status='incomplete',result=target,skills=skills,steps=[],missing=list(skills),conditions=['Requested skills exceed available slots.'])
    if state.get('unforgotten_memories'):return dict(status='incomplete',result=target,skills=skills,steps=[],missing=list(skills),conditions=['Unforgotten Memories may change initial fusion level and learned skills; exact post-fusion levels are not certified.'])
    violation=state.get('inheritance_violation',False)
    by_owned=defaultdict(list)
    for d in owned:
        n,l,actual=engine._donor(d,state)
        if d.get('skills') is not None and d.get('level') is not None:
            by_owned[n].append(Node(n,l,tuple(actual),'owned'))
    # Native unique skills may be learned on their own species, not transferred.
    if any(s not in engine.transferable and s not in engine.by_name[target]['skills'] for s in wanted):
        return dict(status='incomplete',result=target,skills=skills,steps=[],missing=sorted(s for s in wanted if s not in engine.transferable and s not in engine.by_name[target]['skills']),conditions=['Exclusive skills cannot be selected in deterministic original V fusion.'])
    start=monotonic(); budget=6000; visited=0; exhausted=False
    def initial(n):
        row=engine.by_name[n];return tuple(s for s in row['smt5']['native_order'] if row['skills'][s]==0)
    def train(node,need):
        row=engine.by_name[node.name];current=set(node.skills);add=need-current
        if not add:return node
        # Already passed native learn levels with missing actual skills cannot be
        # recreated just by more grinding. Never assume a discarded skill returns.
        if not add<=row['skills'].keys() or any(row['skills'][s]<=node.level for s in add):return None
        maxlvl=max(row['skills'][s] for s in add)
        pool=current|add
        if len(need)>slots:return None
        out=tuple(sorted(need))+tuple(sorted(pool-need))[:slots-len(need)]
        return Node(node.name,maxlvl,out,'train',(node,),selected=tuple(sorted(add)))
    def owned_leaf(n,need):
        for leaf in by_owned[n]:
            if need<=set(leaf.skills):return leaf
            t=train(leaf,need)
            if t:return t
        return None
    def potential_cost(n,s):
        if any(s in t.skills for t in by_owned[n]):return 0
        if s in engine.by_name[n]['skills']:return 1
        return 12 if s in engine.transferable else 10000
    def partitions(items,needs):
        beams=[(0,tuple(frozenset() for _ in items))]
        for s in sorted(needs,key=lambda s:(min(potential_cost(n,s) for n in items),s),reverse=True):
            q=[]
            for cost,assignment in beams:
                for i,n in enumerate(items):
                    add=potential_cost(n,s)
                    if add>=10000:continue
                    groups=list(assignment);groups[i]=groups[i]|{s}
                    if len(groups[i])>slots:continue
                    q.append((cost+add,tuple(groups)))
            q.sort(key=lambda t:(t[0],max(map(len,t[1]),default=0),tuple(tuple(sorted(x)) for x in t[1])))
            beams=q[:10]
            if not beams:break
        return [v for _,v in beams]
    def solve(n,need,depth,lineage,allow_acquire=True):
        nonlocal visited,exhausted
        visited+=1
        if visited>budget or monotonic()-start>4.0:
            exhausted=True;return None
        leaf=owned_leaf(n,need)
        if leaf:return leaf
        if n in lineage:return None
        row=engine.by_name[n];native=set(initial(n));level=row['level'];intrinsic=set(row['skills'])
        if len(native)>slots:return None
        inherited=need-intrinsic
        if not inherited<=engine.transferable or len((native&need if violation else native)|inherited)>slots:return None
        b,u,_,_=engine._gate(n,state,check_level=False)
        if allow_acquire and not row['special'] and n not in engine.accident_only and not b and not u and not inherited:
            leaf=Node(n,level,initial(n),'acquire')
            t=train(leaf,need)
            if t:return t
        if depth<=0:return None
        b,u,_,_=engine._gate(n,state)
        if b or u:return None
        candidates=[]
        for items,kind,_ in engine.base_index[n]:
            if any(a in lineage|{n} and a not in by_owned for a in items):continue
            if mode=='progression' and any(a not in by_owned and engine.by_name[a]['level']>=row['level'] for a in items):continue
            if engine.match(items,state,'special' if kind=='special' else 'ordinary')['status']!='available':continue
            score=sum(min(potential_cost(a,s) for a in items) for s in inherited)
            candidates.append((score,engine._row_key(items,by_owned),items,kind))
        candidates.sort()
        for _,__,items,kind in candidates[:100]:
            for assignment in partitions(items,inherited):
                inputs=[]
                for i,a in enumerate(items):
                    child=solve(a,assignment[i],depth-1,lineage|{n})
                    if child is None:break
                    # Explicit ownership only bypasses descending level if the
                    # occurrence really came from the user's donor (or its training).
                    terminal=child
                    while terminal.action=='train':terminal=terminal.children[0]
                    if (mode=='progression' and engine.by_name[a]['level']>=row['level'] or a in lineage|{n}) and terminal.action!='owned':break
                    inputs.append(child)
                if len(inputs)!=len(items):continue
                fmode='special' if kind=='special' else 'ordinary'
                required=(native&need if violation else native)|inherited
                chosen=tuple(sorted(required))+tuple(sorted(native-required))[:slots-len(required)]
                replay=engine.inheritance([dict(name=x.name,level=x.level,skills=list(x.skills)) for x in inputs],state,fmode,list(chosen))
                if replay['status']!='available' or replay['result']!=n:continue
                fused=Node(n,level,chosen,'fusion',tuple(inputs),fmode,chosen)
                final=train(fused,need)
                if final and need<=set(final.skills):return final
            if exhausted:return None
        return None
    result=None
    for depth in (1,2,3,4):
        result=solve(target,wanted,depth,frozenset(),allow_acquire=False)
        if result is not None or exhausted:break
    if result is None:
        donors={s:sorted([n for n,r in engine.by_name.items() if s in r['skills']],key=lambda n:(engine.by_name[n]['level'],n))[:10] for s in sorted(wanted)}
        return dict(status='incomplete',result=target,skills=skills,steps=[],missing=sorted(wanted),donors=donors,conditions=['No complete route within the bounded deterministic search; this is not proof of impossibility. Unknown unlocks, accidents and unsupported boundaries are excluded.'],searched=visited,truncated=True)
    # A specific owned demon instance cannot be consumed twice. Equal signatures
    # can represent distinct reported instances; require enough real copies.
    available=Counter((x.name,x.level,tuple(sorted(x.skills))) for v in by_owned.values() for x in v)
    used=Counter()
    def count_owned(node):
        if node.action=='owned':used[(node.name,node.level,tuple(sorted(node.skills)))]+=1
        for x in node.children:count_owned(x)
    count_owned(result)
    if used-available:return dict(status='incomplete',result=target,skills=skills,steps=[],missing=list(skills),conditions=['Found branch combination would reuse a reported owned instance. Prepare separate copies or choose another bounded route.'],searched=visited,truncated=True)
    steps=[]; missing=[]; seq=0
    def flatten(node):
        nonlocal seq
        children=[flatten(x) for x in node.children];seq+=1;idx=f'd{seq}'
        if node.action=='acquire':missing.append(node.name)
        steps.append(dict(id=idx,action=node.action,kind=node.action if node.action!='fusion' else ('special' if node.recipe_mode=='special' else 'normal'),result=node.name,level=node.level,ingredients=[x.name for x in node.children],inputs=children,skills=list(node.skills),selected_skills=list(node.selected),conditions=['Acquire/register this material separately; encounter availability is not certified.'] if node.action=='acquire' else []))
        return idx
    final_id=flatten(result)
    # Replay every occurrence from explicit children (independent sibling copies).
    checked={}; consumed=set()
    for step in steps:
        kids=[checked[x] for x in step['inputs']]
        if consumed.intersection(step['inputs']):raise RuntimeError('Build occurrence was consumed twice.')
        consumed.update(step['inputs'])
        if step['action']=='fusion':
            check=engine.inheritance([dict(name=k['result'],level=k['level'],skills=k['skills']) for k in kids],state,'special' if step['kind']=='special' else 'ordinary',step['selected_skills'])
            if check['result']!=step['result'] or check['status']!='available' or set(step['skills'])!=set(check['retained_skills']):raise RuntimeError('Skill route replay failed.')
        elif step['action']=='train':
            kid=kids[0];native=engine.by_name[step['result']]['skills']; added=set(step['skills'])-set(kid['skills'])
            if kid['result']!=step['result'] or not all(kid['level']<native[s]<=step['level'] for s in added):raise RuntimeError('Training replay failed.')
        checked[step['id']]=step
    if not wanted<=set(checked[final_id]['skills']):raise RuntimeError('Final build skills not replayed.')
    return dict(status='found',result=target,skills=skills,steps=steps,missing=missing,operations=sum(x['action']=='fusion' for x in steps),final_id=final_id,conditions=['The route replays state and actual selected skills within the model. Missing materials require separate acquisition; repeated occurrences must be prepared separately. No random accidents or mutation assumed.'],searched=visited,truncated=False)
