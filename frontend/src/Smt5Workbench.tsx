import {useEffect,useRef,useState} from 'react'
import {ArrowRight,Plus,X,BookOpen} from 'lucide-react'
import {message,type Entity,type Entry,type Save} from './api'
import {type PageData} from './Compendium'
import {Choice,PersonaChoice} from './ui'
import {useI18n,type MessageRef} from './i18n'
import {navigate} from './navigation'
import {Smt3Select,Smt3UnlockPicker} from './Smt3Select'
import {DemonFusionView,DemonTreeView,type DemonStateConfig,Materials,type Mode,NumberField,Result,RequestError,SkillPicker,useRequest,validIngredients,type Obj,obj,list,str,fmt} from './Smt4Workbench'

type VState={protagonist_level:number|null;rank_violation:boolean;inheritance_violation:boolean;new_game_plus:boolean;unlocked:string[]|null;dlc_enabled:string[]|null;skill_slots:number|null;essence_arts:number|null;divine_amalgamation:boolean;warrior_conception:boolean;unforgotten_memories:boolean;recalled_divinity:boolean;canon:'creation'|'vengeance'|null;godborn:boolean;level_cap_150:boolean}
const initial:VState={protagonist_level:null,rank_violation:false,inheritance_violation:false,new_game_plus:false,unlocked:null,dlc_enabled:null,skill_slots:null,essence_arts:null,divine_amalgamation:false,warrior_conception:false,unforgotten_memories:false,recalled_divinity:false,canon:null,godborn:false,level_cap_150:false}
function payload(game:string,s:VState){
 const {canon,godborn,level_cap_150,recalled_divinity,...common}=s
 return game==='smt5v'?{...common,canon,godborn,level_cap_150,recalled_divinity}:common
}
function VStateFields({game,state,onChange,entities}:{game:string;state:VState;onChange:(s:VState)=>void;entities:Entity[]}){
 const {t}=useI18n(),vv=game==='smt5v',patch=(v:Partial<VState>)=>onChange({...state,...v})
 const miracleRequest=useRequest(game),[miracles,setMiracles]=useState<Obj[]>(),[talismans,setTalismans]=useState<Obj[]>()
 async function reference(){const v=await miracleRequest.run<unknown>('miracles');if(v)setMiracles((Array.isArray(v)?v:list(obj(v).miracles)).map(obj))}
 async function talismanReference(){const v=await miracleRequest.run<unknown>('talismans');if(v)setTalismans(list(obj(v).talismans).map(obj))}
 return <fieldset className="smt3-state smt5-state"><legend>{t('smt3.state')}</legend>
  <div className="smt3-fields">
   <NumberField label={t('smt3.protagonist')} value={state.protagonist_level} min={1} max={vv&&state.level_cap_150?150:99} onChange={v=>patch({protagonist_level:v})}/>
   <NumberField label={t('smt5.skillSlots')} value={state.skill_slots} min={4} max={8} onChange={v=>patch({skill_slots:v})}/>
   {vv&&<Choice label={t('smt5.canon')} value={state.canon??'?'} onChange={v=>patch({canon:v==='?'?null:v as VState['canon']})}><option value="?">{t('smt5.canon')} · {t('smt3.unknown')}</option><option value="creation">{t('smt5.creation')}</option><option value="vengeance">{t('smt5.vengeance')}</option></Choice>}
  </div>
  <p className="muted">{t('smt5.stateHint')}</p>
  <label className="smt3-check"><input type="checkbox" checked={state.new_game_plus} onChange={e=>patch({new_game_plus:e.target.checked,...(!e.target.checked?{godborn:false}:{})})}/>{t('smt3.newGamePlus')}</label>
  {vv&&<><label className="smt3-check"><input type="checkbox" checked={state.godborn} disabled={!state.new_game_plus} onChange={e=>patch({godborn:e.target.checked})}/>{t('smt5.godborn')}</label>
    <label className="smt3-check"><input type="checkbox" checked={state.level_cap_150} onChange={e=>patch({level_cap_150:e.target.checked,protagonist_level:!e.target.checked&&(state.protagonist_level??0)>99?null:state.protagonist_level})}/>{t('smt5.levelCap')}</label></>}
  <details className="smt3-details"><summary>{t('smt5.miracles')}</summary>
   <div className="smt3-fields">
    {(['rank_violation','inheritance_violation','warrior_conception','divine_amalgamation'] as const).map((field,i)=><label className="smt3-check" key={field}><input type="checkbox" checked={state[field]} onChange={e=>patch({[field]:e.target.checked})}/>{t((['smt5.rankViolation','smt5.inheritanceViolation','smt5.warriorConception','smt5.divineAmalgamation'] as const)[i])}</label>)}
   </div>
   <label className="smt3-check"><input type="checkbox" checked={state.unforgotten_memories} onChange={e=>patch({unforgotten_memories:e.target.checked})}/>{t('smt5.unforgottenMemories')}</label>
   {vv&&<label className="smt3-check"><input type="checkbox" checked={state.recalled_divinity} onChange={e=>patch({recalled_divinity:e.target.checked})}/>{t('smt5.recalledDivinity')}</label>}
   <Choice label={t('smt5.essenceArts')} value={state.essence_arts===null?'?':String(state.essence_arts)} onChange={v=>patch({essence_arts:v==='?'?null:Number(v)})}><option value="?">{t('smt5.essenceArts')} · {t('smt3.unknown')}</option>{[0,1,2,3].map(n=><option key={n} value={String(n)}>{t('smt5.essenceArts')} {n}</option>)}</Choice>
   <div className="smt3-row"><button type="button" className="button" disabled={miracleRequest.busy} onClick={()=>void reference()}><BookOpen size={16}/>{t('smt5.miracles')}</button><RequestError error={miracleRequest.error}/></div>{miracles&&<div className="smt5-essence-results">{miracles.map((r,i)=><p key={i}><strong>{fmt(r.name)}</strong> {fmt(r.glory_cost??r.cost??r.glory)} {fmt(r.condition??r.prerequisite)} {fmt(r.effect??r.description)}</p>)}</div>}
  </details>
  {!vv&&<details className="smt3-details"><summary>{t('smt5.magatsuhiReference')}</summary><p className="muted">{t('smt5.magatsuhiHint')}</p><button type="button" className="button" onClick={()=>void talismanReference()} disabled={miracleRequest.busy}>{t('smt5.magatsuhiReference')}</button>{talismans&&<div className="smt5-essence-results">{talismans.map((r,i)=><p key={i}><strong>{fmt(r.skill)}</strong> · {fmt(r.races)}</p>)}</div>}</details>}
  {entities.some(e=>e.dlc)&&<details className="smt3-details"><summary>{t('smt4.dlc')}</summary><label className="smt3-check"><input type="checkbox" checked={state.dlc_enabled!==null} onChange={e=>patch({dlc_enabled:e.target.checked?[]:null})}/>{t('smt4.confirmDlc')}</label>{state.dlc_enabled!==null&&<Smt3UnlockPicker entities={entities.filter(e=>e.dlc)} value={state.dlc_enabled.filter(n=>n!=='Demi-fiend'||vv)} onChange={v=>patch({dlc_enabled:[...v,...(!vv&&state.dlc_enabled?.includes('Demi-fiend')?['Demi-fiend']:[])]})}/>} {!vv&&state.dlc_enabled!==null&&<label className="smt3-check"><input type="checkbox" checked={state.dlc_enabled.includes('Demi-fiend')} onChange={e=>patch({dlc_enabled:e.target.checked?[...state.dlc_enabled!,'Demi-fiend']:state.dlc_enabled!.filter(n=>n!=='Demi-fiend')})}/>Demi-fiend · {t('catalog.dlc')}</label>}</details>}
  <details className="smt3-details"><summary>{t('smt3.unlockNames')} {state.unlocked!==null?'('+state.unlocked.length+')':''}</summary><p className="muted">{t('smt4.unlockHint')}</p><label className="smt3-check"><input type="checkbox" checked={state.unlocked!==null} onChange={e=>patch({unlocked:e.target.checked?[]:null})}/>{t('smt3.unlockCheck')}</label>
   {state.unlocked!==null&&<><div className="smt3-row"><button type="button" className="text-button" onClick={()=>patch({unlocked:[]})}>{t('smt3.clearUnlocks')}</button><button type="button" className="text-button" onClick={()=>patch({unlocked:entities.map(e=>e.name)})}>{t('smt3.unlockAll')}</button></div><Smt3UnlockPicker entities={entities} value={state.unlocked} onChange={v=>patch({unlocked:v})}/></>}
  </details>
 </fieldset>
}
const vConfig:DemonStateConfig<VState>={initial,payload,Fields:VStateFields,scope:'smt5.scope'}
const vvConfig:DemonStateConfig<VState>={initial,payload,Fields:VStateFields,scope:'smt5v.scope'}
export function Smt5FusionView(props:PageData){return <DemonFusionView {...props} config={props.game.id==='smt5v'?vvConfig:vConfig}/>}
export function Smt5TreeView(props:PageData&{owned:string[];saved?:Entry;save:Save;library:()=>void}){return <DemonTreeView {...props} config={props.game.id==='smt5v'?vvConfig:vConfig}/>}
type Donor={name:string;level:number|null;skills:string[]|null}
const newDonor=(name=''):Donor=>({name,level:null,skills:null})
function DonorFields({value,change,entities,skills,max,label}:{value:Donor;change:(d:Donor)=>void;entities:Entity[];skills:string[];max:number;label:string}){
 const {t}=useI18n()
 return <fieldset className="smt3-donor-box"><legend>{label}</legend>
 <PersonaChoice name={value.name} label={t('smt3.demon')} onChange={n=>change(newDonor(n))} entities={entities} empty/>
 <NumberField label={t('smt3.currentLevel')} value={value.level} min={entities.find(e=>e.name===value.name)?.level??1} max={max} onChange={v=>change({...value,level:v})}/>
 <label className="smt3-check"><input type="checkbox" checked={value.skills!==null} onChange={e=>change({...value,skills:e.target.checked?[]:null})}/>{t('smt3.skillsReport')}</label>
 {value.skills!==null?<SkillPicker all={skills} value={value.skills} onChange={v=>change({...value,skills:v})} label={t('smt3.selectedSkills')}/>:<p className="muted">{t('smt3.nativeAssumption')}</p>}</fieldset>
}
function EssencePanel({game,entities,skills,selected,state,clear,parentResult}:{game:string;entities:Entity[];skills:string[];selected:Entity;state:VState;clear:()=>void;parentResult:(v:Obj|undefined)=>void}){
 const {t}=useI18n(),req=useRequest(game)
 const [essences,setEssences]=useState<Obj[]>(),[essence,setEssence]=useState(''),[target,setTarget]=useState(selected.name)
 const [current,setCurrent]=useState<string[]>([]),[wanted,setWanted]=useState<string[]>([]),[mode,setMode]=useState<'skills'|'affinity'>('skills')
 const [owned,setOwned]=useState<boolean|null>(null)
 const invalidate=()=>{req.clear();clear();parentResult(undefined)}
 const lastState=useRef(state);useEffect(()=>{if(lastState.current!==state){lastState.current=state;invalidate()}},[state])
 useEffect(()=>{const run=async()=>{const v=await req.run<unknown>('essences');if(v){const rows=Array.isArray(v)?v:list(obj(v).essences);setEssences(rows.map(r=>typeof r==='string'?{name:r}:obj(r)))}};void run()},[game])
 const entry=essences?.find(e=>str(e.name)===essence)
 const known=entry?Array.isArray(entry.skills)?list(entry.skills).map(v=>typeof v==='string'?v:str(obj(v).skill)||str(obj(v).name)).filter(Boolean):Object.keys(obj(entry.skills)):skills
 async function calculate(){parentResult(undefined);const v=await req.run<Obj>('essence',{essence,target,current_skills:current,desired_skills:mode==='skills'?wanted:[],mode,state:payload(game,state),essence_owned:owned});if(v)parentResult(v)}
 const choices=[{value:'',title:t('smt5.essenceSelect')},...(essences??[]).map(e=>({value:str(e.name),title:str(e.name_ja)?str(e.name)+' · '+str(e.name_ja):str(e.name),detail:fmt(e.level),search:str(e.name_ja)}))]
 return <div className="smt5-essence-panel">
  <p className="muted">{t('smt5.essenceHint')}</p>
  {!essences?<button type="button" className="button" disabled={req.busy} onClick={()=>void req.run<unknown>('essences').then(v=>{if(v)setEssences((Array.isArray(v)?v:list(obj(v).essences)).map(r=>typeof r==='string'?{name:r}:obj(r)))})}><BookOpen size={16}/>{t('smt5.essenceLoad')}</button>:<Smt3Select label={t('smt5.essenceSelect')} value={essence} options={choices} onChange={v=>{invalidate();setEssence(v);setWanted([])}} searchable showLabel/>}
  {entry&&<details className="smt3-details"><summary>{t('smt5.essenceReference')} · {essence}</summary><p>{fmt(entry.skills)}</p>{entry.affinities!=null&&<p>{fmt(entry.affinities)}</p>}</details>}
  <Choice label={t('smt5.recipient')} value={target==='Nahobino'?'Nahobino':'demon'} onChange={v=>{invalidate();setTarget(v==='Nahobino'?'Nahobino':selected.name);setMode('skills');setCurrent([]);setWanted([])}}><option value="Nahobino">{t('smt5.nahobino')}</option><option value="demon">{t('smt3.demon')}</option></Choice>
  {target!=='Nahobino'&&<PersonaChoice name={target} label={t('smt3.targetDemon')} entities={entities} onChange={v=>{invalidate();setTarget(v);setCurrent([])}}/>}
  <Choice label={t('smt3.mode')} value={mode} onChange={v=>{invalidate();setMode(v as typeof mode)}}><option value="skills">{t('smt5.essenceSkills')}</option><option value="affinity" disabled={target!=='Nahobino'}>{t('smt5.essenceAffinity')}</option></Choice>
  <Choice label={t('smt5.essenceOwned')} value={owned===null?'?':owned?'yes':'no'} onChange={v=>{invalidate();setOwned(v==='?'?null:v==='yes')}}><option value="?">{t('smt5.essenceOwned')} · {t('smt3.unknown')}</option><option value="yes">{t('smt5.essenceOwned')} · {t('smt3.yes')}</option><option value="no">{t('smt5.essenceOwned')} · {t('smt3.no')}</option></Choice>
  {mode==='skills'&&<><SkillPicker all={skills} value={current} label={t('smt5.currentSkills')} onChange={v=>{invalidate();setCurrent(v)}}/><SkillPicker all={Array.from(new Set([...known,...current]))} value={wanted} label={t('smt5.finalSkills')} onChange={v=>{invalidate();setWanted(v)}}/></>}
  <button type="button" className="button primary" disabled={!essence||req.busy||mode==='skills'&&!wanted.length} onClick={()=>void calculate()}>{t('smt5.essence')} <ArrowRight size={16}/></button><RequestError error={req.error}/>{req.busy&&<p role="status">{t('tree.loading')}</p>}
 </div>
}

