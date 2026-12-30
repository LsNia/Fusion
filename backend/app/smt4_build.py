"""Bounded, replayable skill-aware routes for original SMT IV manual selection.

The solver uses concrete demon instances and normal/special manual inheritance.
It does not invent mutation, accident, Fusion Lite or evolution skill transfer.
"""
from dataclasses import dataclass
from itertools import product, islice
from collections import defaultdict, deque

@dataclass(slots=True)
class Node:
    name:str
    level:int
    skills:tuple[str,...]
    steps:list[dict]
    instance:str
    used_owned:frozenset[str]
    missing:tuple[str,...]

class Search:
    MAX_NODES=12000
    MAX_DEPTH=6
    MAX_RECIPES=96
    MAX_ASSIGNMENTS=96
    def __init__(self,engine,state,owned,mode,wanted):
        self.e=engine; self.s=state; self.owned=owned; self.mode=mode
        all_recipes,_=engine._all_verified(state)
        self.recipes={n:[r for r in rows if mode!="progression" or all(
            d in owned or engine.by_name[d]["level"]<engine.by_name[n]["level"]for d in r.ingredients)]
            for n,rows in all_recipes.items()}
        self.visits=0; self.limited=False
        self.failed=set()
        self.consumers=defaultdict(list)
        for rows in self.recipes.values():
            for r in rows:
                for n in r.ingredients:self.consumers[n].append(r)
        # Reachability prepass on exact state-valid hyperedges. The result is
        # only an optimistic bound: the concrete recursive search and replay
        # still enforce all desired skill subsets and donor instance identity.
        reachable={n for n in engine.by_name if n in owned or engine._leaf_allowed(n,state)}
        queue=deque(reachable)
        while queue:
            n=queue.popleft()
            for r in self.consumers[n]:
                if r.result not in reachable and all(x in reachable for x in r.ingredients):
                    reachable.add(r.result);queue.append(r.result)
        self.reachable=reachable
        self.dist={}
        for skill in wanted:
            known={}
            for n in reachable:
                native=skill in engine.by_name[n]["skills"]
                if self.owned_can(n,skill) or native and engine._leaf_allowed(n,state):known[n]=0
                elif native and any(all(x in reachable for x in r.ingredients)for r in self.recipes[n]):known[n]=1
            q=deque(known)
            while q:
                n=q.popleft()
                if not engine.skills[skill]["smt4"]["demon_inheritable"]:continue
                for r in self.consumers[n]:
                    if not all(x in reachable for x in r.ingredients):continue
                    if mode=="progression" and engine.by_name[n]["level"]>=engine.by_name[r.result]["level"] and not self.owned_can(n,skill):continue
                    candidate=known[n]+1
                    if candidate<known.get(r.result,999):
                        known[r.result]=candidate;q.append(r.result)
            self.dist[skill]=known

    def owned_can(self,name,skill):
        record=self.owned.get(name)
        return bool(record and (skill in record["skills"]or self.e.by_name[name]["skills"].get(skill,0)>record["level"]))

    def training(self,name,level,actual,wanted,instance):
        native=self.e.by_name[name]["skills"]
        skills=list(actual)
        missing=set(wanted)-set(skills)
        if any(k not in native or native[k]<=level for k in missing):
            return None
        if not missing:
            return level,tuple(skills),[]
        goal=max(native[k]for k in missing)
        if not level<goal<=99:
            return None
        steps=[]
        for lev in sorted(set(v for v in native.values()if level<v<=goal)):
            learned=[]; discarded=[]
            for sk,l in native.items():
                if l!=lev or sk in skills: continue
                if len(skills)<self.s.skill_slots:
                    skills.append(sk);learned.append(sk)
                elif sk in wanted:
                    remove=next((k for k in reversed(skills)if k not in wanted),None)
                    if remove is None:return None
                    skills.remove(remove);discarded.append(remove)
                    skills.append(sk);learned.append(sk)
                else:
                    discarded.append(sk)
            steps.append(dict(action="training",kind="training",name=name,result=name,instance_id=instance,
                from_level=level,to_level=lev,level=lev,learned=learned,discarded=discarded,
                retained_skills=list(skills),ingredients=[],conditions=["decline_evolution_if_offered"],
                source_ids=["smt4-whisper"]))
            level=lev
        if not set(wanted)<=set(skills):return None
        return goal,tuple(skills),steps

    def leaf(self,name,wanted,path,owned_record=None):
        instance="iv-"+".".join(str(i)for i in path)
        base=self.e.by_name[name]["level"]
        if owned_record:
            level=owned_record["level"];actual=owned_record["skills"]
            step=dict(action="acquire",kind="owned",name=name,result=name,instance_id=instance,
                level=level,retained_skills=list(actual),ingredients=[],owned=True,conditions=[],
                assumptions=list(owned_record["assumptions"]),source_ids=["smt4-roster"])
            used=frozenset([name]);missing=()
        else:
            if not self.e._leaf_allowed(name,self.s):
                return None
            level=base;actual=[k for k,l in self.e.by_name[name]["skills"].items()if l==0]
            if not 1<=len(actual)<=self.s.skill_slots:return None
            step=dict(action="acquire",kind="acquire",name=name,result=name,instance_id=instance,
                level=level,retained_skills=list(actual),ingredients=[],owned=False,
                conditions=["obtain_separately"],assumptions=["recruitment_or_compendium_availability_not_guaranteed"],
                source_ids=["smt4-roster"])
            used=frozenset();missing=(name,)
        trained=self.training(name,level,actual,wanted,instance)
        if trained is None:return None
        final_level,final_skills,steps=trained
        return Node(name,final_level,final_skills,[step,*steps],instance,used,missing)

    def skill_priority(self,donor,k):
        if self.owned_can(donor,k):return 0
        distance=self.dist.get(k,{}).get(donor,999)
        if distance==0:
            return 1 if self.e.by_name[donor]["skills"].get(k)==0 else 2
        return min(999,2+distance)

    def recipe_score(self,r,external):
        return (sum(min(self.skill_priority(n,k)for n in r.ingredients)for k in external),
                sum(n not in self.owned for n in r.ingredients),
                sum(self.e.by_name[n]["level"]for n in r.ingredients if n not in self.owned),
                sum(sum(self.e.by_name[n]["stats"])for n in r.ingredients if n not in self.owned),
                r.ingredients)

    def assignments(self,pair,external,parent):
        if not external:yield tuple(frozenset()for _ in pair); return
        ordered=sorted(external,key=lambda k:(min(self.skill_priority(n,k)for n in pair),k))
        choices=[]
        for k in ordered:
            allowed=[i for i,n in enumerate(pair)if self.skill_priority(n,k)<999 and (
                self.mode!="progression" or self.e.by_name[n]["level"]<self.e.by_name[parent]["level"] or self.owned_can(n,k))]
            if not allowed:return
            choices.append(sorted(allowed,key=lambda i:(self.skill_priority(pair[i],k),self.e.by_name[pair[i]]["level"],pair[i])))
        maximum=1
        for c in choices:maximum*=len(c)
        # Native/owned matches first. The cap is explicit and never evidence
        # of a globally impossible build.
        for combo in islice(product(*choices),self.MAX_ASSIGNMENTS):
            subsets=[set()for _ in pair]
            for k,i in zip(ordered,combo):subsets[i].add(k)
            if any(len(x)>self.s.skill_slots for x in subsets):continue
            yield tuple(frozenset(x)for x in subsets)
        if maximum>self.MAX_ASSIGNMENTS:self.limited=True

    def node(self,name,wanted,path,lineage=(),used=frozenset(),root=False):
        self.visits+=1
        if self.visits>self.MAX_NODES or len(lineage)>self.MAX_DEPTH:
            self.limited=True;return None
        if len(wanted)>self.s.skill_slots:
            return None
        if name in self.owned and name not in used:
            node=self.leaf(name,wanted,path,self.owned[name])
            if node:return node
        if name in lineage or name not in self.reachable or any(name not in self.dist.get(k,{})for k in wanted):return None
        memo=(name,tuple(sorted(wanted)),lineage,used,root)
        if memo in self.failed:return None
        if not root:
            node=self.leaf(name,wanted,path)
            if node:return node
        native=self.e.by_name[name]["skills"]
        external=set(wanted)-native.keys()
        if any(not self.e.skills[k]["smt4"]["demon_inheritable"]for k in external):
            self.failed.add(memo);return None
        candidates=[]
        for r in self.recipes[name]:
            if self.mode=="progression" and any(n not in self.owned and self.e.by_name[n]["level"]>=self.e.by_name[name]["level"] for n in r.ingredients):
                continue
            if any(n in (*lineage,name)and n not in self.owned for n in r.ingredients):continue
            if not all(n in self.reachable for n in r.ingredients):continue
            if any(not any(self.skill_priority(n,k)<999 for n in r.ingredients)for k in external):continue
            candidates.append(r)
        candidates.sort(key=lambda r:self.recipe_score(r,external))
        if len(candidates)>self.MAX_RECIPES:self.limited=True
        for r in candidates[:self.MAX_RECIPES]:
            if self.visits>=self.MAX_NODES:break
            for assignments in self.assignments(r.ingredients,external,name):
                if self.visits>=self.MAX_NODES:break
                children=[];child_used=set(used)
                # Hardest donors first, preserve original order for receipt.
                order=sorted(range(len(r.ingredients)),key=lambda i:(-len(assignments[i]),i))
                by_index={}
                for i in order:
                    child=self.node(r.ingredients[i],assignments[i],(*path,i),(*lineage,name),frozenset(child_used))
                    if child is None:break
                    # An explicitly supplied owned demon is a *single* instance.
                    # Never use the same donor twice in separate branches.
                    if child.used_owned & child_used:break
                    # An owned species that cannot meet exact skills may be
                    # recrafted, but progression's exception applies only to
                    # the actual owned terminal instance, not a crafted parent.
                    if self.mode=="progression" and self.e.by_name[child.name]["level"]>=self.e.by_name[name]["level"] and child.name not in child.used_owned:break
                    child_used.update(child.used_owned);by_index[i]=child
                if len(by_index)!=len(r.ingredients):continue
                children=[by_index[i]for i in range(len(r.ingredients))]
                base=self.e.by_name[name]["level"]
                instance="iv-"+".".join(str(i)for i in path)
                selected=sorted(external|{k for k in wanted if native.get(k)==0})
                if not selected:
                    # Manual selection requires at least one skill.
                    selected=[next(k for k,l in native.items()if l==0)]
                if len(selected)>self.s.skill_slots:continue
                donors=[dict(name=c.name,level=c.level,skills=list(c.skills))for c in children]
                check=self.e.inheritance(donors,name,self.s,mode="special"if r.kind=="special"else "ordinary",selected=selected)
                if check["result"]!=name or check["status"] not in {"available","conditional"} or not set(selected)<=set(check["eligible"]):continue
                fusion=self.e._calculate(r.ingredients,self.s,"special"if r.kind=="special"else "ordinary")
                if not self.e._usable(fusion)or fusion["result"]!=name:continue
                step={**fusion,"action":"fusion","name":name,"result":name,"instance_id":instance,
                      "level":base,"selected":selected,"retained_skills":selected,
                      "donors":[dict(name=c.name,level=c.level,skills=list(c.skills),instance_id=c.instance)for c in children]}
                trained=self.training(name,base,selected,wanted,instance)
                if trained is None:continue
                final_level,final_skills,training=trained
                steps=[step for child in children for step in child.steps]+[step,*training]
                if len(steps)>256:
                    self.limited=True;continue
                return Node(name,final_level,final_skills,steps,instance,
                            frozenset().union(*(c.used_owned for c in children)),
                            tuple(n for c in children for n in c.missing))
        self.failed.add(memo);return None

