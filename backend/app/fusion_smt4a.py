"""Apocalypse 3DS state-sensitive calculator. No Original IV fallback.

Ordinary, element and named special results are deterministic only within the
reviewed reference model. Locked result substitutions and accident outcomes
are deliberately not guessed. A user must explicitly report their game state.
"""
from collections import defaultdict
from itertools import combinations
from .fusion import Recipe
from .smt4a_plan import bounded_optimize
from .smt4a_metadata import validate_smt4a_adapter_content

BOOSTERS={0,1,2,4,6,9,12,15}
WHISPER_EXCLUDED={'Cough','Combat Tara','Pandemic Bomb','Recarmdra','Sabbatma','Invitation','Estoma','Lamentation',"Guardian's Eye"}
ORDINARY_SOURCES=['smt4a-chart','smt4a-chart-ja']
ELEMENT_SOURCES=['smt4a-elements','smt4a-elements-data','smt4a-element-independent']
SPECIAL_SOURCES=['smt4a-specials','smt4a-specials-independent']

class SMT4AFusion:
    def __init__(self,entities,skills,specials,rules):
        validate_smt4a_adapter_content(entities,skills,specials,rules)
        self.by_name={r['name']:r for r in entities}
        self.skills={r['name']:r for r in skills}
        self.rules=rules
        self.specials={frozenset(r['ingredients']):r['result'] for r in specials}
        self.special_targets={r['result']:tuple(r['ingredients']) for r in specials}
        self.accident_only=set(rules['accident_only'])
        self.uncertain_specials={r[0] for r in rules['uncertain_specials']}
        self.uncertain_pairs={frozenset(r[:2]) for r in rules['uncertain_pairs']}
        self.all_ranks=defaultdict(list)
        self.ranks=defaultdict(list)
        for r in sorted(entities,key=lambda x:(x['smt4a']['base_rank'],x['name'])):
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

    def _ordinary(self, pair):
        a,b=(self.by_name[n] for n in pair)
        x,y=a['arcana'],b['arcana']; key=frozenset(pair)
        if key in self.uncertain_pairs:return ('unverified',None,'normal',ORDINARY_SOURCES+['smt4a-guide-example-check'],'Worked example and pinned rule disagree; withheld.')
        # Explicit special pairs are not also returned as a distinct ordinary result
        # without an Apocalypse-specific in-game confirmation of that overlap.
        if key in self.specials:return ('unverified',None,'normal',ORDINARY_SOURCES,'Fixed-pair ordinary overlap not verified; choose Special fusion.')
        if x==y=='Element':return ('not_found',None,'element',ELEMENT_SOURCES,'No Element + Element fusion.')
        if 'Element' in (x,y):
            base,el=(b,a) if x=='Element' else (a,b)
            shift=self.rules['element_shifts'].get(base['arcana'],{}).get(el['name'],0)
            if not shift:return ('not_found',None,'element',ELEMENT_SOURCES,'This race cannot combine with that Element.')
            ranks=self.ranks.get(base['arcana'],[]); allr=self.all_ranks.get(base['arcana'],[])
            br=base['smt4a']['base_rank']
            choices=[r for r in ranks if (r['smt4a']['base_rank']-br)*shift>0]
            if shift>0 and not choices:
                # Verified highest-rank wrap; a terminal special or accident rank
                # instead of a genuine highest regular rank is an uncertain boundary.
                if ranks and allr and allr[-1]['name']==base['name'] and len(ranks)>1:
                    result=ranks[0]
                else:return ('unverified',None,'element',ELEMENT_SOURCES,'No verified wrap past a special/accident terminal rank.')
            elif not choices:return ('not_found',None,'element',ELEMENT_SOURCES,'No confirmed lower rank at the bottom of this race.')
            else:result=choices[0] if shift>0 else choices[-1]
            if result['name'] in key:return ('not_found',None,'element',ELEMENT_SOURCES,'Fusion cannot return an ingredient.')
            return ('candidate',result['name'],'element',ELEMENT_SOURCES,'')
        race=self.rules['arcana'].get(x,{}).get(y,'-')
        if race is None:return ('unverified',None,'normal',ORDINARY_SOURCES,'Reference race cells disagree; withheld.')
        if race=='-':return ('not_found',None,'normal',ORDINARY_SOURCES,'No ordinary race combination.')
        if race in self.by_name and self.by_name[race]['arcana']=='Element':return ('candidate',race,'element',ELEMENT_SOURCES,'')
        rows=self.ranks.get(race,[])
        if not rows:return ('not_found',None,'normal',ORDINARY_SOURCES,'No regular result ranks.')
        threshold2=a['level']+b['level']+2
        result=next((r for r in rows if 2*r['level']>=threshold2),None)
        if result is None:
            # Saturating at the highest regular rank is supported by the pinned
            # calculator, unless a higher special/accident rank creates an unverified boundary.
            if self.all_ranks[race][-1]['name']!=rows[-1]['name']:
                return ('unverified',None,'normal',ORDINARY_SOURCES,'Threshold exceeds highest regular rank below a special/accident rank.')
            result=rows[-1]
        if result['name'] in key:return ('unverified',None,'normal',ORDINARY_SOURCES,'Result would equal an ingredient; alternative rank not verified.')
        return ('candidate',result['name'],'normal',ORDINARY_SOURCES,'')

    def validate_state(self,state):
        state=dict(state or {})
        for field in ('unlocked','dlc_enabled'):
            values=state.get(field)
            if values is not None:
                valid=set(self.by_name) if field=='unlocked' else set(self.rules['dlc'])
                if len(values)!=len(set(values)) or not set(values)<=valid:raise ValueError('Unknown or duplicate unlock label.')
                state[field]=set(values)
        boost=state.get('fusion_booster')
        if boost is not None and (type(boost) is not int or boost not in BOOSTERS):raise ValueError('Unknown Fusion Booster allowance.')
        return state

    def _result(self, status, result, ingredients, kind, conditions=(), missing=(), source_ids=()):
        return dict(status=status,result=result,ingredients=list(ingredients),kind=kind,conditions=list(conditions),missing=list(missing),source_ids=sorted(set(source_ids)))

    def _gate(self,name,state, *, check_level=True, ingredient=False):
        blocked=[];unknown=[];conditions=[];refs=[]
        row=self.by_name[name]
        if name in self.rules['dlc']:
            refs+=['smt4a-dlc','smt4a-dlc-independent']; conditions.append(f'DLC access: {name}')
            enabled=state.get('dlc_enabled')
            if enabled is None:unknown.append(f'Confirm DLC access: {name}')
            elif name not in enabled:blocked.append(f'DLC not enabled: {name}')
        if not ingredient and name in self.rules['locks']:
            gate=self.rules['locks'][name];conditions.append(gate['condition']);refs+=gate['source_ids']
            unlocked=state.get('unlocked')
            if unlocked is None:unknown.append(f'Confirm fusion unlock: {name}')
            elif name not in unlocked:blocked.append(f'Fusion unlock not met: {name}. Alternate result is not verified.')
        if not ingredient and name in self.rules['ngp']:
            conditions.append('New Game+ required after the specified clear');refs+=['smt4a-unlocks','smt4a-unlocks-ja']
            if not state.get('new_game_plus',False):blocked.append('New Game+ required.')
        if check_level and not ingredient:
            refs+=['smt4a-apps','smt4a-apps-independent']
            if not state.get('unlimited_fusion',False):
                lvl=state.get('protagonist_level'); boost=state.get('fusion_booster')
                conditions.append(f'Result level {row["level"]}; protagonist level plus Fusion Booster must reach it.')
                if lvl is None:unknown.append('Confirm protagonist level or unlimited Fusion Booster F.')
                elif row['level']>lvl and boost is None:unknown.append('Confirm Fusion Booster allowance.')
                elif row['level']>lvl+(boost or 0):blocked.append(f'Fusion level cap {lvl+(boost or 0)} is below required {row["level"]}.')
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
        return self._result('blocked' if b else 'conditional' if u else 'available',name,items,kind,c,b+u,refs+r)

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
        if target not in self.by_name:raise ValueError('Unknown target.')
        row=self.by_name[target]
        return dict(result=target,level=row['level'],condition=row['condition'],special=list(self.special_targets.get(target,())),unlock=self.rules['locks'].get(target),new_game_plus=target in self.rules['ngp'],dlc=target in self.rules['dlc'],accident=self.rules['accident_only'].get(target),evolutions=[dict(source=n,level=x['lvl'],result=target) for n,x in self.rules['evolutions'].items() if x['result']==target],source_ids=row['condition_source_ids'])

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
        raise ValueError('Use state-aware Apocalypse planner.')

    def _donor(self,d,state):
        n=d['name']; level=d.get('level')
        if n not in self.by_name:raise ValueError('Unknown demon.')
        if level is None:level=self.by_name[n]['level']
        if level<self.by_name[n]['level']:raise ValueError('Current demon level below base level.')
        skills=list(d['skills']) if d.get('skills') is not None else [s for s,l in self.by_name[n]['skills'].items() if l<=level]
        if len(set(skills))!=len(skills) or not set(skills)<=self.skills.keys():raise ValueError('Duplicate or unknown donor skills.')
        slots=state.get('skill_slots')
        if slots is not None and len(skills)>slots:raise ValueError('Donor skill count exceeds supplied skill slots.')
        if len(skills)>8:raise ValueError('Donor skill count exceeds eight.')
        return n,level,skills

    def inheritance(self,ingredients,state=None,mode='ordinary',desired_skills=()):
        state=self.validate_state(state); donors=[self._donor(d,state) for d in ingredients]
        selected=list(desired_skills)
        if len(set(selected))!=len(selected) or not set(selected)<=self.skills.keys():raise ValueError('Unknown or duplicate selected skill.')
        result=self.match([n for n,_,_ in donors],state,mode)
        result.update(native=[],available=[],selected=[],training=[],excluded=[],capacity=None)
        if result['result'] is None or result['status'] not in ('available','conditional'):return result
        target=result['result']; row=self.by_name[target]
        native=[n for n in row['smt4a']['native_order'] if row['skills'][n]==0]
        pool={s for _,_,skills in donors for s in skills};available=sorted(pool&self.transferable-set(native)); excluded=sorted(pool-self.transferable)
        result.update(native=native,available=available,excluded=excluded,training=[dict(skill=n,level=l) for n,l in row['skills'].items() if l>0])
        slots=state.get('skill_slots'); missing=[]
        if slots is None:
            result['status']='conditional';missing.append('Confirm demon skill slot count (4–8).')
        else:result['capacity']=max(0,slots-len(native))
        missing+=['Skill unavailable from actual material skills: '+s for s in selected if s not in available and s not in native]
        inherited=[s for s in selected if s in available]
        if slots is not None and len(native)+len(inherited)>slots:missing.append('Selected skills exceed remaining demon skill slots.')
        if slots is not None and len(native)>slots:missing.append('Base native set exceeds reported demon skill slots; retention is unverified.')
        result['selected']=inherited if not missing else []
        if any(m.startswith(('Skill unavailable','Selected skills exceed','Base native')) for m in missing):result['status']='blocked'
        result['conditions']+=['Only ordinary selectable inheritance is modeled; random accident exceptions are not guaranteed.']
        if any(d.get('level') is None or d.get('skills') is None for d in ingredients):
            if result['status']=='available':result['status']='conditional'
            missing.append('Material details assumed from native skills/level; confirm actual retained skills.')
        result['missing']+=missing;result['source_ids']=sorted(set(result['source_ids']+['smt4a-inheritance','smt4a-apps']))
        return result

    def evolution(self,demon,state=None,event_ready=None,result_owned=None):
        state=self.validate_state(state);n,level,skills=self._donor(demon,state)
        evo=self.rules['evolutions'].get(n); uncertain=next((v for v in self.rules['uncertain_evolutions'] if v[0]==n),None)
        if evo is None and uncertain is None:return dict(status='not_found',result=None,source=n,conditions=['No documented high-level-up transition.'],missing=[],source_ids=['smt4a-evolutions','smt4a-evolutions-ja'])
        if uncertain:
            result=uncertain[1]['result']; reqs=sorted([uncertain[1]['lvl'],uncertain[3]]);status='unverified'
            return dict(status=status,result=result,source=n,required_level_range=reqs,conditions=['Sources disagree on transition threshold; check the actual evolution prompt.'],missing=[],source_ids=['smt4a-evolutions','smt4a-evolutions-ja'])
        dst=evo['result'];req=evo['lvl'];b=[];u=[]
        if level<req:b.append(f'Requires current demon level {req}.')
        if result_owned is True:b.append('Result species already owned.')
        elif result_owned is None:u.append('Confirm result species is not currently owned.')
        if demon.get('level') is None:u.append('Confirm actual demon level.')
        if event_ready is False:b.append('High-level-up event is not ready.')
        elif event_ready is None:u.append('Confirm the in-game high-level-up event.')
        return dict(status='blocked' if b else 'conditional' if u else 'available',result=dst,source=n,required_level=req,result_base_level=self.by_name[dst]['level'],conditions=['This is an evolution, not a fusion. Result level, retained skills and stats depend on the actual event.'],missing=b+u,source_ids=['smt4a-evolutions','smt4a-evolutions-ja'])

    def whisper(self,demon,state=None,protagonist_skills=(),protagonist_skill_slots=4,awakening=False,desired_skills=(),event_ready=None):
        state=self.validate_state(state);n,level,skills=self._donor(demon,state);native=self.by_name[n]['skills'];
        known=list(protagonist_skills);desired=list(desired_skills)
        if len(set(known))!=len(known) or len(set(desired))!=len(desired) or not set(known)|set(desired)<=self.skills.keys():raise ValueError('Invalid protagonist skills.')
        capacity=protagonist_skill_slots-int(awakening)
        if len(known)>capacity:raise ValueError('Protagonist skill count exceeds reported slots.')
        latest=max(native.values(),default=0)
        minimum=latest if latest else self.by_name[n]['level']+1
        eligible=sorted(s for s in skills if s in self.transferable and self.skills[s]['element']!='passive' and s not in WHISPER_EXCLUDED)
        denied=sorted(set(skills)-set(eligible));b=[];u=[]
        if level<minimum:b.append(f'Native learning sequence reaches level {minimum}.')
        if demon.get('level') is None or demon.get('skills') is None:u.append('Confirm actual level and retained skills.')
        if event_ready is False:b.append('Demon Whisper event is not ready.')
        elif event_ready is None:u.append('Confirm the actual Demon Whisper event is ready.')
        if any(s not in eligible for s in desired):b.append('At least one selected skill is not normally whisperable from this demon.')
        new=[s for s in desired if s not in known and s in eligible]
        if len(new)>1:b.append('Only one newly learned skill per event is supported here.')
        if len(known)+len(new)>capacity:b.append('No free protagonist skill slot; choose a replacement in game.')
        return dict(status='blocked' if b else 'conditional' if u else 'available',result=n,available=eligible,excluded=denied,selected=desired if not b else [],repeatable=sorted(set(eligible)&set(known)),capacity=capacity,required_level=minimum,missing=b+u,conditions=['Already-known eligible abilities may gain skill rank on whisper; exact per-skill cap/current rank is not inferred. Awakened Power is a permanent story slot.'],source_ids=['smt4a-whisper','smt4a-whisper-passive','smt4a-whisper-event','smt4a-inheritance'])

    def plan_build(self,target,skills,state=None,owned=(),mode='progression'):
        from .smt4a_build import plan_build
        return plan_build(self,target,skills,state,owned,mode)
