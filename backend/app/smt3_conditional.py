"""State-local SMT III conditional fusion; no inferred post-sacrifice XP curve."""
from itertools import combinations
from functools import lru_cache


class ConditionalFusion:
    def __init__(self, base, advanced_rules):
        self.base = base
        self.rules = advanced_rules
        self.names = base.by_name
        self.unlocks = advanced_rules["unlocks"]
        self.fiends = {(r["race"], p): r["name"] for r in advanced_rules["fiends"] for p in r["phases"]}
        self.conflicts = {frozenset(x) for x in advanced_rules["curse_conflicts"]}
        self.fixed = {frozenset(x["pair"]): x for x in advanced_rules["fixed_sacrifices"]}
        self.race_special = {x["base"]: x for x in advanced_rules["race_sacrifices"]}
        self.saka_pairs = {frozenset(p) for p in advanced_rules["sakahagi"]["element_pairs"]}
        self.ordered = sorted(self.names, key=lambda n: (self.names[n]["level"], n))
        self.pairs = sorted(combinations(self.ordered, 2), key=lambda p: (sum(self.names[n]["level"] for n in p), p))
        self.source_ids = list(advanced_rules["sources"])

    def _available_rank(self, race, unlocked):
        return [r for r in self.base.ranks.get(race, []) if unlocked is None or r["name"] not in self.unlocks or r["name"] in unlocked]

    def _pair(self, pair, cursed, unlocked):
        a,b = (self.names[n] for n in pair)
        ra,rb = a["arcana"],b["arcana"]
        key=frozenset(pair)
        if key in self.base.specials:
            if cursed:
                return None,None,"unverified",None
            return self.base.specials[key],None,"special",None
        if key in self.base.mitamas:
            return self.base.mitamas[key],None,"mitama_pair",None
        if "Mitama" in (ra,rb):
            return None,None,"no_recipe",None
        if "Element" in (ra,rb):
            d,e=(b,a) if ra=="Element" else (a,b)
            if not cursed and key in self.saka_pairs and (unlocked is None or "Sakahagi" in unlocked):
                return "Sakahagi",None,"special",None
            step=self.base.rules["element_shifts"].get(d["arcana"],{}).get(e["name"])
            if not step:
                return None,None,"no_recipe",None
            if cursed: step=-step
            if d["arcana"]=="Fiend":
                return None,None,"unverified",None
            ranks=self._available_rank(d["arcana"],unlocked)
            opts=[r for r in ranks if (r["level"]-d["level"])*step>0]
            if not opts:
                return None,None,"no_recipe",None
            return (opts[0] if step>0 else opts[-1])["name"],d["arcana"],"element_rank",None
        if cursed and frozenset((ra,rb)) in self.conflicts:
            return None,None,"unverified",None
        # The independent Fiend-material rule maps Fiend to Tyrant; do not
        # substitute when an original chart cell is explicitly withheld.
        chart=self.rules["curse_chart"] if cursed else self.base.rules["arcana"]
        race=chart.get(ra,{}).get(rb)
        if not race and "Fiend" in (ra,rb):
            return None,None,"unverified",None
        if not race:
            return None,None,"no_recipe",None
        if race in self.names and self.names[race]["arcana"]=="Element":
            return (None,None,"no_recipe",None) if cursed else (race,None,"same_race_element",None)
        ranks=self._available_rank(race,unlocked)
        total=a["level"]+b["level"]
        if cursed and race==self.rules["sakahagi"]["race"] and (unlocked is None or "Sakahagi" in unlocked):
            lo,hi=self.rules["sakahagi"]["threshold"]
            if lo<=total//2+1<=hi and 2*lo<=total+2<=2*hi:
                return "Sakahagi",race,"special",total
            if lo<=total//2+1<=hi or 2*lo<=total+2<=2*hi:
                return None,race,"unverified",total
        if not ranks:
            return None,race,"no_recipe",total
        floor=next((r for r in ranks if r["level"]>=total//2+1),ranks[-1])
        exact=next((r for r in ranks if 2*r["level"]>=total+2),ranks[-1])
        if not cursed and key=={"Pixie","Sudama"}: floor=exact=self.names["Isora"]
        if floor!=exact: return None,race,"unverified",total
        return exact["name"],race,"normal",total

    def calculate(self, ingredients, *, cursed=False, phase=0, deathstones=0, defeated=None,
                  sacrifice=None, protagonist_level=None, unlocked=None, material_levels=None,
                  sacrifice_xp=None, sacrifice_unlocked=None, new_game_plus=False):
        pair=tuple(ingredients)
        if len(pair)==3 and sacrifice is None: pair,sacrifice=pair[:2],pair[2]
        if len(pair)!=2 or len(set(pair))!=2 or any(n not in self.names for n in pair):
            raise ValueError("two distinct known primary ingredients required")
        if sacrifice is not None and (sacrifice not in self.names or sacrifice in pair):
            raise ValueError("distinct known sacrifice required")
        if type(phase) is not int or not 0<=phase<=8 or type(deathstones) is not int or not 0<=deathstones<=999:
            raise ValueError("invalid phase or Deathstone count")
        if protagonist_level is not None and (type(protagonist_level) is not int or not 1<=protagonist_level<=255):
            raise ValueError("invalid protagonist level")
        if sacrifice_xp is not None and (type(sacrifice_xp) is not int or not 0<=sacrifice_xp<=2**31-1 or sacrifice is None):
            raise ValueError("invalid sacrifice experience")
        all_names=pair+((sacrifice,) if sacrifice else ())
        state=dict(cursed=bool(cursed),phase=phase,deathstones=deathstones,
                   defeated=None if defeated is None else sorted(defeated),
                   unlocked=None if unlocked is None else sorted(unlocked),
                   protagonist_level=protagonist_level,sacrifice_unlocked=sacrifice_unlocked,
                   new_game_plus=new_game_plus, sacrifice_xp=sacrifice_xp)
        out=dict(status="no_recipe",result=None,ingredients=list(pair),sacrifice=sacrifice,
                 cursed=bool(cursed),phase=phase,kind=None,result_base_level=None,result_level=None,
                 deathstones_used=0,conditions=[],missing=[],assumptions=[],source_ids=self.source_ids,
                 level_check="not_applicable",xp_gain=None,state=state)
        if material_levels is not None:
            vals=[material_levels.get(n) for n in all_names] if isinstance(material_levels,dict) else list(material_levels)
            if len(vals)!=len(all_names) or any(v is not None and (type(v) is not int or v<self.names[n]["level"] or v>255) for n,v in zip(all_names,vals)):
                raise ValueError("invalid material levels")
            out["material_levels"]=vals
            state["material_levels"]=vals
            out["assumptions"].append("species_uses_base_levels_not_current_levels")
        if sacrifice:
            out["conditions"].extend(["full_kagutsuchi","sacrifice_after_ginza"])
            if phase!=8: out["missing"].append("full_kagutsuchi")
            if sacrifice_unlocked is False: out["missing"].append("sacrifice_after_ginza")
            elif sacrifice_unlocked is None: out["assumptions"].append("sacrifice_unlock_unreported")
        result,race,kind,total=self._pair(pair,cursed,unlocked)
        fixed=self.fixed.get(frozenset(pair))
        if sacrifice and fixed and fixed["sacrifice"]==sacrifice:
            if cursed:
                out.update(status="unverified",kind="special_sacrifice")
                out["missing"].append("cursed_fixed_sacrifice_priority_unverified")
                return out
            result,kind=fixed["result"],"special_sacrifice"
            if fixed.get("hd_order"): out["assumptions"].append("alternate_sacrifice_order_hd_observed")
        elif sacrifice and any(set(all_names)==set(x["pair"]+[x["sacrifice"]]) for x in self.rules["fixed_sacrifices"]):
            out.update(status="unverified",kind="special_sacrifice")
            out["missing"].append("alternate_sacrifice_order_unverified")
            return out
        elif sacrifice and kind=="normal" and not cursed:
            special=self.race_special.get(result)
            if special and special["sacrifice_race"]=="Tyrant" and self.names[sacrifice]["arcana"]=="Fiend":
                out.update(status="unverified",kind="special_sacrifice")
                out["missing"].append("fiend_as_tyrant_sacrifice_unverified")
                return out
            if special and self.names[sacrifice]["arcana"]==special["sacrifice_race"]:
                result,kind=special["result"],"special_sacrifice"
        m=self.rules["metatron"]
        if sacrifice and m["primary"] in pair and self.names[sacrifice]["arcana"]=="Fiend" and any(self.names[n]["arcana"] in m["other_races"] for n in pair if n!=m["primary"]):
            out.update(status="unverified",kind="special_sacrifice")
            out["missing"].append("fiend_as_tyrant_sacrifice_unverified")
            return out
        if sacrifice and m["primary"] in pair and self.names[sacrifice]["arcana"]==m["sacrifice_race"] and any(self.names[n]["arcana"] in m["other_races"] for n in pair if n!=m["primary"]):
            if cursed:
                out.update(status="unverified",kind="special_sacrifice")
                out["missing"].append("cursed_fixed_sacrifice_priority_unverified")
                return out
            result,kind=m["result"],"special_sacrifice"
        if kind=="unverified" and not (race and (not cursed or self.rules.get("curse_fiend_verified")) and deathstones and self.fiends.get((race,phase)) and (defeated is None or self.fiends[(race,phase)] in defeated)):
            out.update(status="unverified",kind=kind)
            out["missing"].append("source_disagreement_or_interaction_unverified")
            return out
        # Fiend override is based on output race rather than level. The
        # documented full-moon Element-sacrifice interaction remains withheld.
        candidate=self.fiends.get((race,phase))
        if cursed and deathstones and not self.rules.get("curse_fiend_verified"):
            normal_race=self.base.rules["arcana"].get(self.names[pair[0]]["arcana"],{}).get(self.names[pair[1]]["arcana"])
            other=self.fiends.get((normal_race,phase))
            if candidate or other:
                out.update(status="unverified",kind="conditional")
                out["missing"].append("curse_fiend_precedence_unverified")
                return out
        if kind=="element_rank" and sacrifice and deathstones and phase==8 and result and self.names[result]["arcana"] in {"Night","Tyrant"} and not self.rules.get("element_sacrifice_fiend_verified"):
            out.update(status="unverified",kind="conditional")
            out["missing"].append("element_sacrifice_fiend_precedence_unverified")
            return out
        if candidate and deathstones and (kind in {"normal","unverified"} or kind=="element_rank" and sacrifice and phase==8 and self.rules.get("element_sacrifice_fiend_verified")):
            if defeated is None or candidate in defeated:
                if any(self.names[n]["arcana"]=="Fiend" for n in all_names):
                    out["missing"].append("fiend_material_cannot_create_fiend")
                    return out
                result,kind=candidate,"fiend"
                out["deathstones_used"]=1
                out["conditions"].extend(["deathstone","defeated:"+candidate,"kagutsuchi_phase:"+str(phase)])
                if defeated is None: out["assumptions"].append("fiend_defeat_unreported")
        if not result or result in all_names:
            return out
        out.update(result=result,kind=kind,result_base_level=self.names[result]["level"])
        if result in self.unlocks:
            out["conditions"].append("unlocked:"+result)
            out["conditions"].append(self.unlocks[result])
            if unlocked is not None and result not in unlocked: out["missing"].append("unlocked:"+result)
            elif unlocked is None: out["assumptions"].append("unlock_unreported:"+result)
        if result in self.base.nonstandard and kind not in {"special","special_sacrifice","fiend"} and result not in self.base.event_barriers:
            return dict(out,status="no_recipe",result=None,result_base_level=None)
        if sacrifice and kind in {"mitama_pair","same_race_element"} and not self.rules.get("special_arity_sacrifice_verified"):
            out["missing"].append("sacrifice_result_interaction_unverified")
            out["status"]="unverified"
            return out
        lvl=out["result_base_level"]
        if sacrifice:
            if sacrifice_xp is None:
                out["assumptions"].append("earned_sacrifice_xp_unreported")
            else:
                out["xp_gain"]={"numerator":3*sacrifice_xp,"denominator":2,
                                "floor":3*sacrifice_xp//2,"ceil":(3*sacrifice_xp+1)//2}
            out["result_level"]=lvl if sacrifice_xp==0 else None
        else: out["result_level"]=lvl
        if not new_game_plus:
            if protagonist_level is None:
                out["level_check"]="unreported"
                out["assumptions"].append("protagonist_level_unreported")
            elif lvl>protagonist_level:
                out["missing"].append("protagonist_level")
                out["level_check"]="blocked"
            elif out["result_level"] is None:
                out["level_check"]="unverified"
                out["assumptions"].append("post_sacrifice_level_curve_unverified")
            else: out["level_check"]="passed"
        out["status"]="blocked" if out["missing"] else "found"
        return out

    @lru_cache(maxsize=12)
    def _pair_index(self,cursed,unlocked):
        # This stores one small pair-state index, not a Cartesian triple table.
        return tuple((p,*self._pair(p,cursed,unlocked)) for p in self.pairs)

    def recipes_for(self,target,*,cursed=False,phase=0,deathstones=0,defeated=None,
                    unlocked=None,protagonist_level=None,include_sacrifice=True,limit=200,
                    offset=0,mode="classic",owned=(),lineage=(),sacrifice_unlocked=None,
                    new_game_plus=False,sacrifice_xp=None,preferred=False):
        if target not in self.names: raise ValueError("unknown target")
        if type(limit) is not int or not 1<=limit<=200 or type(offset) is not int or not 0<=offset<=1000000:
            raise ValueError("invalid pagination")
        if mode not in {"classic","progression"}: raise ValueError("invalid mode")
        if type(phase) is not int or not 0<=phase<=8 or type(deathstones) is not int or not 0<=deathstones<=999:
            raise ValueError("invalid state")
        owned=set(owned); forbidden=set(lineage)|{target}
        unlocked=None if unlocked is None else frozenset(unlocked)
        defeated=None if defeated is None else frozenset(defeated)
        def eligible(n):
            return n in owned or (n not in forbidden and (mode=="classic" or self.names[n]["level"]<self.names[target]["level"]))
        rows=[]; total=0; best=None; best_cost=None
        def add(recipe):
            nonlocal total,best,best_cost
            if preferred:
                materials=[*recipe["ingredients"], *([recipe["sacrifice"]] if recipe["sacrifice"] else [])]
                missing=[n for n in materials if n not in owned]
                cost=(len(missing), sum(self.names[n]["level"] for n in missing),
                      sum(sum(self.names[n]["stats"]) for n in missing),
                      recipe["deathstones_used"], bool(recipe["sacrifice"]), tuple(materials))
                if best_cost is None or cost < best_cost:
                    best_cost,best=cost,recipe
            elif offset<=total<offset+limit:
                rows.append(recipe)
            total+=1
        args=dict(cursed=cursed,phase=phase,deathstones=deathstones,defeated=defeated,unlocked=unlocked,
                  protagonist_level=protagonist_level,sacrifice_unlocked=sacrifice_unlocked,new_game_plus=new_game_plus)
        for pair,result,race,kind,_ in self._pair_index(cursed,unlocked):
            if not all(map(eligible,pair)): continue
            possible=result==target or self.fiends.get((race,phase))==target
            if possible:
                direct=self.calculate(pair,**args)
                if direct["status"]=="found" and direct["result"]==target:
                    add(direct)
            if not include_sacrifice or phase!=8 or sacrifice_unlocked is False: continue
            f=self.fixed.get(frozenset(pair))
            rs=self.race_special.get(result)
            special=bool(f and f["result"]==target or rs and rs["result"]==target or target==self.rules["metatron"]["result"] and self.rules["metatron"]["primary"] in pair)
            if not possible and not special: continue
            for third in self.ordered:
                if third in pair or not eligible(third): continue
                if not possible and f and f["result"]==target and third!=f["sacrifice"] and not (rs and rs["result"]==target): continue
                advanced=self.calculate(pair,sacrifice=third,sacrifice_xp=sacrifice_xp,**args)
                if advanced["status"]=="found" and advanced["result"]==target:
                    add(advanced)
        if preferred and best is not None: rows=[best]
        return dict(status="found" if total else "not_found",target=target,recipes=rows,total=total,
                    offset=offset,limit=limit,truncated=(not preferred and offset+len(rows)<total),mode=mode,
                    source_ids=self.source_ids,scope="state_local_verified_species_only")
