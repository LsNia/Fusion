"""Original Shin Megami Tensei V (2021 Switch) state-sensitive calculator. No Original IV fallback.

Ordinary, element and named special results are deterministic only within the
reviewed reference model. Locked result substitutions and accident outcomes
are deliberately not guessed. A user must explicitly report their game state.
"""
from collections import defaultdict
from itertools import combinations
from .fusion import Recipe
from .smt5_plan import bounded_optimize
from .smt5_metadata import validate_smt5_adapter_content

ORDINARY_SOURCES=['smt5-chart','smt5-chart-ja','smt5-inheritance']
ELEMENT_SOURCES=['smt5-elements','smt5-elements-fr','smt5-elements-en']
SPECIAL_SOURCES=['smt5-specials','smt5-specials-ja']
ESSENCE_SOURCES=['smt5-essence','smt5-official','smt5-miracles']

class SMT5Fusion:
    def __init__(self,entities,skills,specials,rules):
        validate_smt5_adapter_content(entities,skills,specials,rules)
        self.by_name={r['name']:r for r in entities}
        self.skills={r['name']:r for r in skills}
        self.rules=rules
        self.specials={frozenset(r['ingredients']):r['result'] for r in specials}
        self.special_targets={r['result']:tuple(r['ingredients']) for r in specials}
        self.accident_only=set()
        self.essences={r['name']:r for r in rules['essences']}
        self.wraps={frozenset(r[:2]):r[2] for r in rules['wraps']}
        self.uncertain_specials={r[0] for r in rules['uncertain_specials']}
        self.uncertain_pairs={frozenset(r[:2]) for r in rules['uncertain_pairs']}
        self.all_ranks=defaultdict(list)
        self.ranks=defaultdict(list)
        for r in sorted(entities,key=lambda x:(x['level'],x['name'])):
            if r['arcana']=='Element':continue
            self.all_ranks[r['arcana']].append(r)
            if not r['special'] and r['name'] not in self.accident_only:
                self.ranks[r['arcana']].append(r)
        self.transferable={n for n,s in self.skills.items() if s['transferable']}
        self.allowed={n:sorted(self.transferable|set(r['skills'])) for n,r in self.by_name.items()}
        self.base_index={n:[] for n in self.by_name}
        self._raw={}
        for pair in combinations(sorted(self.by_name),2):
            raw=self._ordinary(pair)
            self._raw[pair]=raw
            if raw[0]=='candidate': self.base_index[raw[1]].append((pair,raw[2],raw[3]))
        for n,items in self.special_targets.items():
            if n not in self.uncertain_specials:self.base_index[n].append((items,'special',SPECIAL_SOURCES))
        for rows in self.base_index.values():rows.sort(key=lambda r:(sum(self.by_name[n]['level'] for n in r[0]),sum(sum(self.by_name[n]['stats']) for n in r[0]),r[0],r[1]))
        # Legacy-facing fields intentionally expose no all-unlocks results.
        self.recipes={n:[] for n in self.by_name}
        self.consumers=defaultdict(list)

    def _ordinary(self,pair):
        a,b=(self.by_name[n] for n in pair)
        x,y=a['arcana'],b['arcana'];key=frozenset(pair)
        if key in self.uncertain_pairs:return ('unverified',None,'normal',ORDINARY_SOURCES,'Independent worked example and pinned rule disagree; withheld.')
        if key in self.specials:return ('unverified',None,'normal',SPECIAL_SOURCES,'Exact fixed pair belongs to Special Fusion; ordinary overlap not certified.')
        if x==y=='Element':return ('not_found',None,'element',ELEMENT_SOURCES,'No Element + Element fusion.')
        if 'Element' in (x,y):
            base,el=(b,a) if x=='Element' else (a,b)
            shift=self.rules['element_shifts'].get(base['arcana'],{}).get(el['name'],0)
            if not shift:return ('not_found',None,'element',ELEMENT_SOURCES,'This race cannot combine with that Element.')
            ranks=self.ranks.get(base['arcana'],[])
            choices=[r for r in ranks if (r['level']-base['level'])*shift>0]
            if choices:result=choices[0] if shift>0 else choices[-1]
            elif key in self.wraps:return ('candidate',self.wraps[key],'element',ELEMENT_SOURCES+['smt5-wrap','smt5-chart-ja'],'Exact original V boundary example.')
            elif shift>0:return ('unverified',None,'element',ELEMENT_SOURCES+['smt5-wrap'],'Upward wrap not directly corroborated for this boundary; withheld.')
            else:return ('not_found',None,'element',ELEMENT_SOURCES,'No lower regular rank in pinned chart; downward wrap not certified.')
            return ('candidate',result['name'],'element',ELEMENT_SOURCES,'')
        race=self.rules['arcana'].get(x,{}).get(y,'-')
        if race is None:return ('unverified',None,'normal',ORDINARY_SOURCES,'Conflicting race cell; withheld.')
        if race=='-':return ('not_found',None,'normal',ORDINARY_SOURCES,'No ordinary race combination.')
        if race in self.by_name and self.by_name[race]['arcana']=='Element':return ('candidate',race,'element',ELEMENT_SOURCES,'')
        rows=self.ranks.get(race,[])
        if not rows:return ('not_found',None,'normal',ORDINARY_SOURCES,'No regular result ranks.')
        threshold2=a['level']+b['level']+2
        result=next((r for r in rows if 2*r['level']>=threshold2),None)
        if result is None:result=rows[-1]
        if result['name'] in key:return ('unverified',None,'normal',ORDINARY_SOURCES,'Result would equal an ingredient; alternative rank not certified.')
        return ('candidate',result['name'],'normal',ORDINARY_SOURCES,'')

    def validate_state(self,state):
        state=dict(state or {})
        for field in ('unlocked','dlc_enabled'):
            values=state.get(field)
            if values is not None:
                valid=(set(self.by_name)|{'Demi-fiend'}) if field=='unlocked' else set(self.rules['dlc'])
                if len(values)!=len(set(values)) or not set(values)<=valid:raise ValueError('Unknown or duplicate unlock label.')
                state[field]=set(values)
        for key,lo,hi in [('protagonist_level',1,99),('skill_slots',4,8),('essence_arts',0,3)]:
            v=state.get(key)
            if v is not None and (type(v) is not int or not lo<=v<=hi):raise ValueError('Invalid original V state.')
        for key in ('rank_violation','inheritance_violation','new_game_plus','divine_amalgamation','warrior_conception','unforgotten_memories'):
            if key in state and type(state[key]) is not bool:raise ValueError('Invalid original V Miracle flag.')
        return state

    def _result(self, status, result, ingredients, kind, conditions=(), missing=(), source_ids=()):
        return dict(status=status,result=result,ingredients=list(ingredients),kind=kind,conditions=list(conditions),missing=list(missing),source_ids=sorted(set(source_ids)))

    def _gate(self,name,state, *, check_level=True, ingredient=False):
        blocked=[];unknown=[];conditions=[];refs=[]
        row=self.by_name[name]
        if name in self.rules['dlc']:
            refs+=['smt5-dlc']; conditions.append(f'DLC access: {name}')
            enabled=state.get('dlc_enabled')
            if enabled is None:unknown.append(f'Confirm DLC access: {name}')
            elif name not in enabled:blocked.append(f'DLC not enabled: {name}')
        if not ingredient and name in self.rules['locks']:
            gate=self.rules['locks'][name];conditions.append(gate['condition']);refs+=gate['source_ids']
            unlocked=state.get('unlocked')
            if unlocked is None:unknown.append(f'Confirm fusion unlock: {name}')
            elif name not in unlocked:blocked.append(f'Fusion unlock not met: {name}. Alternate result is not verified.')
        if not ingredient and name in self.rules['ngp']:
            conditions.append('New Game+ required after the specified clear');refs+=['smt5-unlocks','smt5-unlocks-ja']
            if not state.get('new_game_plus',False):blocked.append('New Game+ required.')
        if check_level and not ingredient:
            refs.append('smt5-miracles')
            if not state.get('rank_violation',False):
                lvl=state.get('protagonist_level')
                conditions.append(f'Result requires protagonist level {row["level"]} unless Rank Violation is learned.')
                if lvl is None:unknown.append('Confirm protagonist level or learned Rank Violation.')
                elif row['level']>lvl:blocked.append(f'Protagonist level {lvl} below required {row["level"]}.')
            if state.get('warrior_conception'):
                conditions.append("Warrior’s Conception: material growth may increase result stats; exact bonus is not predicted.")
                refs.append('smt5-growth')
            if state.get('unforgotten_memories'):conditions.append('Unforgotten Memories: additional fusion EXP may raise actual result level; check in-game preview.')
        return blocked,unknown,conditions,refs

    def _material_gate(self,items,state):
        blocked=[];unknown=[];conditions=[];refs=[]
        for n in items:
            # These operands are stated as already present: cleared fusion locks
            # are not inferred for other results, and ownership need not mean fusable.
            b,u,c,r=self._gate(n,state,check_level=False,ingredient=True)
            blocked+=b;unknown+=u;conditions+=c;refs+=r
        return blocked,unknown,conditions,refs

    def match(self,ingredients,state=None,mode='ordinary'):
        state=self.validate_state(state)
        items=tuple(ingredients)
        if len(set(items))!=len(items) or not set(items)<=self.by_name.keys():raise ValueError('Choose distinct known demons.')
        if mode not in ('ordinary','special'):raise ValueError('Unknown fusion mode.')
        if mode=='special':
            name=self.specials.get(frozenset(items));kind='special';refs=SPECIAL_SOURCES
            if name is None:return self._result('not_found',None,items,kind,['No matching fixed special recipe.'],[],refs)
            if name in self.uncertain_specials:return self._result('unverified',None,items,kind,['Conflicting special materials; omitted.'],[],refs)
            status='candidate';reason=''
        else:
            if len(items)!=2:return self._result('not_found',None,items,'normal',['Ordinary fusion requires two demons.'],[],ORDINARY_SOURCES)
            status,name,kind,refs,reason=self._raw[tuple(sorted(items))]
        if status!='candidate':return self._result(status,name,items,kind,[reason] if reason else [],[],refs)
        b,u,c,r=self._gate(name,state); mb,mu,mc,mr=self._material_gate(items,state)
        b+=mb;u+=mu;c+=mc;r+=mr
        return self._result('blocked' if b else 'conditional' if u else 'available',name,items,kind,([reason] if reason else [])+c+['Deterministic expected result only; random fusion accidents are not predicted.'],b+u,refs+r+['smt5-accident'])

    def fuse(self,ingredients,level=None):
        # Not a legal state-free generic endpoint.
        return None

    def _row_key(self,items,owned):
        todo=[n for n in items if n not in owned]
        return (len(todo),sum(self.by_name[n]['level'] for n in todo),sum(sum(self.by_name[n]['stats']) for n in todo),tuple(items))

    def recipe_page_state(self,target,state=None,offset=0,limit=50, *, owned=(),lineage=(),route_mode=None,include_blocked=False):
        if target not in self.by_name:raise ValueError('Unknown target.')
        state=self.validate_state(state)
        if len(owned)!=len(set(owned)) or len(lineage)!=len(set(lineage)) or lineage and lineage[-1]!=target:raise ValueError('Lineage must be distinct and end at target.')
        owned=set(owned);lineage=set(lineage)
        if not owned|lineage<=self.by_name.keys():raise ValueError('Unknown route species.')
        if route_mode not in (None,'classic','progression'):raise ValueError('Unknown route mode.')
        rows=[]; blocked=0;conditional=0
        for items,kind,_ in self.base_index[target]:
            if route_mode is not None and any(n in lineage and n not in owned for n in items):continue
            if route_mode=='progression' and any(n not in owned and self.by_name[n]['level']>=self.by_name[target]['level'] for n in items):continue
            row=self.match(items,state,'special' if kind=='special' else 'ordinary')
            if row['result']!=target:continue
            if row['status']=='blocked':
                blocked+=1
                if not include_blocked:continue
            if row['status']=='conditional':conditional+=1
            rows.append(row)
        if route_mode is not None:rows.sort(key=lambda r:(0 if r['status']=='available' else 1,self._row_key(r['ingredients'],owned),r['kind']))
        return dict(recipes=rows[offset:offset+limit],total=len(rows),offset=offset,limit=limit,truncated=False,blocked=blocked,conditional=conditional,available_total=sum(r['status']=='available' for r in rows))

    def requirements(self,target):
        row=self.by_name[target]
        return dict(result=target,level=row['level'],condition=row['condition'],special=list(self.special_targets.get(target,())),unlock=self.rules['locks'].get(target),new_game_plus=target in self.rules['ngp'],dlc=target in self.rules['dlc'],magatsuhi=row['smt5']['magatsuhi'],potentials=row['smt5']['potentials'],source_ids=sorted(set(row['condition_source_ids']+['smt5-roster','smt5-miracles','smt5-talisman'])))

    def _state_index(self,state,owned):
        # State is evaluated once per target and DLC ingredient checks once per pair.
        rows={};consumers=defaultdict(list)
        for n,base in self.base_index.items():
            b,u,_,_=self._gate(n,state)
            recipes=[]
            if not b and not u:
                for items,kind,_ in base:
                    b2,u2,_,_=self._material_gate(items,state)
                    if b2 or u2:continue
                    rec=Recipe(n,tuple(items),'special' if kind=='special' else 'normal',kind)
                    recipes.append(rec)
                    for i in items:consumers[i].append(rec)
            rows[n]=recipes
        return rows,consumers

    def plan(self,target,state=None,owned=(),mode='progression'):
        if target not in self.by_name or mode not in ('classic','progression'):raise ValueError('Unknown target or policy.')
        state=self.validate_state(state); owned=set(owned)
        if not owned<=self.by_name.keys():raise ValueError('Unknown owned species.')
        if target in owned:return dict(status='found',result=target,steps=[],missing=[],operations=0,conditions=[])
        recipes,consumers=self._state_index(state,owned)
        # Unknown-gated, special and accident-only species are not free acquisition
        # leaves. Ordinary missing materials are explicitly external acquisitions,
        # not claims that they're recruitable at current story progress.
        plan_rows={}
        for n,r in self.by_name.items():
            b,u,_,_=self._gate(n,state,check_level=False)
            plan_rows[n]=dict(r,special=r['special'] or n in self.accident_only or bool(b or u))
        try:
            planned=bounded_optimize(plan_rows,recipes,consumers,target,owned,mode)
        except ValueError:
            from .fusion import Plan
            planned=Plan([target],0,[])
        steps=[];conditions=[]
        for rec in planned.steps:
            checked=self.match(rec.ingredients,state,'special' if rec.kind=='special' else 'ordinary')
            if checked['status']!='available' or checked['result']!=rec.result:raise RuntimeError('Plan failed replay validation.')
            steps.append(checked)
        complete=bool(steps) and steps[-1]['result']==target
        if planned.missing:conditions.append('Missing species must be acquired or registered separately; encounter availability is not certified.')
        if not complete:
            b,u,c,_=self._gate(target,state);conditions+=b+u+c
            conditions.append('No complete state-verified bounded route in this policy (up to 256 fusion occurrences/1024 leaves); accidents and unverified boundaries are excluded.')
        return dict(status='found' if complete else 'incomplete',result=target,steps=steps,missing=planned.missing,operations=planned.operations,conditions=conditions)

    def optimize(self,target,owned,*,mode='classic'):
        raise ValueError('Use state-aware original V planner.')


    def _eligible_unique(self,skill,target):
        row=self.skills[skill]
        return row['transferable'] or target in row['smt5']['owners'] or (target=='Nahobino' and row['unique']=='Nahobino')

    def _donor(self,d,state):
        n=d['name'];level=d.get('level');row=self.by_name[n]
        if level is None:level=row['level']
        if type(level) is not int or not row['level']<=level<=99:raise ValueError('Invalid current demon level.')
        skills=list(d['skills']) if d.get('skills') is not None else [s for s,l in row['skills'].items() if l<=level]
        if len(set(skills))!=len(skills) or len(skills)>8 or not set(skills)<=self.skills.keys():raise ValueError('Duplicate or unknown donor skills.')
        if not all(self._eligible_unique(s,n) for s in skills):raise ValueError('Donor claims another character’s exclusive skill.')
        return n,level,skills

    def inheritance(self,ingredients,state=None,mode='ordinary',desired_skills=()):
        state=self.validate_state(state);donors=[self._donor(d,state) for d in ingredients]
        selected=list(desired_skills)
        if len(set(selected))!=len(selected) or not set(selected)<=self.skills.keys():raise ValueError('Unknown or duplicate skill.')
        result=self.match([n for n,_,_ in donors],state,mode)
        result.update(native=[],available=[],selected=[],retained_skills=[],training=[],excluded=[],capacity=None)
        if result['result'] is None or result['status'] not in ('available','conditional'):return result
        target=result['result'];row=self.by_name[target]
        native=[n for n in row['smt5']['native_order'] if row['skills'][n]==0]
        pool={s for _,_,ss in donors for s in ss}
        available=sorted(pool&self.transferable-set(native));excluded=sorted(pool-self.transferable)
        slots=state.get('skill_slots');violation=state.get('inheritance_violation',False)
        result.update(native=native,available=available,excluded=excluded,training=[dict(skill=s,level=l) for s,l in row['skills'].items() if l>0])
        b=[];u=[]
        if slots is None:u.append('Confirm actual demon skill slots (4–8).')
        else:result['capacity']=slots if violation else max(0,slots-len(native))
        if selected:
            if not violation and not set(native)<=set(selected):b.append('Without Inheritance Violation, every initial result skill must remain in final set.')
            if not set(selected)<=set(native)|set(available):b.append('Selected final skill is unavailable in the initial result or actual material pool.')
            if slots is not None and len(selected)>slots:b.append('Selected final set exceeds reported skill slots.')
        if not violation and slots is not None and len(native)>slots:b.append('Initial result skills exceed reported slots.')
        if any(d.get('level') is None or d.get('skills') is None for d in ingredients):u.append('Confirm actual material level and retained skills.')
        if state.get('unforgotten_memories'):u.append('Confirm actual post-fusion level and additional learned skills in game.')
        result['status']='blocked' if b else 'conditional' if u or result['status']=='conditional' else 'available'
        if not b:
            result['selected']=selected
            result['retained_skills']=selected if selected else native
        result['missing']+=b+u
        result['conditions']+=['Desired skills are the final selected set, including initial skills unless Inheritance Violation is learned. Empty desired set previews options only. Exclusive material skills and accidents are not selectable.']
        result['source_ids']=sorted(set(result['source_ids']+['smt5-inheritance','smt5-miracles']))
        return result

    def skill_options(self,target):
        row=self.by_name[target]
        native=[dict(skill=s,level=l) for s,l in row['skills'].items()]
        possible=[dict(skill=s,donors=[dict(name=n,level=v['skills'][s]) for n,v in sorted(self.by_name.items()) if s in v['skills']],essences=[e['name'] for e in self.essences.values() if any(x['name']==s for x in e['skills'])]) for s in sorted(self.transferable-set(row['skills']))]
        return dict(target=target,native=native,possible=possible,source_ids=['smt5-inheritance','smt5-essence'])

    def essence(self,essence,target,current_skills=(),desired_skills=(),mode='skills',state=None,essence_owned=None):
        state=self.validate_state(state)
        if essence not in self.essences or target not in self.by_name and target!='Nahobino' or mode not in ('skills','affinity'):raise ValueError('Unknown essence, target or mode.')
        current=list(current_skills);desired=list(desired_skills);row=self.essences[essence]
        if any(len(x)>8 or len(x)!=len(set(x)) or not set(x)<=self.skills.keys() for x in (current,desired)):raise ValueError('Unknown or duplicate skill.')
        if not all(self._eligible_unique(s,target) for s in current):raise ValueError('Target claims another character’s exclusive skill.')
        b=[];u=[];conditions=['One essence per species may be held at a time; successful use consumes one copy. Skills and affinities are separate operations. Essence does not transfer skill potential or stats.']
        if essence_owned is False:b.append('This essence is not held.')
        elif essence_owned is None:u.append('Confirm actual essence possession.')
        result=dict(result=target,target=target,essence=essence,mode=mode,available=[],selected=[],retained_skills=current,missing=[],conditions=conditions,source_ids=sorted(set(row['source_ids']+ESSENCE_SOURCES)),consumed=0,consumption=0)
        if mode=='affinity':
            if target!='Nahobino':b.append('Only Nahobino can inherit affinity resistances.')
            if not state.get('divine_amalgamation',False):b.append('Divine Amalgamation must be learned.')
            result.update(elems=row['elems'],ailments=row['ailments'])
            conditions.append('These are the essence’s replacement defensive affinities, not a combination with previous affinities.')
        else:
            arts=state.get('essence_arts');slots=state.get('skill_slots')
            eligible=[]
            for item in row['skills']:
                s=item['name']
                if not self._eligible_unique(s,target):continue
                eligible.append(item)
            available=[x['name'] for x in eligible if x['art_required']==0 or arts is not None and x['art_required']<=arts]
            gated={x['name']:x['art_required'] for x in eligible if x['name'] not in available}
            result.update(available=available,art_locked=gated,excluded=[x['name'] for x in row['skills'] if x not in eligible],capacity=slots)
            if slots is None:u.append('Confirm actual target skill slots.')
            elif len(current)>slots or len(desired)>slots:b.append('Skill count exceeds reported target slots.')
            for s in desired:
                if s in current or s in available:continue
                if s in gated and arts is None:u.append('Confirm Art of Essences tier for '+s)
                elif s in gated:b.append(f'{s} requires Art of Essences {gated[s]}.')
                else:b.append('Skill unavailable for target from this essence: '+s)
            if not b:result.update(selected=desired,retained_skills=desired if desired else current)
        result['status']='blocked' if b else 'conditional' if u else 'available'
        result['missing']=b+u
        if result['status']=='available' and (mode=='affinity' or bool(desired)):result.update(consumed=1,consumption=1)
        return result

    def plan_build(self,target,skills,state=None,owned=(),mode='progression'):
        from .smt5_build import plan_build
        return plan_build(self,target,skills,state,owned,mode)

    def potential(self,target,element,current=None,sutras=0):
        row=self.by_name[target]
        base=row['smt5']['potentials'][element]
        cap=5 if element in ('healing','support') else 9
        if type(sutras) is not int or not 0<=sutras<=99:raise ValueError('Invalid Sutra supply.')
        if current is not None and (type(current) is not int or not base<=current<=cap or base<=0 and current!=base):raise ValueError('Current permanent potential inconsistent with base.')
        b=[];u=[];applied=0
        if sutras and base<=0:b.append('Only positive base demon skill potential can be raised by Sutras.')
        elif current is None:u.append('Confirm actual current permanent potential; base value may no longer be accurate.')
        elif sutras:applied=min(sutras,cap-current)
        status='blocked' if b else 'conditional' if u else 'available'
        final=None if current is None else current+applied
        return dict(status=status,result=final,target=target,element=element,base=base,current=current,cap=cap,requested=sutras,applied=applied,remaining=sutras-applied,missing=b+u,conditions=['One matching Sutra adds one permanent rank, only to a positive base potential. Healing/support cap +5, other categories +9. Sutra improvement is not inherited through fusion; Nahobino uses Cosmos Miracles instead.'],source_ids=['smt5-roster','smt5-sutra','smt5-sutra-positive','smt5-potential'])
