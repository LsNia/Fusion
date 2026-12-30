"""Source-scoped SMT III skill inheritance (Maniax/Chronicle/HD).
The caller replays conditional fusion state before invoking conditional mode.
No probabilities, random mutations or unverified acquisition are asserted.
"""
class NocturneInheritance:
    def __init__(self, base, skills, rules):
        self.base = base
        self.rules = rules
        self.masks = rules["body_masks"]
        self.skill_rules = rules["skill_rules"]
        self.skill_names = frozenset(self.skill_rules)
        self.variants = rules["variants"]
        self.source_ids = rules["source_ids"]
        self.selection = rules["selection"]
        if rules["schema"] != 1 or set(self.masks) != set(base.by_name):
            raise ValueError("Invalid SMT III inheritance roster")
        canonical = {r["name"] for r in skills}
        if self.skill_names != canonical | {"Pierce"}:
            raise ValueError("Invalid SMT III inheritance skills")
        forms = set(rules["mask_forms"]) | {"need", "general"}
        if any(set(m) - forms or not {"need", "general"} <= set(m) for m in self.masks.values()):
            raise ValueError("Invalid SMT III inheritance masks")
        if any(v["form"] not in forms or v["exclusive"] != (v["rank"] == 99) for v in self.skill_rules.values()):
            raise ValueError("Invalid SMT III inheritance flags")
        for variant in self.variants.values():
            if variant["name"] not in self.masks or set(variant["initial"]) - self.skill_names:
                raise ValueError("Invalid SMT III variant")

    def _row(self, name):
        if not isinstance(name, str) or name not in self.base.by_name:
            raise ValueError("Unknown SMT III demon")
        return self.base.by_name[name]

    def _native(self, name):
        return self._row(name)["skills"]

    def _can(self, name, skill):
        r = self.skill_rules[skill]
        return not r["exclusive"] and r["form"] in self.masks[name]

    def _version(self, version):
        if version not in self.selection:
            raise ValueError("Unknown SMT III selection version")
        return self.selection[version]

    def _skills(self, value):
        if not isinstance(value, (list, tuple)) or any(not isinstance(k, str) or k not in self.skill_names for k in value):
            raise ValueError("Unknown SMT III skill")
        if len(set(value)) != len(value) or len(value) > 8:
            raise ValueError("At most eight distinct skill slots")
        return list(value)

    def _donor(self, value):
        if isinstance(value, str):
            value = {"name": value}
        if not isinstance(value, dict):
            raise ValueError("Invalid donor")
        name = value.get("name")
        row = self._row(name)
        variant_id = value.get("variant")
        variant = None
        if variant_id is not None:
            variant = self.variants.get(variant_id)
            if not variant or variant["name"] != name or not variant["verified"] or value.get("variant_available") is not True:
                raise ValueError("Variant must be verified and acquisition explicitly confirmed")
        minimum = variant["level"] if variant else row["level"]
        level = value.get("level")
        level = minimum if level is None else level
        if type(level) is not int or not minimum <= level <= 99:
            raise ValueError("Invalid actual donor level")
        natives = self._native(name)
        initial = list(variant["initial"]) if variant else [s for s, n in natives.items() if not n]
        actual = value.get("skills")
        if actual is None:
            if variant and level != minimum:
                raise ValueError("Report retained skills for a trained variant")
            actual = initial if variant else [s for s,n in natives.items() if n <= level]
            if len(actual) > 8:
                raise ValueError("Report retained skills when native acquisition exceeds eight slots")
            assumption = "variant_initial" if variant else "native_retained_assumption"
        else:
            actual = self._skills(actual)
            assumption = "reported_actual"
            for skill in actual:
                # A physically incompatible, exclusive or late native skill is
                # only certified by actual native acquisition or confirmed variant.
                # A compatible learned skill can have been inherited earlier.
                natural = skill in natives and natives[skill] <= level
                if skill in initial or natural or self._can(name, skill):
                    continue
                raise ValueError("Reported donor cannot possess skill under modeled rules: "+skill)
            if "Pierce" in actual and not self._can(name, "Pierce"):
                raise ValueError("Invalid Pierce donor skill")
        return {"name": name, "level": level, "skills": actual, "assumption": assumption,
                "variant": variant_id, "variant_condition": variant["condition"] if variant else None}

    def options(self, target):
        native = self._native(target)
        possible = {}
        for name, row in self.base.by_name.items():
            for skill, learnt in row["skills"].items():
                if self._can(target, skill) and not (skill in native and native[skill] == 0):
                    possible.setdefault(skill, []).append({"name": name, "level": learnt or row["level"]})
        for key, variant in self.variants.items():
            if not variant["verified"]:
                continue
            for skill in variant["initial"]:
                if self._can(target, skill) and not (skill in native and native[skill] == 0):
                    possible.setdefault(skill, []).append({"name": variant["name"], "level": variant["level"], "variant": key,
                        "condition": variant["condition"], "requires_confirmation": True})
        return {"result": target, "native": [{"skill": s, "level": n or self._row(target)["level"], "initial": not n} for s,n in native.items()],
                "possible": [{"skill": s, **self.skill_rules[s], "donors": sorted(ds,key=lambda d:(d["level"],d["name"],d.get("variant","")))}
                             for s,ds in sorted(possible.items())],
                "body_forms": self.masks[target], "preference": self.rules["preferences"][target],
                "variants": [{"variant": k, **v} for k,v in self.variants.items() if v["name"] == target],
                "source_ids": self.source_ids, "selection": self.selection,
                "conditions": ["Catalog donors are natural acquisition sources, not certified immediate fusion ingredients.",
                               "Body restriction is hard; elemental preference and rank affect randomized selection, not eligibility."]}

    @staticmethod
    def _slots(count):
        if not 0 <= count <= 24:
            raise ValueError("Invalid occupied material skill total")
        # Table and exact integer equivalent floor((n+2.7)/3.7).
        return (10*count+27)//37

    def analyze(self, result, donors, wanted, *, version="hd", mode="fusion", sacrifice=None, result_level=None):
        row = self._row(result)
        selection = self._version(version)
        wanted = self._skills(wanted)
        if not isinstance(donors, (list, tuple)) or len(donors) != 2:
            raise ValueError("Two actual material demons required")
        d = [self._donor(a) for a in donors]
        if len({r["name"] for r in d}) != 2:
            raise ValueError("Distinct material species required")
        if mode not in {"fusion","conditional","mitama"}:
            raise ValueError("Unsupported inheritance mode")
        if mode == "fusion":
            recipe = self.base.fuse(tuple(x["name"] for x in d))
            if recipe is None or recipe.result != result or sacrifice is not None:
                raise ValueError("Materials do not form the selected result")
        elif mode == "mitama":
            if sacrifice is not None:
                raise ValueError("No sacrifice in Mitama enhancement")
            targets = [x for x in d if x["name"] == result]
            mitamas = [x for x in d if self._row(x["name"])["arcana"] == "Mitama"]
            if len(targets) != 1 or len(mitamas) != 1 or targets[0] == mitamas[0]:
                raise ValueError("Mitama requires a retained demon and a distinct Mitama")
        if sacrifice is not None:
            if mode != "conditional":
                raise ValueError("Sacrifice requires conditional replay")
            d.append(self._donor(sacrifice))
            if len({x["name"] for x in d}) != 3:
                raise ValueError("Sacrifice must be a distinct material")
        native = self._native(result)
        level = row["level"] if result_level is None else result_level
        if type(level) is not int or not row["level"] <= level <= 99:
            raise ValueError("Invalid result level")
        initial = list(targets[0]["skills"]) if mode=="mitama" else [s for s,n in native.items() if n==0]
        if mode=="mitama":
            source = mitamas
            level = targets[0]["level"]
        else:
            source = d
        possessed = {}
        for x in source:
            for s in x["skills"]:
                possessed.setdefault(s, []).append(x["name"])
        eligible = {s:names for s,names in possessed.items() if s not in initial and self._can(result,s)}
        occupied = sum(len(x["skills"]) for x in source)
        formula = 8-len(initial) if mode=="mitama" else self._slots(occupied)
        capacity = min(formula,8-len(initial),len(eligible))
        blocked, requested, transfer = [], [], []
        for skill in wanted:
            if skill in initial:
                status = "retained" if mode == "mitama" else "native_initial"
            elif skill in eligible:
                status = "eligible"
                transfer.append(skill)
            elif skill in native and native[skill] > (0 if mode!="mitama" else level):
                status = "native_training"
            else:
                status = ("exclusive_skill" if self.skill_rules[skill]["exclusive"] else
                          "body_form" if not self._can(result,skill) else "absent_from_materials")
                blocked.append({"skill":skill,"reason":status})
            requested.append({"skill":skill,"status":status,"learn_level":native.get(skill)})
        if len(transfer) > capacity:
            blocked.append({"skill":None,"reason":"capacity","requested":len(transfer),"available":capacity})
        conditions = ["Actual retained donor inventories must match the submitted skills.",
                      "Native level-up training may require skill discard; mutation is not modeled."]
        if selection == "random_eligibility":
            conditions.append("Random selection: eligible combinations are not guaranteed and odds are not modeled.")
        if mode == "conditional":
            conditions.append("Caller must independently replay phase, curse, sacrifice and unlock/Deathstone state.")
        if mode == "mitama":
            conditions.append("Existing skills remain; only unoccupied slots can be filled.")
        return {"status":"blocked" if blocked else ("conditional" if mode=="conditional" or selection!="manual_select" or any(x["assumption"]!="reported_actual" for x in d) else "possible"),
                "result":result,"result_level":level,"mode":mode,
                "capacity":{"source_slots":occupied,"formula_slots":formula,"open_slots":8-len(initial),"eligible_slots":len(eligible),"effective_slots":capacity},
                "native":initial,"learnable":[{"skill":s,"level":n} for s,n in native.items() if n>0],
                "eligible":[{"skill":s,"donors":names,**self.skill_rules[s]} for s,names in sorted(eligible.items())],
                "wanted":requested,"blocked":blocked,"donors":d,"selection":selection,"conditions":conditions,
                "source_ids":self.source_ids,"variants":[x["variant"] for x in d if x["variant"]]}


    def plan(self, result, wanted, owned=None, *, version="hd", max_steps=4, max_states=25000, policy="classic"):
        """Bounded ordinary pair recipe search; every emitted material is concrete.

        Native recruitment/summoning leaves are conditional acquisitions, not
        an assertion that the player has unlocked them. Owned records are
        retained skill inventories (or explicitly marked native assumptions).
        """
        self._row(result)
        selection = self._version(version)
        wanted = self._skills(wanted)
        if policy not in {"classic","progression"}:
            raise ValueError("Invalid progression policy")
        if type(max_steps) is not int or not 0 <= max_steps <= 8:
            raise ValueError("Invalid fusion depth")
        if type(max_states) is not int or not 1 <= max_states <= 100000:
            raise ValueError("Invalid search work limit")
        if owned is None:
            owned = []
        if not isinstance(owned, (list, tuple)) or len(owned)>183:
            raise ValueError("Invalid owned records")
        inventory = {}
        for record in owned:
            d = self._donor(record)
            if d["name"] in inventory:
                raise ValueError("Duplicate owned species")
            inventory[d["name"]] = d
        states = 0
        limited = False
        memo = {}

        def impossible(name, needs):
            native = self._native(name)
            return any(s not in native and not self._can(name,s) for s in needs)

        def train(name, current, level, needs, *, fill=True):
            """Train in skill level order; retain goals, explicitly discard extras."""
            native = self._native(name)
            learned = []
            discarded = []
            choices = list(current)
            start_level = level
            stop_level = 99 if fill else max([start_level]+[native[s] for s in needs if s in native])
            for s,n in sorted(native.items(), key=lambda p:p[1]):
                if n <= start_level or n > stop_level or n == 0:
                    continue
                if s in choices:
                    continue
                level_before = level
                # All native opportunities below final level are processed in
                # order; if the same level contains two, take the next level.
                level = max(n, level_before+1)
                if level>99:
                    return None
                if len(choices)==8:
                    drop = next((x for x in reversed(choices) if x not in needs),None)
                    if drop is None:
                        return None
                    choices.remove(drop)
                    discarded.append(drop)
                choices.append(s)
                learned.append({"skill":s,"level":level})
            if not set(needs)<=set(choices):
                return None
            return level, choices, learned, discarded

        def native_leaf(name, needs, *, fill=True):
            row=self._row(name)
            native=row["skills"]
            if name in self.base.nonstandard or row.get("special") or row["arcana"] in {"Element","Mitama"}:
                return None
            if set(needs)-set(native):
                return None
            initial=[s for s,n in native.items() if not n]
            trained=train(name,initial,row["level"],needs,fill=fill)
            if trained is None:
                return None
            level,skills,learned,discarded=trained
            return dict(name=name,kind="native_acquisition",level=level,skills=skills,initial=initial,
                        training=learned,discarded=discarded,children=[],selected_inherited=[],condition=row.get("condition",""),
                        assumption="conditional_recruit_or_compendium_then_training")

        def search(name, needs, depth, ancestors):
            nonlocal states, limited
            needs=frozenset(needs)
            key=(name,needs,depth,ancestors)
            if key in memo:
                return memo[key]
            if states>=max_states:
                limited=True
                return None
            states+=1
            if name in ancestors or impossible(name,needs):
                return None
            if name in inventory:
                n=inventory[name]
                if needs<=set(n["skills"]):
                    return dict(name=name,kind="owned",level=n["level"],skills=n["skills"],initial=n["skills"],
                                children=[],training=[],discarded=[],selected_inherited=[],condition=n["variant_condition"],
                                assumption=n["assumption"],variant=n["variant"])
                additional=needs-set(n["skills"])
                if not n["variant"] and all(self._native(name).get(s,0)>n["level"] for s in additional):
                    trained=train(name,n["skills"],n["level"],needs,fill=bool(ancestors))
                    if trained is not None:
                        level,skills,learned,discarded=trained
                        return dict(name=name,kind="owned_training",level=level,skills=skills,initial=n["skills"],
                                    initial_level=n["level"],children=[],training=learned,discarded=discarded,
                                    selected_inherited=[],condition=n["variant_condition"],assumption=n["assumption"],variant=None)
            leaf=native_leaf(name,needs,fill=bool(ancestors))
            if leaf is not None:
                return leaf
            if depth==0:
                limited=True
                return None
            row=self._row(name)
            innate=[s for s,n in row["skills"].items() if n==0]
            transfer=sorted(needs-set(row["skills"]))
            if len(transfer)>min(5,8-len(innate)):
                return None
            recipes=self.base.recipes[name]
            def rank(recipe):
                a,b=recipe.ingredients
                natural=set(self._native(a))|set(self._native(b))
                actual=set(inventory.get(a,{}).get("skills",[]))|set(inventory.get(b,{}).get("skills",[]))
                return (-len(set(transfer)&(natural|actual)),sum(self._row(n)["level"] for n in recipe.ingredients),sum(sum(self._row(n)["stats"]) for n in recipe.ingredients),recipe.ingredients)
            for recipe in sorted(recipes,key=rank):
                if states>=max_states:
                    limited=True
                    break
                a,b=recipe.ingredients
                if a in ancestors or b in ancestors or name in (a,b):
                    continue
                if policy=="progression" and any(n not in inventory and self._row(n)["level"]>=row["level"] for n in (a,b)):
                    continue
                assignments=[]
                for bits in range(1<<len(transfer)):
                    x=[s for j,s in enumerate(transfer) if not bits&(1<<j)]
                    y=[s for j,s in enumerate(transfer) if bits&(1<<j)]
                    if impossible(a,x) or impossible(b,y):
                        continue
                    natural_a=set(self._native(a))|set(inventory.get(a,{}).get("skills",[]))
                    natural_b=set(self._native(b))|set(inventory.get(b,{}).get("skills",[]))
                    assignments.append((len(set(x)-natural_a)+len(set(y)-natural_b),x,y))
                for _,x,y in sorted(assignments):
                    ca=search(a,x,depth-1,ancestors|{name})
                    if ca is None:continue
                    if policy=="progression" and self._row(a)["level"]>=row["level"] and ca["kind"] not in {"owned","owned_training"}: continue
                    cb=search(b,y,depth-1,ancestors|{name})
                    if cb is None:continue
                    if policy=="progression" and self._row(b)["level"]>=row["level"] and cb["kind"] not in {"owned","owned_training"}: continue
                    def carry(n):
                        return {"name":n["name"],"level":n["level"],"skills":n["skills"],
                                "variant":n.get("variant"),"variant_available":bool(n.get("variant"))}
                    try:
                        analysis=self.analyze(name,[carry(ca),carry(cb)],transfer,version=version)
                    except ValueError:
                        continue
                    cap=analysis["capacity"]["effective_slots"]
                    if analysis["blocked"] or len(transfer)>cap:
                        continue
                    selected=list(transfer)
                    # Fill every available game slot; avoid assuming a user can
                    # arbitrarily leave an occupied selection slot empty.
                    for e in analysis["eligible"]:
                        if len(selected)>=cap:break
                        if e["skill"] not in selected:
                            selected.append(e["skill"])
                    initial=innate+selected
                    trained=train(name,initial,row["level"],needs,fill=bool(ancestors))
                    if trained is None:continue
                    level,retained,learned,discarded=trained
                    node=dict(name=name,kind="fusion",level=level,skills=retained,initial=initial,
                              children=[ca,cb],training=learned,discarded=discarded,selected_inherited=selected,
                              condition=recipe.condition,recipe={"result":name,"ingredients":[a,b],"kind":recipe.kind},
                              selection=selection,capacity=analysis["capacity"])
                    memo[key]=node
                    return node
            memo[key]=None
            return None

        node=search(result,wanted,max_steps,frozenset())
        steps=[]
        if node:
            def certificate(n):
                ids=[certificate(x) for x in n["children"]]
                item={k:v for k,v in n.items() if k!="children"}
                item["id"]=len(steps)+1
                item["ingredients"]=ids
                steps.append(item)
                return item["id"]
            certificate(node)
        conditions=["Ordinary verified pair recipes only; no curse, Full Moon sacrifice, Deathstone, evolution or mutation search.",
                    "Native acquisition and compendium access must be confirmed in the game; reported owned records are conditional inputs. Decline evolution and random skill mutation to retain the modeled species and skill set.",
                    "Sibling branches may require sequential summoning; no simultaneous duplicate species is used in a single recipe."]
        if selection!="manual_select":
            conditions.append("Random skill selection: each shown combination is eligible, not a guaranteed outcome.")
        if policy=="progression":
            conditions.append("Every unowned fusion material is strictly lower in base level; an actual owned terminal donor is exempt.")
        return {"result":result,"wanted":wanted,"status":"found" if node else "blocked" if impossible(result,wanted) else "incomplete",
                "steps":steps,"selection":selection,"states":states,"bounded":True,"limit_reached":limited,
                "max_depth":max_steps,"max_states":max_states,"policy":policy,"conditions":conditions,"source_ids":self.source_ids}