def build_plan(engine,target,skills,state=None,owned=(),mode="progression"):
    s=engine.state(state)
    engine._checked_names([target])
    wanted=frozenset(engine._checked_skills(skills,max_count=s.skill_slots))
    if not wanted or mode not in {"classic","progression"}:
        raise ValueError("Invalid skill-build goal")
    if not isinstance(owned,(tuple,list))or len(owned)>426:
        raise ValueError("Invalid owned donor list")
    records={}
    for record in owned:
        d=engine._donor(record,s)
        if d["name"]in records or engine._dlc(d["name"],s)is False:
            raise ValueError("Duplicate or unavailable DLC donor")
        records[d["name"]]=d
    search=Search(engine,s,records,mode,wanted)
    base=dict(status="incomplete",target=target,skills=sorted(wanted),mode=mode,skill_slots=s.skill_slots,
              steps=[],operations=0,missing=[target],result_level=None,retained_skills=[],
              source_ids=["smt4-whisper","smt4-ore-skills","smt4-apps","smt4-ore-rules"],
              assumptions=["manual_selected_fusion","random_mutation_accidents_fusion_lite_and_evolution_skills_not_simulated"],
              search_bounds={"max_nodes":search.MAX_NODES,"max_depth":search.MAX_DEPTH,
                             "max_recipes_per_node":search.MAX_RECIPES,"max_assignments":search.MAX_ASSIGNMENTS})
    # Explicit native-only restrictions; user supplied already-held variants
    # may remain on that same owned target but never transfer normally.
    restricted=sorted(k for k in wanted if not engine.skills[k]["smt4"]["demon_inheritable"] and
                      k not in engine.by_name[target]["skills"] and
                      k not in records.get(target,{}).get("skills",()))
    if restricted:
        base["missing_conditions"]=["nontransferable_skill:"+k for k in restricted]
        return base
    unavailable_dlc=sorted(k for k in wanted if engine._dlc_skill(k,s)is not True)
    if unavailable_dlc:
        base["missing_conditions"]=["dlc_skill_requires_explicit_enabled_source:"+k for k in unavailable_dlc]
        return base
    node=search.node(target,wanted,(0,),root=True)
    base["visited_nodes"]=search.visits
    base["truncated"]=search.limited
    if node is None:
        base["missing_conditions"]=["no_verified_build_within_search_bounds"]
        return base
    if not wanted<=set(node.skills):raise ValueError("Build replay mismatch")
    # Replay every fusion using its actual recorded donor instances and selected
    # skills; do not treat a species-level recipe as a proof of inherited skills.
    inventory={}
    for step in node.steps:
        uid=step["instance_id"]
        action=step["action"]
        if action=="acquire":
            if uid in inventory:raise ValueError("Duplicate plan occurrence")
            inventory[uid]=(step["name"],step["level"],step["retained_skills"])
        elif action=="training":
            before=inventory.get(uid)
            if before is None or before[0]!=step["name"]or before[1]!=step["from_level"]:raise ValueError("Training replay mismatch")
            inventory[uid]=(step["name"],step["to_level"],step["retained_skills"])
        elif action=="fusion":
            donors=[]
            for r in step["donors"]:
                donor=inventory.pop(r["instance_id"],None)
                if donor!=(r["name"],r["level"],r["skills"]):raise ValueError("Donor replay mismatch")
                donors.append(dict(name=r["name"],level=r["level"],skills=r["skills"]))
            check=engine.inheritance(donors,step["result"],s,mode="special"if step["kind"]=="special"else "ordinary",selected=step["selected"])
            if check["result"]!=step["result"] or check["status"]not in {"available","conditional"} or not set(step["selected"])<=set(check["eligible"]):
                raise ValueError("Fusion replay mismatch")
            inventory[uid]=(step["name"],step["level"],step["retained_skills"])
    if inventory.get(node.instance)!=(target,node.level,list(node.skills)):
        raise ValueError("Build goal does not match replayed state")
    fusion_steps=[x for x in node.steps if x["action"]=="fusion"]
    needs=sorted({m for x in fusion_steps for m in x["missing"]})
    base.update(status="incomplete"if needs else "found",steps=node.steps,operations=len(fusion_steps),
                missing=list(node.missing),missing_conditions=needs,result_level=node.level,
                retained_skills=list(node.skills),instance_id=node.instance)
    base["assumptions"].append("unowned_leaves_require_separate_acquisition")
    return base
