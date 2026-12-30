"""Vengeance patch 1.0.3 state-aware compendium. No original V fallback."""
from collections import defaultdict
from itertools import combinations
from .fusion import Recipe
from .smt5v_plan import bounded_optimize
from .smt5v_metadata import validate_smt5v_adapter_content

NORMAL=['smt5v-metadata','smt5v-wild','smt5v-formula']
ELEMENT=['smt5v-metadata','smt5v-wild','smt5v-element-conflict']
SPECIAL=['smt5v-metadata','smt5v-wild']
SKILL=['smt5v-skills','smt5v-official']
PAID=['Konohana Sakuya','Dagda']

class SMT5VFusion:
    def __init__(self,entities,skills,specials,rules):
        validate_smt5v_adapter_content(entities,skills,specials,rules)
        self.by_name={r['name']:r for r in entities}
        self.skills={r['name']:r for r in skills}
        self.rules=rules
        self.specials={frozenset(r['ingredients']):r['result'] for r in specials}
        self.special_targets={r['result']:tuple(r['ingredients']) for r in specials}
        self.accident_only=set(rules['accident_only'])
        self.ranks=defaultdict(list)
        for r in sorted(entities,key=lambda d:(d['level'],d['name'])):
            if r['arcana']!='Element' and not r['special'] and r['name'] not in self.accident_only:
                self.ranks[r['arcana']].append(r)
        self.transferable={n for n,s in self.skills.items() if s['transferable']}
        self.allowed={n:sorted(self.transferable|set(r['skills'])) for n,r in self.by_name.items()}
        self.essences={x['name']:x for x in rules['essences']}
        self.nahobino_exclusive={r['name'] for x in self.essences.values() if x['kind']=='proto' or x['name']=='Demi-fiend' for r in x['skills'] if r['exclusive']}
        self.base_index={n:[] for n in self.by_name}
        self._raw={}
        for pair in combinations(sorted(self.by_name),2):
            raw=self._ordinary(pair)
            self._raw[pair]=raw
            if raw[0]=='candidate':
                for name in raw[1]:
                    self.base_index[name].append((pair,raw[2],raw[3]))
        for n,items in self.special_targets.items():self.base_index[n].append((items,'special',SPECIAL))
        self.recipes={n:[] for n in self.by_name}
        self.consumers=defaultdict(list)

    def validate_state(self,state):
        state=dict(state or {})
        for k in ('unlocked','dlc_enabled'):
            x=state.get(k)
            if x is not None:
                valid=set(self.by_name) if k=='unlocked' else set(self.rules['dlc'])
                if len(x)!=len(set(x)) or not set(x)<=valid:raise ValueError('Unknown or duplicate state label.')
                state[k]=set(x)
        if state.get('canon') not in (None,'creation','vengeance'):raise ValueError('Unknown canon.')
        for k,lo,hi in [('protagonist_level',1,150),('skill_slots',4,8),('essence_arts',0,3)]:
            v=state.get(k)
            if v is not None and (type(v) is not int or not lo<=v<=hi):raise ValueError('Invalid state number.')
        if state.get('protagonist_level',0) is not None and state.get('protagonist_level',0)>99 and not state.get('level_cap_150'):raise ValueError('Level above 99 requires Moral Transcendence.')
        if state.get('recalled_divinity') and not state.get('new_game_plus'):raise ValueError('Recalled Divinity acquired in Godborn New Game+.')
        if state.get('godborn') and not state.get('new_game_plus'):raise ValueError('Godborn requires New Game+.')
        return state

    def _ordinary(self,pair):
        a,b=(self.by_name[n] for n in pair); x,y=a['arcana'],b['arcana']
        def row(status,names=(),kind='normal',refs=NORMAL,reason=''):return status,tuple(names),kind,refs,reason
        if frozenset(pair) in self.specials:return row('unverified',reason='Exact special pair: use Special fusion; ordinary overlap not verified.')
        if x==y=='Element':return row('not_found',kind='element',refs=ELEMENT,reason='Two Elements do not fuse.')
        if 'Element' in (x,y):
            base,el=(b,a) if x=='Element' else (a,b)
            shift=self.rules['element_shifts'].get(base['arcana'],{}).get(el['name'],0)
            ranks=self.ranks[base['arcana']]
            if not shift or not ranks:return row('not_found',kind='element',refs=ELEMENT,reason='No element shift for race.')
            choices=[r for r in ranks if (r['level']-base['level'])*shift>0]
            if shift>0 and not choices and len(ranks)>1:choices=[ranks[0]]
            if not choices:return row('not_found',kind='element',refs=ELEMENT,reason='No confirmed adjacent lower rank or wrap.')
            n=(choices[0] if shift>0 else choices[-1])['name']
            return row('candidate',[n],'element',ELEMENT)
        race=self.rules['arcana'].get(x,{}).get(y,'-')
        if race in self.by_name and self.by_name[race]['arcana']=='Element':return row('candidate',[race],'element',ELEMENT)
        if race not in self.ranks or not self.ranks[race]:return row('not_found',reason='No verified ordinary race combination.')
        ranks=self.ranks[race]
        threshold=(a['level']+b['level']+1)//2+1
        choices=[r['name'] for r in ranks if r['level']>=threshold]
        if not choices:choices=[ranks[-1]['name']]
        if choices[0] in pair:return row('unverified',reason='Result equals a material; alternative not verified.')
        return row('candidate',[n for n in choices if n not in pair])

    def _gate(self,name,state, *,check_level=True,ingredient=False):
        blocked=[];unknown=[];conditions=[];refs=[]
        if name in PAID:
            conditions.append('Paid DLC access: '+name);refs+=NORMAL
            allowed=state.get('dlc_enabled')
            if allowed is None:unknown.append('Confirm DLC access: '+name)
            elif name not in allowed:blocked.append('DLC not enabled: '+name)
        if not ingredient and name in self.rules['locks']:
            lock=self.rules['locks'][name];condition=lock['condition'];conditions.append(condition);refs+=NORMAL
            unlocked=state.get('unlocked'); canon=state.get('canon');ng=state.get('new_game_plus',False)
            if unlocked is None:unknown.append('Confirm fusion unlock: '+name)
            elif name not in unlocked:blocked.append('Fusion is not unlocked: '+name)
            if not ng:
                if name in ('Mastema','Lucifer') or name in ('Nuwa','Nuwa A','Abdiel','Abdiel A') and canon=='creation':
                    blocked.append('New Game+ required for this acquisition.')
                if lock['category']=='Canon of Vengeance' and name!='Lucifer' or name=='Masakado':
                    req='creation' if name=='Masakado' else 'vengeance'
                    if canon is None:unknown.append('Confirm current canon: '+req)
                    elif canon!=req:blocked.append('Requires '+req+' canon (or carried unlock in New Game+).')
            if name=='Lucifer' and not state.get('godborn') and unlocked is not None and name in unlocked and not ng:
                blocked.append('Godborn New Game+ unlock required.')
        if check_level and not ingredient and not state.get('rank_violation'):
            lvl=state.get('protagonist_level')
            if lvl is None:unknown.append('Confirm protagonist level or Rank Violation.')
            elif self.by_name[name]['level']>lvl:blocked.append('Result exceeds protagonist level.')
        return blocked,unknown,conditions,refs

    def _material_gate(self,items,state):
        b=[];u=[];c=[];r=[]
        for n in items:
            bb,uu,cc,rr=self._gate(n,state,check_level=False,ingredient=True)
            b+=bb;u+=uu;c+=cc;r+=rr
        return b,u,c,r

    def _result(self,status,result,ingredients,kind,conditions=(),missing=(),source_ids=(),alternatives=()):
        return dict(status=status,result=result,ingredients=list(ingredients),kind=kind,conditions=list(conditions),missing=list(missing),source_ids=sorted(set(source_ids)),alternatives=list(alternatives))

    def match(self,ingredients,state=None,mode='ordinary'):
        state=self.validate_state(state);items=tuple(ingredients)
        if len(set(items))!=len(items) or not set(items)<=self.by_name.keys():raise ValueError('Choose distinct known demons.')
        if mode not in ('ordinary','special'):raise ValueError('Unknown fusion mode.')
        if mode=='special':
            name=self.specials.get(frozenset(items))
            if not name:return self._result('not_found',None,items,'special',['No matching fixed special recipe.'],[],SPECIAL)
            kind='special';refs=SPECIAL
        else:
            if len(items)!=2:return self._result('not_found',None,items,'normal',['Ordinary fusion requires two demons.'],[],NORMAL)
            stat,names,kind,refs,reason=self._raw[tuple(sorted(items))]
            if stat!='candidate':return self._result(stat,None,items,kind,[reason],[],refs)
            name=names[0]
            # Locked ordinary ranks are skipped upwards. Unknown rank lock state makes
            # the result itself uncertain: never advertise the first or later rank as fact.
            if kind=='normal':
                found=None
                for candidate in names:
                    b,u,c,r=self._gate(candidate,state,check_level=False)
                    if b:continue
                    if u:
                        return self._result('conditional',None,items,kind,c+['Rank depends on unavailable unlock information.'],u,refs+r,names)
                    found=candidate;break
                if found is None:
                    return self._result('blocked',name,items,kind,['No verified unlocked rank at or above threshold.'],['Confirm result unlocks.'],refs,names)
                name=found
            elif kind=='element' and self.by_name[name]['arcana']!='Element':
                b,u,c,r=self._gate(name,state,check_level=False)
                if b or u:return self._result('unverified',None,items,kind,c+['Locked element-rank substitution is not independently verified.'],b+u,refs+r,[name])
        b,u,c,r=self._gate(name,state); mb,mu,mc,mr=self._material_gate(items,state)
        b+=mb;u+=mu;c+=mc;r+=mr
        if state.get('recalled_divinity') or state.get('unforgotten_memories'):c+=['Species result is based on base levels; actual fused level/XP changed by active Miracles is not simulated.'];r+=['smt5v-miracles']
        return self._result('blocked' if b else 'conditional' if u else 'available',name,items,kind,c,b+u,refs+r)

    def fuse(self,ingredients,level=None):return None
    def optimize(self,target,owned,*,mode='classic'):raise ValueError('Use state-aware Vengeance planner.')
    def _row_key(self,items,owned):
        todo=[self.by_name[n] for n in items if n not in owned]
        return len(todo),sum(r['level'] for r in todo),sum(sum(r['stats']) for r in todo),tuple(items)

    def recipe_page_state(self,target,state=None,offset=0,limit=50,*,owned=(),lineage=(),route_mode=None,include_blocked=False):
        if target not in self.by_name:raise ValueError('Unknown target.')
        state=self.validate_state(state)
        if len(owned)!=len(set(owned)) or len(lineage)!=len(set(lineage)) or lineage and lineage[-1]!=target:raise ValueError('Invalid lineage.')
        owned=set(owned);lineage=set(lineage)
        if not owned|lineage<=self.by_name.keys() or route_mode not in (None,'classic','progression'):raise ValueError('Unknown route species or policy.')
        rows=[];blocked=0;conditional=0
        for items,kind,_ in self.base_index[target]:
            if route_mode is not None and any(n in lineage and n not in owned for n in items):continue
            if route_mode=='progression' and any(n not in owned and self.by_name[n]['level']>=self.by_name[target]['level'] for n in items):continue
            r=self.match(items,state,'special' if kind=='special' else 'ordinary')
            if r['result']!=target:continue
            if r['status']=='blocked':
                blocked+=1
                if not include_blocked:continue
            elif r['status']=='conditional':conditional+=1
            elif r['status']!='available':continue
            rows.append(r)
        rows.sort(key=lambda r:(0 if r['status']=='available' else 1,self._row_key(r['ingredients'],owned),r['kind']))
        return dict(recipes=rows[offset:offset+limit],total=len(rows),offset=offset,limit=limit,truncated=False,blocked=blocked,conditional=conditional,available_total=sum(r['status']=='available' for r in rows))

    def requirements(self,target):
        if target not in self.by_name:raise ValueError('Unknown target.')
        r=self.by_name[target];lock=self.rules['locks'].get(target)
        return dict(result=target,level=r['level'],condition=r['condition'],special=list(self.special_targets.get(target,())),unlock=lock,new_game_plus=target in ('Mastema','Lucifer'),dlc=target in PAID,accident='Fusion Accident' if target in self.accident_only else None,source_ids=r['condition_source_ids'],canon='creation' if target=='Masakado' else 'vengeance' if lock and lock['category']=='Canon of Vengeance' and target!='Lucifer' else None)

    def _state_index(self,state,owned):
        rows={n:[] for n in self.by_name};consumers=defaultdict(list)
        for items,raw in self._raw.items():
            if raw[0]!='candidate':continue
            checked=self.match(items,state)
            if checked['status']!='available':continue
            n=checked['result'];rec=Recipe(n,items,'normal',checked['kind']);rows[n].append(rec)
            for i in items:consumers[i].append(rec)
        for n,items in self.special_targets.items():
            if self.match(items,state,'special')['status']=='available':
                rec=Recipe(n,items,'special','special');rows[n].append(rec)
                for i in items:consumers[i].append(rec)
        return rows,consumers

    def plan(self,target,state=None,owned=(),mode='progression'):
        if target not in self.by_name or mode not in ('classic','progression'):raise ValueError('Unknown target or policy.')
        state=self.validate_state(state);owned=set(owned)
        if not owned<=self.by_name.keys():raise ValueError('Unknown owned species.')
        if target in owned:return dict(status='found',result=target,steps=[],missing=[],operations=0,conditions=[])
        recipes,consumers=self._state_index(state,owned)
        plan_rows={}
        for n,r in self.by_name.items():
            b,u,_,_=self._gate(n,state,check_level=False)
            plan_rows[n]=dict(r,special=r['special'] or n in self.accident_only or bool(b or u))
        try:planned=bounded_optimize(plan_rows,recipes,consumers,target,owned,mode)
        except ValueError:
            from .fusion import Plan
            planned=Plan([target],0,[])
        steps=[]
        for rec in planned.steps:
            check=self.match(rec.ingredients,state,'special' if rec.kind=='special' else 'ordinary')
            if check['result']!=rec.result or check['status']!='available':raise RuntimeError('Plan failed replay.')
            steps.append(check)
        complete=bool(steps) and steps[-1]['result']==target
        conditions=['Missing species are separate acquisitions; encounter access not certified.'] if planned.missing else []
        if not complete:
            b,u,c,_=self._gate(target,state);conditions+=b+u+c
            conditions.append('No complete bounded verified route (up to 256 fusion occurrences/1024 leaves); accidents and uncertain states excluded.')
        return dict(status='found' if complete else 'incomplete',result=target,steps=steps,missing=planned.missing,operations=planned.operations,conditions=conditions)

    def _donor(self,d,state):
        n=d['name'];level=d.get('level')
        if n not in self.by_name:raise ValueError('Unknown demon.')
        row=self.by_name[n]
        level=row['level'] if level is None else level
        if type(level) is not int or not row['level']<=level<=(150 if state.get('level_cap_150') else 99):raise ValueError('Current level outside allowed species/game range.')
        skills=list(d['skills']) if d.get('skills') is not None else [s for s,l in row['skills'].items() if l<=level]
        if len(skills)!=len(set(skills)) or not set(skills)<=self.skills.keys():raise ValueError('Unknown or duplicate donor skill.')
        if not set(skills)<=self.transferable|set(row['skills']):raise ValueError('Nontransferable skill cannot be on this donor.')
        if any(s in row['skills'] and row['skills'][s]>level and s not in self.transferable for s in skills):raise ValueError('Unique skill not yet learned.')
        if len(skills)>(state.get('skill_slots') or 8):raise ValueError('Too many retained skills.')
        return n,level,skills

    def inheritance(self,ingredients,state=None,mode='ordinary',desired_skills=()):
        state=self.validate_state(state);donors=[self._donor(d,state) for d in ingredients]
        selected=list(desired_skills)
        if len(selected)!=len(set(selected)) or not set(selected)<=self.skills.keys():raise ValueError('Unknown or duplicate desired skills.')
        result=self.match([n for n,_,_ in donors],state,mode)
        result.update(native=[],available=[],selected=[],retained_skills=[],training=[],excluded=[],capacity=None)
        if not result['result'] or result['status'] not in ('available','conditional'):return result
        target=result['result'];row=self.by_name[target]
        native=[n for n,l in row['skills'].items() if l==0]
        pool={s for _,_,ss in donors for s in ss}
        available=sorted(pool&self.transferable-set(native));slots=state.get('skill_slots')
        required=set() if state.get('inheritance_violation') else set(native)
        result.update(native=native,available=available,excluded=sorted(pool-self.transferable),training=[dict(skill=n,level=l) for n,l in row['skills'].items() if l>0],capacity=None if slots is None else max(0,slots-len(required)))
        b=[];u=[]
        if slots is None:u.append('Confirm demon skill slot count (4-8).')
        if selected:
            if not set(selected)<=set(native)|set(available):b.append('Selected skill not in actual native or donor pool.')
            if not required<=set(selected):b.append('Without Inheritance Violation, retain every native starting skill.')
            if len(selected)>(slots or 8):b.append('Selected final skill set exceeds slots.')
        if len(required)>(slots or 8):b.append('Native starting set exceeds slots.')
        if any(d.get('level') is None or d.get('skills') is None for d in ingredients):u.append('Confirm material actual level and retained skills.')
        if state.get('recalled_divinity') or state.get('unforgotten_memories'):u.append('Exact fused level and learned skills cannot be replayed with active Recalled Divinity/Unforgotten Memories.')
        if state.get('warrior_conception'):result['conditions'].append('Warrior Conception stat gains not simulated; verify in-game preview.')
        if b:result['status']='blocked'
        elif u:result['status']='conditional'
        result['missing']+=b+u
        result['selected']=selected if not b else []
        result['retained_skills']=(selected or native) if not b else []
        result['source_ids']=sorted(set(result['source_ids']+SKILL))
        return result

    def essence(self,essence,target,current_skills=(),desired_skills=(),mode='skills',state=None,essence_owned=None):
        state=self.validate_state(state);e=self.essences.get(essence)
        if e is None or (target!='Nahobino' and target not in self.by_name) or mode not in ('skills','affinity'):raise ValueError('Unknown essence, target or mode.')
        current=list(current_skills);desired=list(desired_skills)
        if len(current)!=len(set(current)) or len(desired)!=len(set(desired)) or not set(current)|set(desired)<=self.skills.keys():raise ValueError('Invalid selected skills.')
        b=[];u=[];c=['One essence per use; replacement consumes it.'];refs=e['source_ids']+['smt5v-official','smt5v-arts']
        if essence_owned is False:b.append('Essence not owned.')
        elif essence_owned is None:u.append('Confirm essence in inventory.')
        if essence in PAID:
            bb,uu,cc,rr=self._gate(essence,state,ingredient=True,check_level=False);b+=bb;u+=uu;c+=cc;refs+=rr
        result=dict(result=target,essence=essence,mode=mode,native=[],available=[],selected=[],retained_skills=[],excluded=[],capacity=None,elems=None,ailments=None)
        if mode=='affinity':
            if target!='Nahobino':b.append('Only Nahobino can replace affinities from essence.')
            if not state.get('divine_amalgamation'):b.append('Requires Divine Amalgamation.')
            if not b:result.update(elems=e['elems'],ailments=e['ailments'])
        else:
            art=state.get('essence_arts');slots=state.get('skill_slots');eligible=[];excluded=[]
            if art is None:u.append('Confirm Art of Essences tier.')
            if slots is None:u.append('Confirm skill slots.')
            if len(current)>(slots or 8) or len(desired)>(slots or 8):b.append('Skill count exceeds available slots.')
            if target!='Nahobino' and not set(current)<=self.transferable|set(self.by_name[target]['skills']):b.append('Current skills contain foreign exclusive skills.')
            if target=='Nahobino' and (not set(current)<=self.transferable|self.nahobino_exclusive or 'Inspiring Leader' in current):b.append('Current Nahobino skills contain demon-only, innate or Magatsuhi labels.')
            for row in e['skills']:
                skill=row['name']
                if target=='Nahobino' and skill=='Inspiring Leader':excluded.append(skill);continue
                if row['exclusive'] and not (target==essence or target=='Nahobino' and (e['kind']=='proto' or essence=='Demi-fiend')):
                    excluded.append(skill);continue
                if row['art_required']>(art or 0):excluded.append(skill);continue
                eligible.append(skill)
            if target==essence and any(r['exclusive'] and r['name'] in desired and r['name'] not in current for r in e['skills']):u.append('Verify same-species exclusive recovery in the actual essence UI; Vengeance evidence incomplete.')
            if desired and not set(desired)<=set(current)|set(eligible):
                b.append('Desired skill not retained or unlocked from this essence.')
            result.update(available=eligible,excluded=excluded,capacity=slots,selected=desired if not b else [],retained_skills=(desired or current) if not b else [])
        result.update(status='blocked' if b else 'conditional' if u else 'available',conditions=c,missing=b+u,source_ids=sorted(set(refs)))
        return result

    def potential(self,target,element,current=None,sutras=0):
        if target not in self.by_name:raise ValueError('Unknown demon.')
        values=self.by_name[target]['smt5v']['potentials']
        if element not in values or type(sutras) is not int or not 0<=sutras<=99:raise ValueError('Unknown element or invalid count.')
        base=values[element]; cap=5 if element in ('healing','support') else 9
        if current is None:current=base
        if type(current) is not int or not base<=current<=cap or base<=0 and current!=base:raise ValueError('Invalid actual potential.')
        blocked=base<=0 and sutras>0
        applied=min(sutras,cap-current) if not blocked else 0
        return dict(status='blocked' if blocked else 'available',result=current+applied,target=target,element=element,base=base,current=current,cap=cap,requested=sutras,applied=applied,remaining=sutras-applied,conditions=['Sutra adds +1 only to an existing positive demon potential; these boosts do not pass through fusion. Item availability is not certified.'],missing=['Initial potential is zero or negative.'] if blocked else [],source_ids=['smt5v-sutra','smt5v-potential'])

    def plan_build(self,target,skills,state=None,owned=(),mode='progression'):
        from .smt5v_build import plan_build
        state=self.validate_state(state)
        if state.get('recalled_divinity') or state.get('unforgotten_memories'):
            return dict(status='incomplete',result=target,skills=list(skills),steps=[],missing=list(skills),conditions=['Disable Recalled Divinity and Unforgotten Memories for exact level/skill replay; their XP and level rounding is not modeled.'])
        return plan_build(self,target,skills,state,owned,mode)
