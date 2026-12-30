"""Original PlayStation 2 Persona 4, all documented unlocks/NG+ available.

This is not Persona 4 Golden. Pinned upstream original roster, skill and
fusion-table files are cross-checked against original-only sources:
* https://omoteura.com/persona4/personaunion.html (original formulas/charts)
* https://w.atwiki.jp/persona4/pages/109.html (March 2009 triple table)
* https://w.atwiki.jp/persona4/pages/115.html (2008 direct player examples)
* https://persona4.wikidot.com/fusiontutor and /fusion (original recipes)
* GameFAQs PS2 original Cu Chulainn answer 115691 (same-Arcana +1 boundary)
* DoubleJump original 2008 official guide pp70-71, 213-215 (observed tie,
  ingredient identities excluded; some surrounding prose contradicts result).

Selected source-supported rules, not game-hardware verification: a distinct
normal dyad rises to the next base rank >= floor(mean)+1, saturating at the
highest ordinary rank above that pool. Same Arcana descends inclusively from
floor(mean)+1, not the at/below-mean shorthand contradicted by Taotie35 +
Abaddon55 -> Cu Chulainn46. Triangles use base mean floor +5, choose the
leader by CURRENT level, earlier Arcana index wins a tie. The intermediate
Arcana uses the normal chart; the second chart is the original PS2 triangle
chart, not Golden's. All operands and fixed-only results are excluded from
ordinary output candidates. Triangles do not saturate. Fixed recipes override
arithmetic, including the 12-persona World set.

Hermit x Hanged -> Strength corrected from pinned Death: both original
Japanese charts and a concrete original Wikidot recipe (Cu Chulainn46 +
Gorgon34 + Yatsufusa49 -> Kali50) support Strength. Emperor x Tower is
unverified (pinned/Wikidot Chariot vs Japanese charts Priestess); any current
lead scenario hitting that exact final Arcana cell reports uncertainty,
never a guessed result. Base-level reverse/planning omits those patterns.
Judgement x Magician -> Sun and Judgement x Star -> Lovers as agreed by
pinned, ATWiki and Wikidot; conflicting Omoteura values retained in sources.

Original skill inheritance is randomized; eligible ordinary native donor
skills are not a guarantee of rolling them. Izanagi-no-Okami can only have its
native skills in original PS2, unlike Golden, and cannot register or fuse as
material. Forecast, accidents, mutation, probability and actual save gates
are not modeled. Only the edition-neutral packed index/optimizer is shared.
"""
from bisect import bisect_left, bisect_right

from .fusion import Recipe
from .fusion_compact import CompactFusionIndex, _FIXED, _pair_code, _triple_code


P4_ARCANA_ORDER = (
    "Fool", "Magician", "Priestess", "Empress", "Emperor", "Hierophant",
    "Lovers", "Chariot", "Justice", "Hermit", "Fortune", "Strength",
    "Hanged", "Death", "Temperance", "Devil", "Tower", "Star", "Moon",
    "Sun", "Judgement",
)
P4_AFFINITIES = ("phys", "fire", "ice", "electric", "wind", "light", "dark", "almighty")
P4_INHERIT_ELEMENTS = P4_AFFINITIES + ("ailment", "healing", "support")
P4_SKILL_ELEMENTS = frozenset(P4_INHERIT_ELEMENTS + ("passive",))
# Original p4/data/inheritance-types.json from pinned rev
# 3f1444fe8760c78ffe58a7c94e60a6a46bf5ef33. Positive ratio means eligibility,
# not deterministic selection nor a probability estimate. No "special" school.
P4_INHERITANCE = {
    "phys": "10000111011", "fire": "11011111111", "ice": "10111111111",
    "elec": "11110111111", "wind": "11101111111", "light": "01111101011",
    "dark": "01111011101", "almighty": "11111111111", "ailment": "01111011101",
    "recovery": "01111101111", "support": "11111111111",
}
_WORLD = "Izanagi-no-Okami"
_UNVERIFIED = -2


