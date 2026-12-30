"""Source-bounded SMT III Nocturne evolution and Mitama enhancement.

This module evaluates acquisition conditions, not arbitrary experience/skill
inheritance. It never writes to the player's collection or database.
"""
STAT_NAMES = ("strength", "magic", "vitality", "agility", "luck")


def _level(value, label, optional=False):
    if optional and value is None:
        return None
    if type(value) is not int or not 1 <= value <= 255:
        raise ValueError(f"{label} must be an integer in 1..255")
    return value


def _vector(value, label, minimum=0, optional=False):
    if optional and value is None:
        return None
    if not isinstance(value, (tuple, list)) or len(value) != 5:
        raise ValueError(f"{label} must contain five stats")
    if any(type(x) is not int or not minimum <= x <= 40 for x in value):
        raise ValueError(f"{label} values must be integers in {minimum}..40")
    return list(value)


def _condition(code, met, **details):
    return {"code": code, "met": met, **details}


def _status(conditions):
    if any(c["met"] is False for c in conditions):
        return "blocked"
    if any(c["met"] is None for c in conditions):
        return "conditional"
    return "eligible"


class EvolutionMitama:
    def __init__(self, base, rules):
        self.by_name = base.by_name
        self.evolutions = {}
        self.reverse = {}
        for row in rules["evolutions"]:
            origin, result = row["origin"], row["result"]
            if origin not in self.by_name or result not in self.by_name or origin == result or origin in self.evolutions:
                raise ValueError("Invalid evolution species")
            if row["origin_min_level"] < self.by_name[origin]["level"] or row["protagonist_min_level"] != self.by_name[result]["level"] - 4:
                raise ValueError("Invalid evolution thresholds")
            self.evolutions[origin] = dict(row)
            self.reverse.setdefault(result, []).append(dict(row))
        for origin in self.evolutions:
            seen, node = set(), origin
            while node in self.evolutions:
                if node in seen:
                    raise ValueError("Evolution cycle")
                seen.add(node)
                node = self.evolutions[node]["result"]
        self.mitama = rules["mitama"]
        expected = {"Ara Mitama":[0,3],"Nigi Mitama":[1,4],
                    "Kusi Mitama":[2,3],"Saki Mitama":[2,4]}
        if self.mitama["affected_stats"] != expected or self.mitama["stat_cap"] != 40 or self.mitama["cap_multiplier"] != 2 or self.mitama["boost_fraction"] != [1,5]:
            raise ValueError("Unsupported Mitama model")

    def _entity(self, name):
        if name not in self.by_name:
            raise ValueError("Unknown Nocturne demon")
        return self.by_name[name]

    def requirements(self, target):
        self._entity(target)
        return [dict(row, result_base_level=self.by_name[target]["level"],
            kind="evolution", requires_level_up=True,
            limits=["Actual final level/EXP and retained skills are not calculated."])
            for row in self.reverse.get(target, [])]

    def evolve(self, origin, current_level, protagonist_level=None, *,
               unlocked=None, level_up_confirmed=None, already_owned=None):
        entity = self._entity(origin)
        current_level = _level(current_level, "current_level")
        protagonist_level = _level(protagonist_level, "protagonist_level", True)
        if current_level < entity["level"]:
            raise ValueError("current_level below base level")
        for value in (level_up_confirmed, already_owned):
            if value is not None and type(value) is not bool:
                raise ValueError("Expected boolean or null")
        if unlocked is not None and (isinstance(unlocked, str) or not isinstance(unlocked, (list, tuple, set, frozenset))):
            raise ValueError("unlocked must contain explicitly unlocked result demon names")
        row = self.evolutions.get(origin)
        if row is None:
            return dict(kind="evolution", status="unsupported", origin=origin, result=None,
                        conditions=[], source_ids=[], limits=["No verified evolution rule."])
        target = self.by_name[row["result"]]
        origin_min = row["origin_min_level"]
        allowed_origin = current_level >= origin_min
        if current_level in row.get("disputed_origin_levels", []):
            allowed_origin = None
        # The source provides base-level -4 and an over-level example. Actual
        # result level can differ because transferred EXP is not modeled.
        mc_min = max(target["level"], current_level) - 4
        allowed_mc = protagonist_level >= mc_min if protagonist_level is not None else None
        if protagonist_level in row.get("disputed_protagonist_levels", []) and current_level <= target["level"]:
            allowed_mc = None
        checks = [_condition("origin_level", allowed_origin, actual=current_level, required=origin_min),
                  _condition("protagonist_level", allowed_mc, actual=protagonist_level, required=mc_min),
                  _condition("level_up_event", level_up_confirmed)]
        gate = row.get("required_unlock")
        if gate:
            checks.append(_condition("required_unlock", gate in unlocked if unlocked is not None else None,
                            required=gate, detail=row.get("required_unlock_note")))
        if already_owned is True:
            # Evidence for generic fusion uniqueness doesn't establish that
            # every evolution event has identical duplicate handling.
            checks.append(_condition("result_already_in_party", None, actual=True))
        if current_level > target["level"]:
            checks.append(_condition("overlevel_experience", None, actual=current_level,
                        minimum_protagonist_level=mc_min))
        return dict(kind="evolution", status=_status(checks), origin=origin, result=row["result"],
            current_level=current_level, protagonist_level=protagonist_level,
            origin_min_level=origin_min, protagonist_min_level=mc_min,
            result_base_level=target["level"], result_level=None,
            required_unlock=gate, conditions=checks, source_ids=list(row["source_ids"]),
            limits=["Requires an actual qualifying level-up and player acceptance.",
                    "Final level and EXP depend on actual history; skill and stat carry-over are not calculated.",
                    "Guide-based model, not an in-game save verification."])

    def enhance(self, target, mitama, current_stats, accumulated_growth=None, incense=None, *,
                natural_stats=None, initial_stats=None, current_level=None, protagonist_level=None):
        entity = self._entity(target)
        self._entity(mitama)
        current = _vector(current_stats, "current_stats", 1)
        natural = _vector(natural_stats, "natural_stats", 1, True)
        initial = _vector(initial_stats, "initial_stats", 1, True)
        growth = _vector(accumulated_growth, "accumulated_growth", 0, True)
        incense = _vector(incense, "incense", 0, True)
        current_level = _level(current_level, "current_level", True)
        protagonist_level = _level(protagonist_level, "protagonist_level", True)
        if current_level is not None and current_level < entity["level"]:
            raise ValueError("current_level below base level")
        result = dict(kind="mitama", target=target, mitama=mitama, result=target,
                      before=current, current_level=current_level, protagonist_level=protagonist_level,
                      source_ids=list(self.mitama["source_ids"]),
                      limits=["No level/EXP change or optional skill transfer is modeled.",
                              "Natural stats exclude all previous Mitama bonuses.",
                              "Guide-based model, not an in-game save verification."])
        if mitama not in self.mitama["affected_stats"] or entity["arcana"] in {"Mitama", "Element"}:
            return dict(result, status="unsupported", conditions=[], after=None,
                        stat_changes=[], limits=result["limits"]+["Target or ingredient combination not established."])
        if (growth is None) != (incense is None):
            # Reject incomplete history only for computation, not the action.
            computed = None
        elif growth is not None:
            computed = [min(40,b+g+i) for b,g,i in zip(initial or entity["stats"], growth, incense)]
        else:
            computed = None
        if natural is not None and computed is not None and natural != computed:
            raise ValueError("natural_stats conflicts with growth/incense history")
        natural = natural if natural is not None else computed
        if natural is not None and any(not n <= c <= min(40,n*2) for n,c in zip(natural,current)):
            raise ValueError("Current and natural stats conflict with Mitama cap")
        checks = [_condition("natural_stat_history", True if natural is not None else None)]
        if current_level is not None and protagonist_level is not None and current_level > protagonist_level:
            checks.append(_condition("above_protagonist_level", None, actual=current_level,
                                    protagonist_level=protagonist_level))
        affected = self.mitama["affected_stats"][mitama]
        changes, after_min, after_max = [], current[:], current[:]
        for index in affected:
            c = current[index]
            # For unknown history, enumerate feasible natural stats, rather
            # than incorrectly using displayed stats or assuming no prior boost.
            possibilities = [natural[index]] if natural is not None else list(range((c+1)//2, c+1))
            candidates = []
            for n in possibilities:
                cap = min(40,2*n)
                # +20% floor observed on natural14 and15; minimum at <5 unverified.
                increments = [n//5] if n >= 5 else [0,1]
                for delta in increments:
                    candidates.append(min(cap,c+delta))
            lo,hi=min(candidates),max(candidates)
            after_min[index],after_max[index]=lo,hi
            if lo != hi and natural is not None:
                checks.append(_condition("low_stat_rounding", None, stat=STAT_NAMES[index]))
            changes.append(dict(stat=STAT_NAMES[index], before=c, after=lo if lo==hi else None,
                after_min=lo,after_max=hi,natural=natural[index] if natural is not None else None,
                cap=min(40,2*natural[index]) if natural is not None else None,
                delta_min=lo-c,delta_max=hi-c))
        return dict(result, status=_status(checks), conditions=checks, natural_stats=natural,
                    after=after_min if after_min==after_max else None,
                    after_min=after_min,after_max=after_max,stat_changes=changes,
                    cap=40,cap_multiplier=2,boost_fraction=[1,5])
