"""Original Shin Megami Tensei IV (2013 3DS) stateful fusion adapter.

All game rows and reviewed evidence are supplied by the private snapshot.
The adapter never assumes every quest or DLC has been unlocked.
"""
from collections import defaultdict
from dataclasses import dataclass
from itertools import combinations
from .fusion import Recipe, optimize_plan
from .smt4_metadata import validate_smt4_adapter_content

@dataclass(frozen=True, slots=True)
class State:
    protagonist_level:int|None=None
    fusion_booster:int|None=0
    new_game_plus:bool=False
    unlimited_fusion:bool=False
    skill_slots:int=4
    unlocked:frozenset[str]|None=None
    dlc_enabled:frozenset[str]|None=None

LEVEL_REASONS={"protagonist_level_unreported","fusion_booster_unreported"}

class SMT4Fusion:
    def __init__(self,entities,skills,specials,rules):
        validate_smt4_adapter_content(entities,skills,specials,rules)
        self.by_name={r["name"]:r for r in entities}
        self.skills={r["name"]:r for r in skills}
        self.rules=rules
        self.unlocks=rules["unlocks"]
        self.dlc=frozenset(rules["dlc"])
        self.skill_dlc_origins={k:frozenset(n for n,r in self.by_name.items() if k in r["skills"] and n in self.dlc)
                                for k,q in self.skills.items() if q["smt4"]["dlc"]}
        self.specials={frozenset(r["ingredients"]):r["result"] for r in specials}
        self.special_by_target={r["result"]:tuple(r["ingredients"]) for r in specials}
        self.slides=frozenset(rules["special_slide"])
        self.top_block=frozenset(rules["special_top_block"])
        self.wrap_slide=frozenset(rules["wrap_slide"])
        self.nonstandard=frozenset(rules["nonstandard"])
        self.ranks=defaultdict(list)
        for row in sorted(entities,key=lambda x:(x["level"],x["name"])):
            self.ranks[row["arcana"]].append(row["name"])
        self.source_ids=list(rules["source_ids"])
        # Precompute only *candidate race* pools, not state-dependent outcomes.
        self.pairs_by_race=defaultdict(list)
        self.element_output_pairs=defaultdict(list)
        for pair in combinations(sorted(self.by_name),2):
            a,b=(self.by_name[n]for n in pair)
            ra,rb=a["arcana"],b["arcana"]
            if frozenset(pair) in self.specials:
                continue
            if ra=="Element" or rb=="Element":
                if ra==rb: continue
                d,e=(b,a) if ra=="Element" else (a,b)
                if self.rules["element_shifts"].get(d["arcana"],{}).get(e["name"],0):
                    self.pairs_by_race[d["arcana"]].append(pair)
                continue
            group=self.rules["arcana"].get(ra,{}).get(rb,"-")
            if group=="-": continue
            if group in self.by_name and self.by_name[group]["arcana"]=="Element":
                self.element_output_pairs[group].append(pair)
            elif group in self.ranks:
                self.pairs_by_race[group].append(pair)
        # Exposed only for catalog protocol compatibility. Generic fusion endpoints
        # are gated; no misleading default all-unlocks recipe index.
        self.recipes={n:[] for n in self.by_name}
        self.consumers=defaultdict(list)
        self.allowed={n:sorted(r["skills"]) for n,r in self.by_name.items()}

    def state(self,value=None):
        if isinstance(value,State):
            s=value
        elif value is None:
            s=State()
        elif isinstance(value,dict):
            if set(value)-set(State.__dataclass_fields__):
                raise ValueError("Invalid SMT IV state field")
            data=value.copy()
            for f in ("unlocked","dlc_enabled"):
                vals=data.get(f)
                if vals is not None:
                    if not isinstance(vals,(tuple,list,set,frozenset)) or any(not isinstance(n,str)for n in vals)or len(set(vals))!=len(vals):
                        raise ValueError("Invalid state names")
                    data[f]=frozenset(vals)
            s=State(**data)
        else:
            raise ValueError("Invalid SMT IV state")
        if s.protagonist_level is not None and (type(s.protagonist_level)is not int or not 1<=s.protagonist_level<=99):
            raise ValueError("Invalid protagonist level")
        if s.fusion_booster is not None and (type(s.fusion_booster)is not int or s.fusion_booster not in self.rules["fusion_booster_allowance"]):
            raise ValueError("Unknown Fusion Booster allowance")
        if type(s.skill_slots)is not int or not 4<=s.skill_slots<=8:
            raise ValueError("Invalid demon skill capacity")
        if type(s.new_game_plus)is not bool or type(s.unlimited_fusion)is not bool:
            raise ValueError("Invalid NG+ state")
        if s.unlimited_fusion and not s.new_game_plus:
            raise ValueError("Unlimited Fusion Booster requires New Game+")
        if (s.unlocked is not None and not s.unlocked<=self.by_name.keys() or
            s.dlc_enabled is not None and not s.dlc_enabled<=self.dlc):
            raise ValueError("Unknown unlocked demon or DLC")
        if s.unlocked is not None and not s.new_game_plus and any(
            self.unlocks.get(n,{}).get("category")=="New Game+"for n in s.unlocked):
            raise ValueError("New Game+ quest unlock requires New Game+ state")
        return s

    def _checked_names(self,names,*,max_count=426):
        if not isinstance(names,(list,tuple,set,frozenset)) or len(names)>max_count or any(not isinstance(n,str) or n not in self.by_name for n in names) or len(set(names))!=len(names):
            raise ValueError("Unknown or duplicate demon")
        return tuple(names)

    def _unlock(self,n,s):
        """For fusion output only; owned ingredients can survive New Game+."""
        if n not in self.unlocks: return True
        if self.unlocks[n].get("category")=="New Game+" and not s.new_game_plus:
            return False
        return None if s.unlocked is None else n in s.unlocked

    def _dlc(self,n,s):
        if n not in self.dlc: return True
        return None if s.dlc_enabled is None else n in s.dlc_enabled

    def _dlc_skill(self,k,s):
        if k not in self.skill_dlc_origins:return True
        return None if s.dlc_enabled is None else bool(self.skill_dlc_origins[k]&s.dlc_enabled)

    def _newout(self,ingredients,kind=None):
        return dict(status="not_found",result=None,candidate=None,ingredients=list(ingredients),kind=kind,
                    conditions=[],missing=[],assumptions=["species_uses_base_levels_not_current_levels"],
                    source_ids=list(self.source_ids),level_check="not_applicable",required_level=None,
                    result_base_level=None,threshold=None,skipped=[],wrap=False)

    def _present(self,out,name,s,*,level_gate=True):
        """After species is known, evaluate independent protagonist and DLC gates."""
        out["result"]=out["candidate"]=name
        out["result_base_level"]=self.by_name[name]["level"]
        blocked=False; conditional=False
        for n in (*out["ingredients"],name):
            available=self._dlc(n,s)
            if available is False:
                out["missing"].append("dlc_enabled:"+n)
                blocked=True
            elif available is None:
                out["missing"].append("dlc_enabled_unreported:"+n)
                conditional=True
        if name in self.unlocks:
            unlock=self._unlock(name,s)
            out["conditions"].append("unlocked:"+name)
            out["conditions"].append(self.unlocks[name]["condition"])
            if unlock is False:
                if self.unlocks[name].get("disputed"):
                    out["missing"].append("unlock_disputed:"+name)
                    conditional=True
                else:
                    out["missing"].append("unlocked:"+name)
                    blocked=True
            elif unlock is None:
                out["missing"].append("unlock_unreported:"+name)
                conditional=True
        if level_gate:
            level=out["result_base_level"]
            if s.unlimited_fusion:
                out["level_check"]="unlimited_new_game_plus"
            elif s.protagonist_level is not None and s.protagonist_level>=level:
                out["level_check"]="met"
                out["required_level"]=max(1,level-(s.fusion_booster or 0))
            elif s.fusion_booster is not None and s.protagonist_level is not None:
                out["required_level"]=max(1,level-s.fusion_booster)
                if min(99,s.protagonist_level+s.fusion_booster)>=level:
                    out["level_check"]="met"
                else:
                    out["level_check"]="blocked"
                    out["missing"].append("protagonist_level")
                    blocked=True
            else:
                out["level_check"]="unreported"
                if s.protagonist_level is None:
                    out["missing"].append("protagonist_level_unreported")
                if s.fusion_booster is None:
                    out["missing"].append("fusion_booster_unreported")
                if s.fusion_booster is not None:
                    out["required_level"]=max(1,level-s.fusion_booster)
                conditional=True
        out["missing"]=list(dict.fromkeys(out["missing"]))
        out["status"]="blocked" if blocked else ("conditional" if conditional else "available")
        return out

    def _boundary(self,out,candidates,s,*,element=False,wrap=False):
        """Apply verified positive skips only. Unknown named exceptions fail closed.

        The cited original-IV experiment identifies both skip and block cases.
        Merely removing every unavailable rank produces false recipes.
        """
        for i,n in enumerate(candidates):
            if n in out["ingredients"]:
                # Returning the same material is not a new species; no fallback
                # is claimed without evidence.
                out["missing"].append("same_species_result_unverified")
                out["status"]="unverified"
                return out
            if n in self.special_by_target:
                if n in self.top_block and (element or i==len(candidates)-1):
                    # When a DLC upper rank does not exist in the installation,
                    # its exact wrapping behavior is not established.
                    if n in self.dlc and self._dlc(n,s) is not True:
                        out["status"]="unverified"
                        out["missing"].append("dlc_top_rank_unverified:"+n)
                    else:
                        out["status"]="not_found"
                        out["missing"].append("special_top_rank:"+n)
                    return out
                if i==len(candidates)-1:
                    out["missing"].append("special_rank_no_successor:"+n)
                    return out
                if n in self.slides or (wrap and n in self.wrap_slide):
                    out["skipped"].append(n)
                    continue
                out["status"]="unverified"
                out["missing"].append("special_rank_boundary_unverified:"+n)
                return out
            if n in self.nonstandard:
                out["status"]="unverified"
                out["missing"].append("nonstandard_rank_boundary:"+n)
                return out
            unlocked=self._unlock(n,s)
            if unlocked is not True:
                out["candidate"]=n
                out["conditions"].append("unlocked:"+n)
                out["conditions"].append(self.unlocks[n]["condition"])
                if unlocked is False and wrap and n in self.wrap_slide and i+1<len(candidates):
                    out["skipped"].append(n)
                    continue
                if unlocked is False and i==len(candidates)-1 and not self.unlocks[n].get("disputed"):
                    out["status"]="blocked"
                    out["missing"].append("locked_rank_no_successor:"+n)
                else:
                    out["status"]="conditional" if unlocked is None else "unverified"
                    out["missing"].append(("unlock_unreported:" if unlocked is None else "locked_rank_boundary_unverified:")+n)
                return out
            return self._present(out,n,s)
        return out

    def _calculate(self,ingredients,s,mode):
        out=self._newout(ingredients, "special" if mode=="special"else "normal")
        key=frozenset(ingredients)
        if mode=="special":
            result=self.specials.get(key)
            if result is None: return out
            return self._present(out,result,s)
        if key in self.specials:
            out["candidate"]=self.specials[key]
            out["missing"].append("special_mode_required")
            return out
        if len(ingredients)!=2:
            return out
        a,b=(self.by_name[n]for n in ingredients)
        ra,rb=a["arcana"],b["arcana"]
        if ra=="Element" or rb=="Element":
            out["kind"]="element_rank"
            if ra==rb: return out
            demon,element=(b,a) if ra=="Element"else(a,b)
            race=demon["arcana"]
            step=self.rules["element_shifts"].get(race,{}).get(element["name"],0)
            if not step: return out
            ranks=self.ranks[race]
            idx=ranks.index(demon["name"])
            if step>0:
                if idx==len(ranks)-1:
                    out["wrap"]=True
                    options=ranks[:idx]
                else:
                    options=ranks[idx+1:]
            else:
                options=list(reversed(ranks[:idx]))
            if not options: return out
            out["conditions"].append("element_rank_up"if step>0 else "element_rank_down")
            return self._boundary(out,options,s,element=True,wrap=out["wrap"])
        group=self.rules["arcana"].get(ra,{}).get(rb,"-")
        if group=="-": return out
        if group in self.by_name and self.by_name[group]["arcana"]=="Element":
            out["kind"]="same_race_element"
            return self._present(out,group,s)
        ranks=self.ranks.get(group,())
        if not ranks: return out
        threshold=a["level"]+b["level"]+2
        out["threshold"]={"numerator":threshold,"denominator":2}
        idx=next((i for i,n in enumerate(ranks)if 2*self.by_name[n]["level"]>=threshold),len(ranks)-1)
        if 2*self.by_name[ranks[idx]]["level"]<threshold:
            out["conditions"].append("highest_rank_saturation")
        return self._boundary(out,ranks[idx:],s)

    def calculate(self,ingredients,state=None,mode="ordinary"):
        s=self.state(state)
        ingredients=self._checked_names(ingredients,max_count=4)
        if mode not in {"ordinary","special"} or not 2<=len(ingredients)<=4:
            raise ValueError("Invalid fusion request")
        if mode=="ordinary"and len(ingredients)!=2:
            raise ValueError("Ordinary fusion requires two demons")
        return self._calculate(ingredients,s,mode)

    def fuse(self,ingredients,level=None):
        """No generic recipe result: callers must supply explicit state."""
        return None

    def optimize(self,*args,**kwargs):
        raise ValueError("Use SMT IV advanced planning with explicit state")

    def _candidate_pairs(self,target):
        if target in self.special_by_target:
            return []
        r=self.by_name[target]
        return self.element_output_pairs.get(target,()) if r["arcana"]=="Element" else self.pairs_by_race.get(r["arcana"],())

    def _score(self,out,owned):
        names=[n for n in out["ingredients"]if n not in owned]
        return (len(names),sum(self.by_name[n]["level"] for n in names),
                sum(sum(self.by_name[n]["stats"])for n in names),tuple(out["ingredients"]))

    def _recipe_candidates(self,target,s,mode=None,lineage=(),owned=frozenset(),include_blocked=False):
        if target in self.special_by_target:
            raw=(self._calculate(self.special_by_target[target],s,"special"),)
        else:
            raw=(self._calculate(pair,s,"ordinary")for pair in self._candidate_pairs(target))
        out=[]
        ancestors=set(lineage)
        base=self.by_name[target]["level"]
        for result in raw:
            # Unknown alternate rank not a valid reverse result, even if its
            # nominal candidate was this target.
            if result["result"]!=target or result["status"] not in ({"available","conditional","blocked"}if include_blocked else {"available","conditional"}):
                continue
            if ancestors and any(n in ancestors and n not in owned for n in result["ingredients"]):
                continue
            if mode=="progression" and any(n not in owned and self.by_name[n]["level"]>=base for n in result["ingredients"]):
                continue
            out.append(result)
        return sorted(out,key=lambda r:self._score(r,owned))

    def reverse(self,target,state=None,offset=0,limit=50,*,mode=None,route_mode=None,lineage=None,owned=(),include_blocked=False):
        s=self.state(state)
        self._checked_names([target])
        own=frozenset(self._checked_names(owned))
        ancestors=self._checked_names(lineage or ())
        if ancestors and ancestors[-1]!=target:
            raise ValueError("Invalid route lineage")
        if mode is not None and route_mode is not None and mode!=route_mode:
            raise ValueError("Conflicting route policies")
        mode=mode or route_mode
        if mode not in {None,"progression","classic"} or type(offset)is not int or type(limit)is not int or not 0<=offset<=1_000_000 or not 1<=limit<=100 or type(include_blocked)is not bool:
            raise ValueError("Invalid reverse paging")
        rows=self._recipe_candidates(target,s,mode,ancestors,own,include_blocked)
        return dict(recipes=rows[offset:offset+limit],total=len(rows),offset=offset,limit=limit,
                    truncated=False,next_offset=offset+limit if offset+limit<len(rows)else None,
                    basis="base_levels",source_ids=list(self.source_ids),mode=mode or "classic")

    @staticmethod
    def _usable(out):
        return out["status"]=="available" or (out["status"]=="conditional" and set(out["missing"])<=LEVEL_REASONS)

    def _leaf_allowed(self,n,s):
        r=self.by_name[n]
        return (r["smt4"]["acquisition"] in {"ordinary","scout_only"} and self._unlock(n,s)is True and
                self._dlc(n,s)is True)

    def _all_verified(self,s):
        # Full reverse graph used for planning is reconstructed within the
        # request. State-dependent lists are never shared between accounts.
        rec={n:[]for n in self.by_name}
        consumers=defaultdict(list)
        for target in self.by_name:
            # The target-specific pool re-evaluates the same race repeatedly.
            # Build the graph below in a single traversal instead.
            if target not in self.special_by_target: continue
            out=self._calculate(self.special_by_target[target],s,"special")
            if self._usable(out):
                p=Recipe(target,tuple(out["ingredients"]),"special",self.by_name[target]["condition"])
                rec[target].append(p)
                for n in p.ingredients:consumers[n].append(p)
        for pool in (*self.pairs_by_race.values(),*self.element_output_pairs.values()):
            for pair in pool:
                out=self._calculate(pair,s,"ordinary")
                if not self._usable(out): continue
                z=out["result"]
                p=Recipe(z,pair,"normal",self.by_name[z]["condition"])
                rec[z].append(p)
                for n in pair:consumers[n].append(p)
        for rows in rec.values():
            rows.sort(key=lambda r:(sum(self.by_name[n]["level"]for n in r.ingredients),r.ingredients))
        return rec,consumers

    def plan(self,target,state=None,owned=(),mode="progression"):
        s=self.state(state)
        self._checked_names([target])
        own=set(self._checked_names(owned))
        if mode not in {"classic","progression"}: raise ValueError("Invalid plan mode")
        if any(self._dlc(n,s)is False for n in own):
            raise ValueError("Owned DLC demon not enabled")
        if target in own:
            return dict(status="found",target=target,mode=mode,steps=[],missing=[],operations=0,assumptions=["already_owned"],source_ids=list(self.source_ids))
        recipes,consumers=self._all_verified(s)
        rows={n:dict(r,special=not self._leaf_allowed(n,s)or n==target)for n,r in self.by_name.items()}
        try:
            p=optimize_plan(rows,recipes,consumers,target,own,mode)
        except (ValueError,RecursionError):
            return dict(status="incomplete",target=target,mode=mode,steps=[],missing=[target],operations=0,
                        assumptions=["no_verified_acyclic_route_under_selected_state"],source_ids=list(self.source_ids))
        # Never publish a huge expansion, or silently truncate a route.
        if len(p.steps)>256 or len(p.missing)>1024:
            return dict(status="incomplete",target=target,mode=mode,steps=[],missing=[target],operations=0,
                        assumptions=["bounded_route_exceeds_output_limit"],source_ids=list(self.source_ids))
        steps=[self._calculate(r.ingredients,s,"special" if r.kind=="special"else "ordinary")for r in p.steps]
        if any(not self._usable(x) or x["result"]!=r.result for x,r in zip(steps,p.steps)):
            raise ValueError("Route failed replay")
        needs=sorted({m for x in steps for m in x["missing"]})
        return dict(status="incomplete"if needs else "found",target=target,mode=mode,steps=steps,missing=p.missing,
                    missing_conditions=needs,operations=len(steps),source_ids=list(self.source_ids),
                    assumptions=["unowned_leaves_require_separate_acquisition","owned_species_can_be_recalled_between_occurrences"])

    def _checked_skills(self,names,*,max_count=8):
        if not isinstance(names,(tuple,list,set,frozenset)) or len(names)>max_count or any(not isinstance(n,str)or n not in self.skills for n in names)or len(set(names))!=len(names):
            raise ValueError("Unknown or duplicate skill")
        return list(names)

    def _native(self,n,level):
        return [k for k,l in self.by_name[n]["skills"].items() if l<=level]

    def _donor(self,d,s):
        if not isinstance(d,dict) or set(d)-{"name","level","skills"}:
            raise ValueError("Invalid donor")
        n=d.get("name")
        self._checked_names([n])
        row=self.by_name[n]
        level=d.get("level")
        basis=[]
        if level is None:
            level=row["level"]
            basis.append("base_level_assumed")
        if type(level)is not int or not row["level"]<=level<=99:
            raise ValueError("Invalid donor level")
        names=d.get("skills")
        if names is None:
            names=self._native(n,level)
            basis.append("native_skills_assumed")
            if len(names)>s.skill_slots:
                raise ValueError("Supply actual retained skills: native history exceeds available slots")
        names=self._checked_skills(names,max_count=s.skill_slots)
        if not names:raise ValueError("A demon must have at least one held skill")
        if any(self._dlc_skill(k,s)is False for k in names):
            raise ValueError("DLC skill not enabled")
        # A manually supplied nonnative skill is a statement of actual held skill,
        # not a claim that the ordinary acquisition route can create that donor.
        return {"name":n,"level":level,"skills":names,"assumptions":basis}

    def inheritance(self,ingredients,target,state=None,mode="ordinary",selected=()):
        s=self.state(state)
        self._checked_names([target])
        if not isinstance(ingredients,(tuple,list)) or not 2<=len(ingredients)<=4:
            raise ValueError("Invalid donors")
        donors=[self._donor(d,s)for d in ingredients]
        pair=tuple(d["name"]for d in donors)
        out=self.calculate(pair,s,mode)
        picked=self._checked_skills(selected,max_count=s.skill_slots)
        native={k for k,l in self.by_name[target]["skills"].items()if l==0}
        present=set().union(*(set(d["skills"])for d in donors))
        eligible=sorted(k for k in native|{k for k in present if self.skills[k]["smt4"]["demon_inheritable"]} if self._dlc_skill(k,s)is not False)
        blocked=sorted(present-set(eligible))
        result=dict(status=out["status"],result=out["result"],target=target,ingredients=list(pair),kind=out["kind"],
                    donor_instances=donors,eligible=eligible if out["result"]==target else [],
                    blocked=blocked if out["result"]==target else [],selected=picked,
                    skill_slots=s.skill_slots,native=sorted(native),minimum_selection=1,
                    source_ids=["smt4-whisper","smt4-ore-skills","smt4-apps"],
                    conditions=list(out["conditions"]),missing=list(out["missing"]),
                    assumptions=["manual_selection_can_replace_native_skills"])
        if out["result"]!=target:
            result["status"]="blocked"
            result["missing"].append("ingredients_do_not_make_target_under_state")
        elif any(k not in eligible for k in picked):
            result["status"]="blocked"
            result["missing"].append("selected_skill_not_eligible")
        elif any(self._dlc_skill(k,s)is None for k in picked) and result["status"]!="blocked":
            result["status"]="conditional"
            result["missing"].extend("dlc_skill_unreported:"+k for k in picked if self._dlc_skill(k,s)is None)
        elif not picked:
            result["status"]="conditional" if out["status"]!="blocked"else "blocked"
            result["missing"].append("select_at_least_one_skill")
        return result

    def evolution(self,name,level,state=None,skills=None,level_up_confirmed=None,already_owned=None):
        s=self.state(state)
        self._checked_names([name])
        if type(level)is not int or not self.by_name[name]["level"]<=level<=99:
            raise ValueError("Invalid demon level")
        if skills is not None:self._checked_skills(skills,max_count=s.skill_slots)
        if level_up_confirmed not in (None,True,False)or already_owned not in (None,True,False):
            raise ValueError("Invalid evolution flags")
        r=self.rules["evolutions"].get(name)
        out=dict(status="not_found",name=name,result=None,minimum_level=None,reported_levels=[],result_base_level=None,
                 retained_skills=None,conditions=[],missing=[],source_ids=["smt4-evolution","smt4-evolution-2"],
                 assumptions=["no_protagonist_level_gate","retained_stats_and_skills_not_simulated"])
        if not r:return out
        z=r["result"]
        out.update(result=z,minimum_level=r["level"],reported_levels=r["reported_levels"],
                   result_base_level=self.by_name[z]["level"], conditions=["level_up","result_not_already_in_stock"])
        if level<min(r["reported_levels"]):
            out["status"]="blocked";out["missing"].append("minimum_level")
        elif level<r["level"]:
            out["status"]="unverified";out["missing"].append("disputed_evolution_threshold")
        elif level_up_confirmed is False or already_owned is True:
            out["status"]="blocked"
            if level_up_confirmed is False:out["missing"].append("level_up")
            if already_owned is True:out["missing"].append("result_already_in_stock")
        elif level_up_confirmed is None or already_owned is None:
            out["status"]="conditional"
            if level_up_confirmed is None:out["missing"].append("level_up_unreported")
            if already_owned is None:out["missing"].append("result_stock_unreported")
        else:
            out["status"]="available"
        return out

    def whisper(self,name,level,skills=None,whispered=False,flynn_skills=(),event_ready=None,state=None):
        s=self.state(state)
        self._checked_names([name])
        d=self._donor({"name":name,"level":level,"skills":skills},s)
        if type(whispered)is not bool or event_ready is not None and type(event_ready)is not bool:
            raise ValueError("Invalid Whisper flag")
        flynn=set(self._checked_skills(flynn_skills,max_count=8))
        actual=set(d["skills"])
        next_learning=[l for k,l in self.by_name[name]["skills"].items()if k not in actual and l>d["level"]]
        eligible=sorted(k for k in actual if self.skills[k]["smt4"]["flynn_inheritable"])
        boostable=sorted(flynn.intersection(eligible))
        out=dict(status="conditional",name=name,level=d["level"],eligible=eligible,boostable=boostable,
                 next_level=max(next_learning)if next_learning else (d["level"]+1 if d["level"]<99 else None),
                 blocked=sorted(actual-set(eligible)),conditions=["one_whisper_event_per_demon_instance"],
                 missing=[],source_ids=["smt4-whisper","smt4-ore-skills"],
                 assumptions=d["assumptions"]+["passive_skills_excluded","exact_skill_boost_cap_unverified"])
        if whispered:
            out["status"]="blocked";out["missing"].append("whisper_already_consumed")
        elif event_ready is True and not next_learning:
            if any(self._dlc_skill(k,s)is None for k in eligible):
                out["status"]="conditional";out["missing"].extend("dlc_skill_unreported:"+k for k in eligible if self._dlc_skill(k,s)is None)
            else:
                out["status"]="available"
        elif event_ready is True:
            out["status"]="unverified";out["missing"].append("future_native_skills_remain")
        elif next_learning:
            out["missing"].append("complete_native_learning")
        else:
            out["missing"].append("whisper_event_not_confirmed")
            out["assumptions"].append("already_learned_native_whisper_delay_one_or_two_levels")
        return out

    def plan_build(self,target,skills,state=None,owned=(),mode="progression"):
        from .smt4_build import build_plan
        return build_plan(self,target,skills,state,owned,mode)
