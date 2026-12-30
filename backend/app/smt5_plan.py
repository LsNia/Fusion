"""Bound the shared policy's occurrence-priced original V route expansion."""
from heapq import heappop,heappush
from .fusion import Plan, progression_recipe_allowed

MAX_FUSIONS=256
MAX_LEAVES=1024

def bounded_optimize(by_name,recipes,consumers,target,owned,mode):
    if mode not in ('classic','progression'):raise ValueError('Unknown planning mode.')
    if target in owned:return Plan([],0,[])
    best={};via={};sizes={};settled=set();queue=[]
    def relax(name,cost,recipe,leaves,fusions):
        if leaves>MAX_LEAVES or fusions>MAX_FUSIONS:return
        if name not in best or cost<best[name]:
            best[name]=cost;via[name]=recipe;sizes[name]=(leaves,fusions);heappush(queue,(cost,name))
    for name,row in by_name.items():
        if name in owned:relax(name,(0,0,0,0),None,1,0)
        elif not row['special'] and (name!=target or not recipes[name]):
            relax(name,(1,row['level'] if mode=='progression' else 0,sum(row['stats']) if mode=='progression' else 0,0),None,1,0)
    while queue:
        _,name=heappop(queue)
        if name in settled:continue
        settled.add(name)
        if name==target:break
        for r in consumers[name]:
            if r.result in settled or not all(n in settled for n in r.ingredients):continue
            if mode=='progression' and not progression_recipe_allowed(r,by_name,owned):continue
            leaves=sum(sizes[n][0] for n in r.ingredients);fusions=1+sum(sizes[n][1] for n in r.ingredients)
            if leaves>MAX_LEAVES or fusions>MAX_FUSIONS:continue
            ps=[best[n] for n in r.ingredients]
            cost=tuple(sum(p[i] for p in ps)+(1 if i==3 else 0) for i in range(4))
            relax(r.result,cost,r,leaves,fusions)
    if target not in settled:raise ValueError('No acyclic bounded route.')
    missing=[];steps=[];stack=[(target,False)]
    while stack:
        name,post=stack.pop();r=via[name]
        if r is None:
            if name not in owned:missing.append(name)
        elif post:steps.append(r)
        else:
            stack.append((name,True));stack.extend((n,False) for n in reversed(r.ingredients))
    if len(steps)>MAX_FUSIONS or len(missing)>MAX_LEAVES:raise RuntimeError('Bounded route exceeded occurrence limit.')
    return Plan(missing,len(steps),steps)