class Persona4Fusion(CompactFusionIndex):
    """Independent original-P4 arithmetic over its own validated data."""
    def __init__(self, entities: list[dict], skills: list[dict], specials: list[dict], rules: dict):
        self.by_name = {row["name"]: row for row in entities}
        self.rules = rules
        self.specials = {frozenset(row["ingredients"]): row["result"] for row in specials}
        self._validate(entities, skills, specials)

        self._names = tuple(sorted(self.by_name))
        self._ids = {name: i for i, name in enumerate(self._names)}
        self._rows = tuple(self.by_name[name] for name in self._names)
        self._levels = tuple(row["level"] for row in self._rows)
        self._stats = tuple(sum(row["stats"]) for row in self._rows)
        arcids = {arc: i for i, arc in enumerate(P4_ARCANA_ORDER)}
        self._arcs = tuple(arcids.get(row["arcana"], -1) for row in self._rows)
        self._normal_chart = tuple(tuple(arcids.get(rules["arcana"][arc].get(other), -1)
              for other in P4_ARCANA_ORDER) for arc in P4_ARCANA_ORDER)
        disputed = {frozenset(pair) for pair in rules["unverified_triangle"]}
        self._triangle_chart = tuple(tuple(_UNVERIFIED if frozenset((arc,other)) in disputed
              else arcids[rules["triangle"][arc][other]] for other in P4_ARCANA_ORDER)
              for arc in P4_ARCANA_ORDER)
        self._ranks = tuple(tuple(sorted((i for i,row in enumerate(self._rows)
                            if self._arcs[i]==j and not row["special"]), key=self._levels.__getitem__))
                            for j in range(len(P4_ARCANA_ORDER)))
        rank_levels = tuple(tuple(self._levels[i] for i in rank) for rank in self._ranks)
        self._up = tuple(tuple(bisect_left(levels,q) for q in range(105)) for levels in rank_levels)
        self._down = tuple(tuple(bisect_right(levels,q)-1 for q in range(105)) for levels in rank_levels)
        self._priority = tuple((lv,-arc) for lv,arc in zip(self._levels,self._arcs))
        self._fixed = tuple((self._ids[row["result"]],tuple(self._ids[n] for n in row["ingredients"]))
                            for row in specials)
        self._fixed_keys = {frozenset(parts):(result,_FIXED | i)
                            for i,(result,parts) in enumerate(self._fixed)}
        self._fixed_pairs = {_pair_code(*sorted(parts)):result for result,parts in self._fixed if len(parts)==2}
        self._fixed_triples = {_triple_code(*sorted(parts)):result for result,parts in self._fixed if len(parts)==3}
        # World is never a donor and never receives inherited skills in PS2.
        # Its raw affinity class remains documented metadata, not permission.
        donors = {name for row in self._rows if row["name"] != _WORLD for name in row["skills"]}
        transferable = [s for s in skills if s["name"] in donors and s["transferable"] and not s["unique"]]
        self.allowed = {row["name"]: sorted(set(row["skills"]) if row["name"]==_WORLD else
            {*row["skills"], *(s["name"] for s in transferable if s["element"] in rules["inheritance"][row["inherits"]])},
            key=str.casefold) for row in self._rows}
        self._build_index()

    def _validate(self,entities,skills,specials):
        arcs=set(P4_ARCANA_ORDER)
        meta=self.rules.get("metadata",{})
        if (len(entities)!=187 or len(self.by_name)!=187 or {p["arcana"] for p in entities} != arcs|{"World"}
                or self.rules.get("arcana_order")!=list(P4_ARCANA_ORDER) or self.rules.get("treasure")!={}
                or meta.get("inheritance_scope")!="ordinary_native_donor" or meta.get("max_ingredients")!=12
                or self.rules.get("unverified_triangle")!=[["Emperor","Tower"]]):
            raise ValueError("Original Persona 4 requires its own edition data.")
        for key,size in (("arcana",21**2-18),("triangle",21**2)):
            chart=self.rules.get(key,{})
            if set(chart)!=arcs or sum(len(row)for row in chart.values())!=size:
                raise ValueError("Invalid original Persona 4 Arcana chart.")
            for a,row in chart.items():
                if row.get(a)!=a or (key=="triangle" and set(row)!=arcs):
                    raise ValueError("Invalid original Persona 4 Arcana chart.")
                if any(b not in arcs or result not in arcs or chart[b].get(a)!=result for b,result in row.items()):
                    raise ValueError("Invalid original Persona 4 Arcana chart.")
        chart=self.rules["triangle"]
        for a,b,selected in (("Hermit","Hanged","Strength"),("Emperor","Tower","Chariot"),
                             ("Judgement","Magician","Sun"),("Judgement","Star","Lovers")):
            if chart[a].get(b)!=selected:
                raise ValueError("Invalid original Persona 4 chart source decision.")
        inheritance=self.rules.get("inheritance",{})
        masks={k:{"passive",*(elem for elem,bit in zip(P4_INHERIT_ELEMENTS,mask)if bit=="1")}
               for k,mask in P4_INHERITANCE.items()}
        if (set(inheritance)!=set(masks) or {row["inherits"]for row in entities}!=set(masks)
                or any(not isinstance(allowed,list) or set(allowed)!=masks[k] or len(set(allowed))!=len(allowed)
                       for k,allowed in inheritance.items())):
            raise ValueError("Invalid original Persona 4 inheritance chart.")
        if (len({(p["arcana"],p["level"])for p in entities})!=187
                or any(row.get("treasure") is not False or row.get("dlc") is not False or row.get("trait")
                       or row.get("bonus_traits") or type(row["level"])is not int or not 1<=row["level"]<=99
                       or len(row["stats"])!=5 or any(type(x)is not int or not 1<=x<=99 for x in row["stats"])
                       or len(row["elems"])!=8 or not set(row["elems"])<={"-","wk","rs","nu","rp","ab","s50"}
                       or any(type(level)is not int or not 0<=level<=99 for level in row["skills"].values())
                       for row in entities)):
            raise ValueError("Invalid original Persona 4 Persona data.")
        donor_names={n for p in entities for n in p["skills"]}
        skill_names={s["name"]for s in skills}
        if (len(skills)!=275 or sum(len(p["skills"])for p in entities)!=1276
                or donor_names!=skill_names or len(skill_names)!=len(skills)
                or any(s["element"]not in P4_SKILL_ELEMENTS or type(s["transferable"])is not bool
                       or (s["unique"] and (s["transferable"] or s["unique"]not in self.by_name
                           or s["name"]not in self.by_name[s["unique"]]["skills"])) for s in skills)):
            raise ValueError("Invalid original Persona 4 native skill data.")
        results={s["result"]for s in specials}
        if (len(specials)!=17 or len(results)!=17 or len(self.specials)!=17
                or results!={row["name"]for row in entities if row["special"]}
                or sorted(len(s["ingredients"])for s in specials)!=[2]*3+[3]+[4]*4+[5]*4+[6]*4+[12]
                or {p["name"]for p in entities if p["arcana"]=="World"}!={_WORLD}
                or self.by_name[_WORLD]["inherits"]!="almighty" or len(self.by_name[_WORLD]["skills"])!=12
                or any(s["result"]in s["ingredients"] or len(s["ingredients"])!=len(set(s["ingredients"]))
                       or not set(s["ingredients"])<=self.by_name.keys() or _WORLD in s["ingredients"] for s in specials)):
            raise ValueError("Invalid original Persona 4 fixed recipes.")

    def _ascending(self,arc,cutoff,a,b,c=-1,*,normal=False):
        if arc<0:
            return arc
        rank=self._ranks[arc]
        for i in range(self._up[arc][cutoff],len(rank)):
            result=rank[i]
            if result!=a and result!=b and result!=c:
                return result
        # Original PS2 has 594 actual ordinary distinct-dyad overflows,
        # and zero ingredient-self upper boundaries (unlike Golden Jester).
        if normal and rank:
            result=rank[-1]
            return _UNVERIFIED if result in (a,b,c) else result
        return -1

    def _pair(self,a,b):
        ra,rb=self._arcs[a],self._arcs[b]
        if ra<0 or rb<0 or a==b:
            return -1
        cutoff=(self._levels[a]+self._levels[b])//2+1
        if ra==rb:
            for i in range(self._down[ra][cutoff],-1,-1):
                result=self._ranks[ra][i]
                if result!=a and result!=b:
                    return result
            return -1
        return self._ascending(self._normal_chart[ra][rb],cutoff,a,b,normal=True)

    def _lead(self,a,b,c):
        priorities=self._priority
        return a if priorities[a]>=priorities[b] and priorities[a]>=priorities[c] else (b if priorities[b]>=priorities[c] else c)

    def _triple(self,a,b,c,lead=None):
        if lead is None:
            lead=self._lead(a,b,c)
        x,y=(b,c)if lead==a else (a,c)if lead==b else (a,b)
        ra,rb,rc=self._arcs[x],self._arcs[y],self._arcs[lead]
        if min(ra,rb,rc)<0:
            return -1
        intermediate=self._normal_chart[ra][rb]
        if intermediate<0:
            return -1
        output=self._triangle_chart[intermediate][rc]
        # Explicit source conflict for the second-stage arc cell, including
        # raised-level order changes. No fallback to either disputed result.
        if output==_UNVERIFIED:
            return _UNVERIFIED
        cutoff=(self._levels[a]+self._levels[b]+self._levels[c])//3+5
        return self._ascending(output,cutoff,a,b,c)

    def _recipe(self,result,code):
        parts=self._decode(code)
        names=tuple(self._names[i]for i in parts)
        kind="special"if code>=_FIXED else "normal"
        condition=self._rows[result]["condition"]
        if kind=="normal" and len(parts)==3:
            lead=self._names[self._lead(*parts)]
            condition=(f"Lead Persona: {lead} (current level; ties follow Arcana priority). "+condition).strip()
        return Recipe(self._names[result],names,kind,condition)

    def fuse(self,ingredients:tuple[str,...],level:int|None=None,*,current_levels:tuple[int,...]|None=None) -> Recipe|None:
        if level is not None:
            raise ValueError("Current levels apply only to ordinary three-Persona fusion.")
        key=frozenset(ingredients)
        if len(key)!=len(ingredients) or not key<=self.by_name.keys():
            return None
        parts=tuple(self._ids[n]for n in ingredients)
        fixed=self._fixed_keys.get(frozenset(parts))
        if current_levels is not None:
            if fixed or len(parts)!=3 or len(current_levels)!=3:
                raise ValueError("Current levels apply only to ordinary three-Persona fusion.")
            if any(type(lv)is not int or not self._levels[i]<=lv<=99 for i,lv in zip(parts,current_levels)):
                raise ValueError("Current levels cannot be lower than base levels.")
        if fixed:
            result,_=fixed
            return Recipe(self._names[result],ingredients,"special",self._rows[result]["condition"])
        if len(parts)==2:
            result=self._pair(*parts)
            if result==_UNVERIFIED:
                raise ValueError("This fusion result is not yet verified.")
            return Recipe(self._names[result],ingredients,"normal",self._rows[result]["condition"]) if result>=0 else None
        if len(parts)!=3 or any(self._arcs[i]<0 for i in parts):
            return None
        lead=self._lead(*parts) if current_levels is None else max(zip(parts,current_levels),key=lambda p:(p[1],-self._arcs[p[0]],-p[0]))[0]
        result=self._triple(*parts,lead=lead)
        if result==_UNVERIFIED:
            raise ValueError("This fusion result is not yet verified.")
        if result<0:
            return None
        condition=(f"Lead Persona: {self._names[lead]} (current level; ties follow Arcana priority). "+self._rows[result]["condition"]).strip()
        return Recipe(self._names[result],ingredients,"normal",condition)