function PotentialPanel({game,selected,parentResult,clear}:{game:string;selected:Entity;parentResult:(v:Obj|undefined)=>void;clear:()=>void}){
 const {t,school}=useI18n(),req=useRequest(game)
 const potentials=(selected.smt5v??selected.smt5)?.potentials??{}
 const fields=Object.keys(potentials)
 const [element,setElement]=useState(fields[0]??'phys'),[current,setCurrent]=useState<number|null>(null),[sutras,setSutras]=useState<number|null>(1)
 const invalidate=()=>{req.clear();clear();parentResult(undefined)}
 async function compute(){parentResult(undefined);const r=await req.run<Obj>('potential',{target:selected.name,element,current,sutras});if(r)parentResult(r)}
 return <div className="smt5-essence-panel">
  <p className="muted">{t('smt5.sutraHint')}</p>
  <Choice label={t('smt5.demonPotential')} value={element} onChange={v=>{invalidate();setElement(v);setCurrent(null)}}>{fields.map(e=><option key={e} value={e}>{school(e)} · {potentials[e]>0?'+'+potentials[e]:potentials[e]}</option>)}</Choice>
  <NumberField label={t('smt5.currentPotential')} value={current} min={-9} max={9} onChange={v=>{invalidate();setCurrent(v)}}/>
  <NumberField label={t('smt5.sutras')} value={sutras} min={0} max={99} onChange={v=>{invalidate();setSutras(v)}}/>
  <button type="button" className="button primary" disabled={req.busy||!fields.length||sutras===null} onClick={()=>void compute()}>{t('smt5.potentialEnhance')} <ArrowRight size={16}/></button><RequestError error={req.error}/>{req.busy&&<p role="status">{t('tree.loading')}</p>}
 </div>
}
export function Smt5BuildView({game,catalog,selected,metadata,saved,save,library}:PageData&{saved?:Entry;save:Save;library:()=>void}){
 const {t}=useI18n(),entities=catalog.entities,skills=catalog.skills.map(s=>s.name),goalSkills=catalog.skills.filter(s=>s.transferable||Object.prototype.hasOwnProperty.call(selected.skills,s.name)).map(s=>s.name),req=useRequest(game.id)
 const [state,setState]=useState(initial),[section,setSection]=useState<'direct'|'plan'|'essence'|'potential'>(saved?'plan':'direct')
 const [mode,setMode]=useState<Mode>('ordinary'),[ingredients,setIngredients]=useState<string[]>(['','']),[donors,setDonors]=useState<Donor[]>([newDonor(),newDonor()])
 const [owned,setOwned]=useState<Donor[]>([]),[wanted,setWanted]=useState<string[]>(saved?.payload.skills??[]),[result,setResult]=useState<Obj>()
 const [policy,setPolicy]=useState<'progression'|'classic'>('progression'),[title,setTitle]=useState(saved?.title??selected.name),[saveError,setSaveError]=useState<MessageRef>()
 const maximum=game.id==='smt5v'&&state.level_cap_150?150:99
 const clear=()=>{req.clear();setResult(undefined)}
 const updateMaterials=(v:string[])=>{clear();setDonors(v.map((n,i)=>n===donors[i]?.name?donors[i]:newDonor(n)));setIngredients(v)}
 async function compute(){clear();const s=payload(game.id,state);const v=await req.run<Obj>(section==='direct'?'inheritance':'plan-build',section==='direct'?{ingredients:donors,state:s,mode,desired_skills:wanted}:{target:selected.name,skills:wanted,state:s,owned,mode:policy});if(v)setResult(v)}
 return <section className="tool-page smt3-workbench-section smt4-workbench smt5-workbench"><div className="tool-head"><h1 className="display">{t('nav.build')}</h1><PersonaChoice entities={entities} name={selected.name} onChange={n=>navigate('build',n)} label={t('smt3.targetDemon')}/></div>
 <VStateFields game={game.id} state={state} entities={entities} onChange={v=>{clear();setState(v)}}/>
 <div className="smt3-tabs">{(['direct','plan','essence','potential'] as const).map(s=><button type="button" className={'button '+(s===section?'primary':'')} key={s} aria-pressed={s===section} onClick={()=>{clear();setSection(s);if(s==='plan')setWanted(old=>old.filter(n=>goalSkills.includes(n)))}}>{t(s==='direct'?'smt3.directSkills':s==='plan'?'smt3.skillPlan':s==='essence'?'smt5.essence':'smt5.potentialEnhance')}</button>)}</div>
 <div className="work-columns smt3-columns"><section>
 {section==='potential'?<PotentialPanel game={game.id} selected={selected} clear={clear} parentResult={setResult}/>:section==='essence'?<EssencePanel key={game.id} game={game.id} entities={entities} skills={skills} selected={selected} state={state} clear={clear} parentResult={setResult}/>:<>
 <SkillPicker all={section==='plan'?goalSkills:skills} value={wanted} onChange={v=>{clear();setWanted(v)}} label={t(section==='direct'?'smt5.finalSkills':'smt3.wanted')}/>
 {section==='plan'?<><div className="smt3-row"><label className="smt3-field">{t('smt4.specName')}<input maxLength={100} value={title} onChange={e=>setTitle(e.target.value)}/></label><button type="button" className="button" disabled={!wanted.length||wanted.some(n=>!goalSkills.includes(n))} onClick={()=>void save('build',{skills:wanted},title).catch(e=>setSaveError(message(e)))}>{t('smt4.saveBuild')}</button><button type="button" className="button" onClick={library}>{t('library.savedBuilds')}</button></div><p className="muted">{t('smt4.saveSpec')}</p><RequestError error={saveError}/>
 <Choice label={t('smt3.routeMode')} value={policy} onChange={v=>{clear();setPolicy(v as typeof policy)}}><option value="progression">{t('smt3.stricter')}</option><option value="classic">{t('smt3.classic')}</option></Choice><p className="muted">{t('smt3.planHint')}</p>
 {owned.map((d,i)=><div key={i}><DonorFields value={d} change={v=>{clear();setOwned(owned.map((x,j)=>j===i?v:x))}} entities={entities} skills={skills} max={maximum} label={t('smt3.donor')+' '+(i+1)}/><button type="button" className="text-button" onClick={()=>{clear();setOwned(owned.filter((_,j)=>j!==i))}}><X size={14}/>{t('smt3.removeDonor')}</button></div>)}
 <button type="button" className="text-button" disabled={owned.length>=12} onClick={()=>{clear();setOwned([...owned,newDonor()])}}><Plus size={16}/>{t('smt3.addDonor')}</button></>:<>
 <Materials entities={entities} ingredients={ingredients} mode={mode} setMode={m=>{clear();setMode(m);if(m==='ordinary')updateMaterials(ingredients.slice(0,2))}} setIngredients={updateMaterials} max={metadata.max_ingredients??4}/>
 {donors.map((d,i)=><fieldset key={i} className="smt3-donor-box"><legend>{d.name||t('fusion.ingredient',{number:i+1})}</legend><NumberField label={t('smt3.currentLevel')} min={entities.find(e=>e.name===d.name)?.level??1} value={d.level} max={maximum} onChange={v=>{clear();setDonors(donors.map((x,j)=>i===j?{...x,level:v}:x))}}/><label className="smt3-check"><input type="checkbox" checked={d.skills!==null} onChange={e=>{clear();setDonors(donors.map((x,j)=>i===j?{...x,skills:e.target.checked?[]:null}:x))}}/>{t('smt3.skillsReport')}</label>{d.skills!==null?<SkillPicker all={skills} value={d.skills} onChange={v=>{clear();setDonors(donors.map((x,j)=>i===j?{...x,skills:v}:x))}} label={t('smt3.selectedSkills')}/>:<p className="muted">{t('smt3.nativeAssumption')}</p>}</fieldset>)}</>}
 <button type="button" className="button primary" disabled={req.busy||(section==='plan'?(!wanted.length||owned.some(d=>!d.name)):!validIngredients(ingredients))} onClick={()=>void compute()}>{t(section==='plan'?'smt3.findSkillRoute':'smt3.analyzeSkills')} <ArrowRight size={16}/></button><RequestError error={req.error}/></>}
 </section><section>{result?<Result value={result} entities={entities}/>:<p className="muted">{t('smt3.noResults')}</p>}{req.busy&&<p role="status">{t('tree.loading')}</p>}</section></div></section>
}
