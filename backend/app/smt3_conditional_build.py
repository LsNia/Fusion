"""Bounded preparation of a user-selected conditional fusion's actual donors.
Each preliminary route is independently replayed by the native skill planner.
The final stateful fusion is replayed with prepared donor levels and one shared
Deathstone budget; no automatic global search over mutable game states.
"""
from itertools import product
from time import monotonic


def prepare_selected_fusion(base, goal, *, max_depth=4, max_assignments=32, max_search_seconds=12):
    inherit = base.inheritance_advanced
    conditional = base.conditional
    result = goal.result
    donors = [d.model_dump() for d in goal.donors]
    sacrifice = goal.sacrifice.model_dump() if goal.sacrifice else None
    materials = donors + ([sacrifice] if sacrifice else [])
    names = [d["name"] for d in materials]
    wanted = list(goal.wanted)
    state = goal.state.params()
    trace = conditional.calculate(tuple(names[:2]), **state,
        sacrifice=names[2] if sacrifice else None, sacrifice_xp=goal.sacrifice_xp,
        material_levels=tuple(d["level"] for d in materials))
    source_ids = list(dict.fromkeys([*inherit.source_ids, *conditional.source_ids]))
    summary = {"result":result,"wanted":wanted,"bounded":True,"steps":[],
               "selection":inherit.selection[goal.version],"fusion":trace,"source_ids":source_ids,
               "scope":"selected_conditional_final_ordinary_donor_preparation","policy":goal.policy}
    if trace["status"]!="found" or trace["result"]!=result:
        return {**summary,"status":"blocked","conditions":["Selected final state and materials do not verify the requested result."]}
    native = base.by_name[result]["skills"]
    needs = [s for s in wanted if s not in native]
    if any(not inherit._can(result,s) for s in needs):
        return {**summary,"status":"blocked","blocked":[{"skill":s,"reason":"body_or_exclusive"} for s in needs if not inherit._can(result,s)],
                "conditions":["At least one requested skill is not eligible for this body's inheritance."]}
    reported = [inherit._donor(d) for d in materials]
    assignment_options = []
    for skill in needs:
        possible = [i for i,d in enumerate(reported) if skill in d["skills"] or skill in base.by_name[d["name"]]["skills"] or inherit._can(d["name"],skill)]
        if not possible:
            return {**summary,"status":"blocked","conditions":["No selected material can carry a requested skill."],"blocked":[{"skill":skill,"reason":"no_selected_donor"}]}
        possible.sort(key=lambda i:(skill not in reported[i]["skills"],skill not in base.by_name[names[i]]["skills"],i))
        assignment_options.append(possible)
    cache={}
    start=monotonic()
    count=0
    def prep(i,required):
        key=(i,tuple(sorted(required)))
        if key in cache:return cache[key]
        original=materials[i];actual=reported[i];required=set(required)
        # A supplied actual inventory is retained when it already meets the goal.
        confirmed=original["skills"] is not None or original["variant"] is not None or original["level"] is not None
        if confirmed and required<=set(actual["skills"]):
            node={"name":actual["name"],"level":actual["level"],"skills":actual["skills"],"kind":"owned",
                  "initial":actual["skills"],"training":[],"discarded":[],"selected_inherited":[],"ingredients":[],"id":1,
                  "variant":actual["variant"],"condition":actual["variant_condition"],"assumption":actual["assumption"]}
            out=[node]
        else:
            route=inherit.plan(actual["name"],list(required),owned=[original] if confirmed else [],
                               version=goal.version,max_steps=max_depth,max_states=1800,policy=goal.policy)
            out=route["steps"] if route["status"]=="found" else None
            if out and original["variant"] is not None and out[-1].get("variant")!=original["variant"]:
                out=None
        cache[key]=out
        return out

    def final_check(plans):
        prepared=[]
        for i,steps in enumerate(plans):
            leaf=steps[-1]
            prepared.append(dict(name=leaf["name"],level=leaf["level"],skills=leaf["skills"],
                                 variant=leaf.get("variant"),variant_available=True if leaf.get("variant") else None))
        replay=conditional.calculate(tuple(names[:2]), **state, sacrifice=names[2] if sacrifice else None,
           sacrifice_xp=goal.sacrifice_xp,material_levels=tuple(d["level"] for d in prepared))
        if replay["status"]!="found" or replay["result"]!=result:return None
        analysis=inherit.analyze(result,prepared[:2],wanted,version=goal.version,mode="conditional",
           sacrifice=prepared[2] if sacrifice else None,result_level=replay["result_level"])
        return (analysis,replay) if analysis["status"]!="blocked" else None

    for assignment in product(*assignment_options):
        if count>=max_assignments or monotonic()-start>max_search_seconds:break
        count+=1
        requested=[set() for _ in names]
        for skill,i in zip(needs,assignment):requested[i].add(skill)
        plans=[prep(i,w) for i,w in enumerate(requested)]
        if any(not p for p in plans):continue
        verified=final_check(plans)
        if verified is None:
            # Try training known additional native skills to increase material slot
            # count. Only the exact prepared inventory is passed into final replay.
            for i,n in enumerate(names):
                if monotonic()-start>max_search_seconds:break
                extra=[s for s,l in sorted(base.by_name[n]["skills"].items(),key=lambda x:x[1]) if l and s not in plans[i][-1]["skills"]]
                if not extra:continue
                alt=prep(i,requested[i]|{extra[0]})
                if not alt:continue
                candidate=list(plans);candidate[i]=alt
                verified=final_check(candidate)
                if verified is not None:plans=candidate;break
        if verified is None:continue
        analysis,replay=verified
        certificate=[];last_ids=[]
        for plan in plans:
            offset=len(certificate)
            for step in plan:
                certificate.append({**step,"id":offset+step["id"],"ingredients":[offset+x for x in step.get("ingredients",[])]})
            last_ids.append(certificate[-1]["id"])
        inherited=[r["skill"] for r in analysis["wanted"] if r["status"]=="eligible"]
        learned=[{"skill":r["skill"],"level":r["learn_level"]} for r in analysis["wanted"] if r["status"]=="native_training"]
        initial=list(dict.fromkeys([*analysis["native"],*inherited]))
        certificate.append({"id":len(certificate)+1,"kind":"conditional_fusion","name":result,
            "level":replay["result_level"],"base_level":base.by_name[result]["level"],"skills":initial,
            "initial":initial,"selected_inherited":inherited,"training":learned,"discarded":[],
            "ingredients":last_ids,"recipe":{"result":result,"ingredients":names[:2],"sacrifice":names[2] if sacrifice else None,"kind":replay["kind"]},
            "capacity":analysis["capacity"],"condition":"; ".join(replay["conditions"]),
            "state":replay["state"],"assumptions":replay["assumptions"]})
        return {**summary,"status":"found","steps":certificate,"fusion":replay,"analysis":analysis,
                "assignments_checked":count,"deathstones_used":replay["deathstones_used"],
                "conditions":["Prepare distinct material instances using the listed ordinary pair routes or confirmed actual inventories.",
                    "Final conditional step is replayed; confirm the recorded phase, curse, unlocks and Deathstone stock after preparing materials.",
                    "Any final native training is a future level-up requirement, not a guaranteed retained skill list. Decline mutation/evolution where applicable.",
                    "If random selection applies, the skill combination is eligible, not guaranteed."]}
    return {**summary,"status":"incomplete","assignments_checked":count,
            "conditions":["No verified donor preparation within bounded search. This is not a proof of impossibility."]}
