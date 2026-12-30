import { useEffect, useRef, useState, type ReactNode } from 'react'
import { ArrowRight, GitFork, Plus, Search, X } from 'lucide-react'
import { api, message, type Entity } from './api'
import { type PageData } from './Compendium'
import { Choice, Issue, PersonaChoice, Portrait } from './ui'
import { useI18n, type MessageKey, type MessageRef } from './i18n'
import { navigate } from './navigation'

type Obj = Record<string, unknown>
const endpoint = '/games/smt3/advanced'
const asObject = (value: unknown): Obj => typeof value === 'object' && value !== null && !Array.isArray(value) ? value as Obj : {}
const array = (value: unknown): unknown[] => Array.isArray(value) ? value : []
const strings = (value: unknown): string[] => array(value).filter((v): v is string => typeof v === 'string')
const str = (value: unknown) => typeof value === 'string' ? value : ''
const integer = (value: unknown) => typeof value === 'number' && Number.isFinite(value) ? value : undefined
const num = (value: string): number | null => value === '' ? null : Number(value)
const asText = (value: unknown): string => {
  if (typeof value === 'string' || typeof value === 'number') return String(value)
  if (typeof value === 'boolean') return value ? '✓' : '×'
  if (Array.isArray(value)) return value.map(asText).filter(Boolean).join(', ')
  if (value && typeof value === 'object') return Object.entries(value as Obj).filter(([,v])=>v!==null&&v!==undefined)
    .map(([k,v])=>k.replaceAll('_',' ')+': '+asText(v)).join(' · ')
  return ''
}
type State = {cursed:boolean; phase:number; deathstones:number; defeated:string[]|null; unlocked:string[]|null; protagonist_level:number|null; sacrifice_unlocked:boolean|null; new_game_plus:boolean}
type Draft = {target:string;names:[string,string];levels:[number|null,number|null,number|null];sacrifice:string;xp:number|null;state:State}
let skillDraft:Draft|undefined
const defaultState: State = {cursed:false,phase:0,deathstones:0,defeated:null,unlocked:null,protagonist_level:null,sacrifice_unlocked:null,new_game_plus:false}
const statusKeys:Record<string,MessageKey> = {
  found:'smt3.found',eligible:'smt3.eligible',conditional:'smt3.conditional',blocked:'smt3.blocked',
  unverified:'smt3.unverified',unsupported:'smt3.unsupported',no_recipe:'smt3.noRecipe',
  not_found:'smt3.noRecipe',incomplete:'smt3.incomplete',no_verified_route:'smt3.noPlan',
  possible:'smt3.eligible',not_possible:'smt3.blocked',verified:'smt3.computed',ready:'smt3.eligible',
}
function useRequest(){
  const [busy,setBusy]=useState(false),[error,setError]=useState<MessageRef>()
  const seq=useRef(0)
  async function run<T>(path:string,body?:unknown):Promise<T|undefined>{
    const id=++seq.current;setBusy(true);setError(undefined)
    try{
      const data=await (body===undefined?api<T>(endpoint+path):api<T>(endpoint+path,'POST',body))
      return seq.current===id?data:undefined
    }catch(e){if(seq.current===id)setError(message(e))}
    finally{if(seq.current===id)setBusy(false)}
  }
  function invalidate(){seq.current++;setBusy(false);setError(undefined)}
  return {busy,error,run,invalidate,cancel:()=>{seq.current++}}
}
function RequestIssue({error}:{error?:MessageRef}){
  const {t}=useI18n()
  return <Issue>{error&&t(error)}</Issue>
}
function NumberInput({label,value,onChange,min=0,max=255,required=false}:{label:string;value:number|null;onChange:(n:number|null)=>void;min?:number;max?:number;required?:boolean}){
  return <label className="smt3-field">{label}<input type="number" step={1} min={min} max={max} required={required}
    value={value??''} onChange={e=>onChange(num(e.target.value))}/></label>
}
function Tri({label,value,onChange}:{label:string;value:boolean|null;onChange:(b:boolean|null)=>void}){
  const {t}=useI18n()
  return <Choice label={label} value={value===null?'?':value?'yes':'no'} onChange={v=>onChange(v==='?'?null:v==='yes')}>
    <option value="?">{label}: {t('smt3.unknown')}</option>
    <option value="yes">{label}: {t('smt3.yes')}</option>
    <option value="no">{label}: {t('smt3.no')}</option>
  </Choice>
}
function StateFields({state,onChange,entities,disabled=false,hideStones=false}:{state:State;onChange:(s:State)=>void;entities:Entity[];disabled?:boolean;hideStones?:boolean}){
  const {t,personaLabel}=useI18n()
  const update=(patch:Partial<State>)=>onChange({...state,...patch})
  const fiends=entities.filter(e=>e.arcana==='Fiend')
  return <fieldset className="smt3-state" disabled={disabled}>
    <legend>{t('smt3.state')}</legend>
    <div className="smt3-fields">
      <label className="smt3-check"><input type="checkbox" checked={state.cursed} onChange={e=>update({cursed:e.target.checked})}/>{t('smt3.curse')}</label>
      <NumberInput label={t('smt3.phase')} value={state.phase} min={0} max={8} required onChange={n=>update({phase:n??0})}/>
      {!hideStones&&<NumberInput label={t('smt3.stones')} value={state.deathstones} max={999} required onChange={n=>update({deathstones:n??0})}/>}
      <NumberInput label={t('smt3.protagonist')} value={state.protagonist_level} min={1} onChange={n=>update({protagonist_level:n})}/>
      <Tri label={t('smt3.sacrificeUnlock')} value={state.sacrifice_unlocked} onChange={v=>update({sacrifice_unlocked:v})}/>
      <label className="smt3-check"><input type="checkbox" checked={state.new_game_plus} onChange={e=>update({new_game_plus:e.target.checked})}/>{t('smt3.newGamePlus')}</label>
    </div>
    <details className="smt3-details"><summary>{t('smt3.defeated')}</summary>
      <label className="smt3-check"><input type="checkbox" checked={state.defeated!==null} onChange={e=>update({defeated:e.target.checked?[]:null})}/>{t('smt3.unlockCheck')}</label>
      {state.defeated!==null&&<div className="smt3-check-list">{fiends.map(e=><label key={e.name} className="smt3-check">
        <input type="checkbox" checked={state.defeated!.includes(e.name)} onChange={v=>update({defeated:v.target.checked?[...state.defeated!,e.name]:state.defeated!.filter(x=>x!==e.name)})}/>{personaLabel(e)}
      </label>)}</div>}
    </details>
    <details className="smt3-details"><summary>{t('smt3.unlockNames')}</summary>
      <p className="muted">{t('smt3.unlockHint')}</p>
      <label className="smt3-check"><input type="checkbox" checked={state.unlocked!==null} onChange={e=>update({unlocked:e.target.checked?[]:null})}/>{t('smt3.unlockCheck')}</label>
      {state.unlocked!==null&&<><div className="smt3-row"><button type="button" className="text-button" onClick={()=>update({unlocked:entities.map(e=>e.name)})}>{t('smt3.unlockAll')}</button>
      <button type="button" className="text-button" onClick={()=>update({unlocked:[]})}>{t('smt3.clearUnlocks')}</button><span>{state.unlocked.length}</span></div>
      <select className="smt3-multiple" aria-label={t('smt3.unlockNames')} size={6} multiple value={state.unlocked} onChange={e=>update({unlocked:Array.from(e.target.selectedOptions,x=>x.value)})}>
        {entities.map(e=><option key={e.name} value={e.name}>{personaLabel(e)}</option>)}
      </select></>}
    </details>
  </fieldset>
}
function formatDetail(value:unknown,t:ReturnType<typeof useI18n>['t']):string{
  if(typeof value==='string'){
    const [code,...rest]=value.split(':')
    const keys: Record<string,MessageKey> = {
      protagonist_level:'smt3.protagonist',full_kagutsuchi:'smt3.fullPhase',sacrifice_after_ginza:'smt3.sacrificeUnlock',
      deathstone:'smt3.stones',defeated:'smt3.defeated',kagutsuchi_phase:'smt3.phase',unlocked:'smt3.unlockNames',
      unlock_unreported:'smt3.unlockHint',fiend_defeat_unreported:'smt3.defeated',sacrifice_unlock_unreported:'smt3.sacrificeUnlock',
      earned_sacrifice_xp_unreported:'smt3.sacrificeXP',post_sacrifice_level_curve_unverified:'smt3.resultLevel',
      origin_level:'smt3.currentLevel',level_up_event:'smt3.confirmedLevelUp',required_unlock:'smt3.unlockNames',
      natural_stat_history:'smt3.naturalStats',low_stat_rounding:'smt3.lowStatRounding',result_already_in_party:'smt3.alreadyOwned',
      overlevel_experience:'smt3.resultLevel',species_uses_base_levels_not_current_levels:'smt3.baseLevelsRule',
    }
    const label=keys[code]?t(keys[code]):code.includes('_')?code.replaceAll('_',' '):code
    return rest.length?label+': '+rest.join(':'):label
  }
  const o=asObject(value)
  if(o.code){
    const detail=Object.fromEntries(Object.entries(o).filter(([k,v])=>!['code','met'].includes(k)&&v!==null&&v!==undefined))
    const marker=o.met===true?'✓ ':o.met===false?'× ': '? '
    return marker+formatDetail(o.code,t)+(Object.keys(detail).length?' · '+asText(detail):'')
  }
  return asText(value)
}
function ResultCard({value,entities,children}:{value:Obj;entities:Entity[];children?:ReactNode}){
  const {t,personaLabel}=useI18n()
  const status=str(value.status),result=str(value.result)||str(value.target)
  const displayStatus=status==='found'&&array(value.assumptions).length?'conditional':status
  const entity=entities.find(e=>e.name===result)
  return <section className="smt3-result" data-smt3-status={status||'reference'} aria-live="polite">
    <header className="smt3-result-header">
      {entity&&<Portrait entity={entity}/>}
      <div><h3>{entity?personaLabel(entity):result||t('smt3.status')}</h3>
      {displayStatus&&<span className={'smt3-status smt3-'+displayStatus}>{statusKeys[displayStatus]?t(statusKeys[displayStatus]):displayStatus.replaceAll('_',' ')}</span>}</div>
    </header>
    <div className="smt3-metrics">
      {integer(value.result_base_level)!==undefined&&<span>{t('smt3.baseLevel')}: {integer(value.result_base_level)}</span>}
      {Object.prototype.hasOwnProperty.call(value,'result_level')&&<span>{t('smt3.resultLevel')}: {integer(value.result_level)??t('smt3.unknown')}</span>}
      {integer(value.deathstones_used)!==undefined&&<span>{t('smt3.usedStones')}: {integer(value.deathstones_used)}</span>}
      {!!value.xp_gain&&<span>{t('smt3.sacrificeXP')}: {asText(value.xp_gain)}</span>}
    </div>
    {([['conditions','smt3.conditions'],['missing','smt3.missing'],['assumptions','smt3.assumptions'],['limits','common.sourceFallback']] as const).map(([field,label])=>
      array(value[field]).length>0&&<div className="smt3-condition-list" key={field}><h4>{t(label)}</h4><ul>{array(value[field]).map((v,i)=><li key={i}>{formatDetail(v,t)}</li>)}</ul></div>)}
    {strings(value.source_ids).length>0&&<p className="muted">{t('smt3.sources')}: {strings(value.source_ids).join(', ')}</p>}
    {children}
  </section>
}
type RecipeState = Obj & {result?:string;ingredients?:string[];sacrifice?:string|null}
type Reverse = {status:string;target:string;recipes:RecipeState[];total:number;offset:number;limit:number;truncated:boolean}
function RecipeList({page,entities,choose,onPage,busy}:{page:Reverse;entities:Entity[];choose:(r:RecipeState)=>void;onPage:(n:number)=>void;busy:boolean}){
  const {t,personaLabel}=useI18n()
  const names=(n:string)=>personaLabel(entities.find(e=>e.name===n)??{name:n})
  return <div className="smt3-reverses" data-smt3-recipe-list>
    {page.total===0?<p className="muted">{t('smt3.noStateRecipes')}</p>:<>
      <div className="smt3-row"><span>{page.offset+1}–{Math.min(page.offset+page.recipes.length,page.total)} / {page.total}</span>
        <button type="button" className="button" disabled={busy||page.offset===0} onClick={()=>onPage(Math.max(0,page.offset-page.limit))}>{t('smt3.previousPage')}</button>
        <button type="button" className="button" disabled={busy||!page.truncated} onClick={()=>onPage(page.offset+page.limit)}>{t('smt3.nextPage')}</button></div>
      <div className="recipe-list">{page.recipes.map((r,i)=><button type="button" disabled={busy} key={i} onClick={()=>choose(r)}>
        <span><strong>{strings(r.ingredients).map(names).join(' + ')}{r.sacrifice?' + '+names(r.sacrifice)+' ('+t('smt3.sacrifice')+')':''}</strong>
          <small>{asText(r.kind)} · {array(r.conditions).map(v=>formatDetail(v,t)).join(' · ')}{array(r.assumptions).length?' · '+t('smt3.conditional'):''}</small></span><ArrowRight size={17}/></button>)}</div>
    </>}
  </div>
}


function ConditionalCalculator({catalog,selected}:PageData){
  const {t}=useI18n(), entities=catalog.entities
  const [state,setState]=useState<State>(defaultState)
  const [names,setNames]=useState<[string,string]>(['',''])
  const [levels,setLevels]=useState<[number|null,number|null,number|null]>([null,null,null])
  const [sacrifice,setSacrifice]=useState(''),[xp,setXP]=useState<number|null>(null)
  const [includeSacrifice,setIncludeSacrifice]=useState(true)
  const [result,setResult]=useState<Obj>(),[page,setPage]=useState<Reverse>()
  const req=useRequest()
  const clear=()=>{req.invalidate();setResult(undefined);setPage(undefined)}
  useEffect(()=>{clear()},[selected.name])
  const updateState=(s:State)=>{setState(s);clear()}
  const updateName=(i:number,n:string)=>{setNames(old=>old.map((v,j)=>j===i?n:v) as [string,string]);setLevels(old=>old.map((v,j)=>j===i?null:v) as typeof levels);setResult(undefined);req.invalidate()}
  const chosenNames=[...names,...(sacrifice?[sacrifice]:[])]
  const valid=names.every(Boolean)&&new Set(chosenNames).size===chosenNames.length
  async function calculate(){
    const body={...state,ingredients:names,sacrifice:sacrifice||null,
      material_levels:levels.some(v=>v!==null)?levels.slice(0,sacrifice?3:2):null,
      sacrifice_xp:sacrifice?xp:null}
    setResult(undefined)
    const value=await req.run<Obj>('/fuse',body)
    if(value)setResult(value)
  }
  async function recipes(offset=0){
    setPage(undefined)
    const value=await req.run<Reverse>('/recipes',{...state,target:selected.name,include_sacrifice:includeSacrifice,offset,limit:40})
    if(value)setPage(value)
  }
  const choose=(r:RecipeState)=>{
    const a=strings(r.ingredients)
    if(a.length!==2)return
    setNames([a[0],a[1]]);setSacrifice(str(r.sacrifice));setLevels([null,null,null]);setXP(null);setResult(undefined)
    document.getElementById('smt3-direct-form')?.scrollIntoView({block:'nearest'})
  }
  return <section className="smt3-workbench-section">
    <StateFields state={state} onChange={updateState} entities={entities} disabled={req.busy}/>
    <div className="work-columns smt3-columns">
      <section id="smt3-direct-form">
        <h2 className="subhead">{t('smt3.advanced')}</h2>
        <form onSubmit={e=>{e.preventDefault();void calculate()}}><fieldset disabled={req.busy} className="form">
          {names.map((name,i)=><div className="smt3-donor-box" key={i}>
            <PersonaChoice empty label={t('fusion.ingredient',{number:i+1})} entities={entities} name={name} onChange={n=>updateName(i,n)}/>
            <NumberInput label={t('smt3.currentLevel')} value={levels[i]} min={entities.find(e=>e.name===name)?.level??1} onChange={n=>{setLevels(v=>v.map((x,j)=>j===i?n:x) as typeof levels);setResult(undefined)}}/>
          </div>)}
          <div className="smt3-donor-box">
            <PersonaChoice empty label={t('smt3.sacrifice')} entities={entities} name={sacrifice} onChange={n=>{setSacrifice(n);setLevels(v=>[v[0],v[1],null]);setXP(null);setResult(undefined)}}/>
            {sacrifice&&<>
              <NumberInput label={t('smt3.sacrificeLevel')} value={levels[2]} min={entities.find(e=>e.name===sacrifice)?.level??1} onChange={n=>{setLevels(v=>[v[0],v[1],n]);setResult(undefined)}}/>
              <NumberInput label={t('smt3.sacrificeXP')} value={xp} max={2147483647} onChange={n=>{setXP(n);setResult(undefined)}}/>
              {state.phase!==8&&<Issue>{t('smt3.sacrificeUnavailable')}</Issue>}
            </>}
          </div>
          <RequestIssue error={req.error}/>
          <button type="submit" className="button primary" disabled={!valid||req.busy}>{t(req.busy?'fusion.calculating':'fusion.calculate')} <ArrowRight size={17}/></button>
        </fieldset></form>
        {result&&<ResultCard value={result} entities={entities}>
          {!!array(result.assumptions).length&&<p className="muted">{t('smt3.conditionalNotice')}</p>}
          {str(result.result)&&<button type="button" className="text-button" onClick={()=>navigate('tree',str(result.result))}><GitFork size={16}/> {t('catalog.fusionTree')}</button>}
          {result.status==='found'&&str(result.result)&&<button type="button" className="button" onClick={()=>{skillDraft={target:str(result.result),names,levels,sacrifice,xp,state};navigate('build',str(result.result))}}>{t('smt3.inheritance')}</button>}
        </ResultCard>}
      </section>
      <section>
        <h2 className="subhead">{t('smt3.recipesState')}</h2>
        <PersonaChoice label={t('fusion.recipeTarget')} entities={entities} name={selected.name} onChange={n=>navigate('fusion',n)}/>
        <label className="smt3-check"><input type="checkbox" checked={includeSacrifice} onChange={e=>{setIncludeSacrifice(e.target.checked);setPage(undefined)}}/>{t('smt3.includeSacrifices')}</label>
        <button type="button" className="button primary" disabled={req.busy} onClick={()=>void recipes()}><Search size={16}/> {t('smt3.findRecipes')}</button>
        {!page&&<p className="muted">{t('smt3.noResults')}</p>}
        {page&&<RecipeList page={page} entities={entities} choose={choose} onPage={n=>void recipes(n)} busy={req.busy}/>}
      </section>
    </div>
  </section>
}
function EvolutionPanel({catalog,selected}:PageData){
  const {t,personaLabel}=useI18n(),entities=catalog.entities
  const [origin,setOrigin]=useState(selected.name),[level,setLevel]=useState<number|null>(selected.level)
  const [state,setState]=useState<State>(defaultState),[confirmed,setConfirmed]=useState<boolean|null>(null),[already,setAlready]=useState<boolean|null>(null)
  const [result,setResult]=useState<Obj>(),[requirements,setRequirements]=useState<Obj[]>()
  useEffect(()=>{setRequirements(undefined)},[selected.name])
  const req=useRequest()
  function updateOrigin(name:string){setOrigin(name);setLevel(entities.find(e=>e.name===name)?.level??null);setResult(undefined)}
  async function evolve(){setResult(undefined);const r=await req.run<Obj>('/evolve',{origin,current_level:level,protagonist_level:state.protagonist_level,
    unlocked:state.unlocked,level_up_confirmed:confirmed,already_owned:already});if(r)setResult(r)}
  async function find(){setRequirements(undefined);const r=await req.run<Obj[]>('/evolution-requirements?target='+encodeURIComponent(selected.name));if(r)setRequirements(r)}
  return <div className="work-columns smt3-columns">
    <section>
      <h2 className="subhead">{t('smt3.evolution')}</h2>
      <form className="form" onSubmit={e=>{e.preventDefault();void evolve()}}><fieldset disabled={req.busy} className="form">
        <PersonaChoice label={t('smt3.origin')} entities={entities} name={origin} onChange={updateOrigin}/>
        <NumberInput label={t('smt3.currentLevel')} value={level} min={entities.find(e=>e.name===origin)?.level??1} required onChange={n=>{setLevel(n);setResult(undefined)}}/>
        <NumberInput label={t('smt3.protagonist')} value={state.protagonist_level} min={1} onChange={n=>{setState(v=>({...v,protagonist_level:n}));setResult(undefined)}}/>
        <Tri label={t('smt3.confirmedLevelUp')} value={confirmed} onChange={v=>{setConfirmed(v);setResult(undefined)}}/>
        <Tri label={t('smt3.alreadyOwned')} value={already} onChange={v=>{setAlready(v);setResult(undefined)}}/>
        <details className="smt3-details"><summary>{t('smt3.unlockNames')}</summary>
          <label className="smt3-check"><input type="checkbox" checked={state.unlocked!==null} onChange={e=>{setState(v=>({...v,unlocked:e.target.checked?[]:null}));setResult(undefined)}}/>{t('smt3.unlockCheck')}</label>
          {state.unlocked!==null&&<select className="smt3-multiple" size={6} multiple aria-label={t('smt3.unlockNames')} value={state.unlocked} onChange={e=>{setState(v=>({...v,unlocked:Array.from(e.target.selectedOptions,x=>x.value)}));setResult(undefined)}}>
            {entities.map(e=><option key={e.name} value={e.name}>{personaLabel(e)}</option>)}
          </select>}
        </details>
        <RequestIssue error={req.error}/>
        <button type="submit" className="button primary" disabled={req.busy||level===null}>{t('smt3.evolveButton')} <ArrowRight size={17}/></button>
      </fieldset></form>
      {result&&<ResultCard value={result} entities={entities}><p>{t('smt3.currentLevel')}: {integer(result.origin_min_level)??t('smt3.unknown')} · {t('smt3.protagonist')}: {integer(result.protagonist_min_level)??t('smt3.unknown')}</p></ResultCard>}
    </section>
    <section><h2 className="subhead">{t('smt3.evolutionReverse')}</h2>
      <PersonaChoice label={t('fusion.recipeTarget')} entities={entities} name={selected.name} onChange={name=>navigate('fusion',name)}/>
      <button type="button" className="button primary" disabled={req.busy} onClick={()=>void find()}>{t('smt3.findRecipes')}</button>
      {requirements?.length===0&&<p>{t('smt3.noStateRecipes')}</p>}
      {requirements?.map((row,i)=><article className="smt3-donor-box" key={i}>
        <strong>{personaLabel(entities.find(e=>e.name===str(row.origin))??{name:str(row.origin)})} → {personaLabel(selected)}</strong>
        <p>{t('smt3.currentLevel')}: {asText(row.origin_min_level)} · {t('smt3.protagonist')}: {asText(row.protagonist_min_level)}</p>
        {!!row.required_unlock&&<p>{t('smt3.unlockNames')}: {asText(row.required_unlock)}</p>}
        <button type="button" className="text-button" onClick={()=>{updateOrigin(str(row.origin));setLevel(integer(row.origin_min_level)??null)}}>{t('smt3.chooseRecipe')}</button>
      </article>)}
    </section>
  </div>
}
const statKeys=['Strength','Magic','Vitality','Agility','Luck'] as const
function VectorInput({label,values,onChange,min=0,max=40}:{label:string;values:number[];onChange:(v:number[])=>void;min?:number;max?:number}){
  const {t}=useI18n()
  return <fieldset className="smt3-vector"><legend>{label}</legend>
    {statKeys.map((k,i)=><NumberInput key={k} label={t(`stat.${k}`)} value={values[i]??min} min={min} max={max} required onChange={n=>onChange(values.map((x,j)=>j===i?(n??min):x))}/>)}
  </fieldset>
}
function MitamaPanel({catalog,selected}:PageData){
  const {t}=useI18n(),entities=catalog.entities
  const candidates=entities.filter(e=>!['Element','Mitama'].includes(e.arcana))
  const initial=candidates.find(e=>e.name===selected.name)??candidates[0]
  const [target,setTarget]=useState(initial.name),[mitama,setMitama]=useState('Ara Mitama')
  const [current,setCurrent]=useState([...initial.stats]),[natural,setNatural]=useState([...initial.stats])
  const [growth,setGrowth]=useState([0,0,0,0,0]),[incense,setIncense]=useState([0,0,0,0,0])
  const [initialStats,setInitialStats]=useState([...initial.stats]),[customInitial,setCustomInitial]=useState(false)
  const [history,setHistory]=useState<'unknown'|'natural'|'growth'>('unknown')
  const [level,setLevel]=useState<number|null>(initial.level),[mc,setMC]=useState<number|null>(null)
  const [result,setResult]=useState<Obj>()
  const req=useRequest()
  const change=(name:string)=>{const entity=candidates.find(e=>e.name===name)!;setTarget(name);setCurrent([...entity.stats]);setNatural([...entity.stats]);setInitialStats([...entity.stats]);setGrowth([0,0,0,0,0]);setIncense([0,0,0,0,0]);setLevel(entity.level);setResult(undefined)}
  async function calc(){
    setResult(undefined)
    const r=await req.run<Obj>('/enhance',{target,mitama,current_stats:current,natural_stats:history==='natural'?natural:null,
      accumulated_growth:history==='growth'?growth:null,incense:history==='growth'?incense:null,
      initial_stats:history==='growth'&&customInitial?initialStats:null,current_level:level,protagonist_level:mc})
    if(r)setResult(r)
  }
  return <section>
    <h2 className="subhead">{t('smt3.enhancement')}</h2>
    <form className="form" onSubmit={e=>{e.preventDefault();void calc()}}><fieldset disabled={req.busy} className="form">
      <div className="smt3-fields">
        <PersonaChoice label={t('smt3.demon')} entities={candidates} name={target} onChange={change}/>
        <PersonaChoice label={t('smt3.mitama')} entities={entities.filter(e=>e.arcana==='Mitama')} name={mitama} onChange={n=>{setMitama(n);setResult(undefined)}}/>
        <NumberInput label={t('smt3.currentLevel')} value={level} min={candidates.find(e=>e.name===target)?.level??1} onChange={n=>{setLevel(n);setResult(undefined)}}/>
        <NumberInput label={t('smt3.protagonist')} value={mc} min={1} onChange={n=>{setMC(n);setResult(undefined)}}/>
      </div>
      <VectorInput label={t('smt3.currentStats')} values={current} min={1} onChange={v=>{setCurrent(v);setResult(undefined)}}/>
      <Choice label={t('smt3.historyMode')} value={history} onChange={v=>{setHistory(v as typeof history);setResult(undefined)}}>
        <option value="unknown">{t('smt3.unknownHistory')}</option><option value="natural">{t('smt3.naturalHistory')}</option><option value="growth">{t('smt3.growthHistory')}</option>
      </Choice>
      {history==='natural'&&<VectorInput label={t('smt3.naturalStats')} values={natural} min={1} onChange={v=>{setNatural(v);setResult(undefined)}}/>}
      {history==='growth'&&<><VectorInput label={t('smt3.growth')} values={growth} onChange={v=>{setGrowth(v);setResult(undefined)}}/>
        <VectorInput label={t('smt3.incense')} values={incense} onChange={v=>{setIncense(v);setResult(undefined)}}/>
        <label className="smt3-check"><input type="checkbox" checked={customInitial} onChange={e=>{setCustomInitial(e.target.checked);setResult(undefined)}}/>{t('smt3.initialStats')}</label>
        {customInitial&&<VectorInput label={t('smt3.initialStats')} values={initialStats} min={1} onChange={v=>{setInitialStats(v);setResult(undefined)}}/>}</>}
      <RequestIssue error={req.error}/>
      <button className="button primary" disabled={req.busy} type="submit">{t('smt3.calculateEnhance')} <ArrowRight size={17}/></button>
    </fieldset></form>
    {result&&<ResultCard value={result} entities={entities}>
      {array(result.before).length===5&&<dl className="smt3-stat-results">{statKeys.map((k,i)=>{
        const before=array(result.before)[i],lo=array(result.after_min)[i],hi=array(result.after_max)[i],after=array(result.after)[i]
        return <div key={k}><dt>{t(`stat.${k}`)}</dt><dd>{asText(before)} → {after!==undefined?asText(after):lo!==undefined&&hi!==undefined?lo===hi?asText(lo):asText(lo)+'–'+asText(hi):'?'}</dd></div>})}</dl>}
    </ResultCard>}
  </section>
}


type DonorValue = {name:string;level:number|null;skills:string[]|null;variant:string|null;variant_available:boolean|null}
const emptyDonor=():DonorValue=>({name:'',level:null,skills:null,variant:null,variant_available:null})
function SkillPicker({names,chosen,onChange,label,maximum=8}:{names:string[];chosen:string[];onChange:(s:string[])=>void;label:string;maximum?:number}){
  const {t}=useI18n()
  const [query,setQuery]=useState('')
  const shown=names.filter(s=>s.toLowerCase().includes(query.trim().toLowerCase()))
  return <section className="smt3-skill-picker">
    <h3>{label} ({chosen.length}/{maximum})</h3>
    <div className="smt3-selected-skills">{chosen.map(s=><button type="button" className="button" key={s} onClick={()=>onChange(chosen.filter(x=>x!==s))}>{s}<X size={14}/></button>)}</div>
    <label className="search"><Search size={16}/><input type="search" aria-label={t('smt3.skillFilter')} placeholder={t('smt3.skillFilter')} value={query} onChange={e=>setQuery(e.target.value)}/></label>
    <div className="smt3-skill-options">{shown.map(s=><label key={s} className="smt3-check">
      <input type="checkbox" checked={chosen.includes(s)} disabled={!chosen.includes(s)&&chosen.length>=maximum}
        onChange={e=>onChange(e.target.checked?[...chosen,s]:chosen.filter(x=>x!==s))}/>{s}
    </label>)}</div>
  </section>
}
function DonorFields({donor,label,entities,allSkills,onChange,disabled=false}:{donor:DonorValue;label:string;entities:Entity[];allSkills:string[];onChange:(d:DonorValue)=>void;disabled?:boolean}){
  const {t}=useI18n()
  const entity=entities.find(e=>e.name===donor.name)
  const [variants,setVariants]=useState<Obj[]>()
  const req=useRequest()
  const setName=(name:string)=>{req.invalidate();setVariants(undefined);onChange({...emptyDonor(),name});if(name)void loadVariants(name)}
  async function loadVariants(name=donor.name){
    if(!name)return
    const output=await req.run<Obj>('/skill-options?target='+encodeURIComponent(name))
    if(output)setVariants(array(output.variants).map(asObject).filter(v=>v.verified===true))
  }
  return <fieldset className="smt3-donor-box" disabled={disabled}>
    <legend>{label}</legend>
    <PersonaChoice empty label={label} entities={entities} name={donor.name} onChange={setName}/>
    <NumberInput label={t('smt3.currentLevel')} value={donor.level} min={donor.variant?1:entity?.level??1} max={99} onChange={n=>onChange({...donor,level:n})}/>
    {donor.name&&<>
      <details className="smt3-details" onToggle={e=>{if(e.currentTarget.open&&!variants&&!req.busy)void loadVariants()}}><summary>{t('smt3.variant')}</summary>
        <RequestIssue error={req.error}/>
        {!!variants?.length&&<Choice label={t('smt3.variant')} value={donor.variant??''} onChange={v=>onChange({...donor,variant:v||null,variant_available:null,level:null,skills:null})}>
          <option value="">{t('smt3.unknown')}</option>
          {variants.map(v=><option key={str(v.variant)} value={str(v.variant)}>{str(v.variant)} · {t('common.level',{level:integer(v.level)??0})}</option>)}
        </Choice>}
        {variants?.length===0&&<p className="muted">{t('smt3.noResults')}</p>}
        {donor.variant&&<>
          <p className="muted">{asText(variants?.find(v=>v.variant===donor.variant)?.condition)}</p>
          <label className="smt3-check"><input type="checkbox" checked={donor.variant_available===true} onChange={e=>onChange({...donor,variant_available:e.target.checked})}/>{t('smt3.variantConfirmed')}</label>
        </>}
      </details>
      <label className="smt3-check"><input type="checkbox" checked={donor.skills!==null} onChange={e=>onChange({...donor,skills:e.target.checked?[]:null})}/>{t('smt3.skillsReport')}</label>
      {donor.skills===null?<p className="muted">{t('smt3.nativeAssumption')}</p>:
        <SkillPicker names={allSkills} chosen={donor.skills} label={t('catalog.skills')} onChange={s=>onChange({...donor,skills:s})}/>}
    </>}
  </fieldset>
}
function SkillResult({value,entities}:{value:Obj;entities:Entity[]}){
  const {t,personaLabel}=useI18n()
  const capacity=asObject(value.capacity)
  const steps=array(value.steps).map(asObject)
  return <ResultCard value={value} entities={entities}>
    {!!value.selection&&<p><strong>{t('smt3.selection')}: </strong>{value.selection==='manual_select'?t('smt3.versionHD'):t('smt3.versionPS2')}</p>}
    {Object.keys(capacity).length>0&&<div className="smt3-metrics">
      <span>{t('smt3.capacity')}: {integer(capacity.effective_slots)??t('smt3.unknown')}</span>
      <span>{t('smt3.openSlots')}: {asText(capacity.open_slots)}</span>
      <span>{t('smt3.sourceSlots')}: {asText(capacity.source_slots)}</span>
      <span>{t('smt3.formulaSlots')}: {asText(capacity.formula_slots)}</span>
    </div>}
    {!!array(value.native).length&&<div><h4>{t('catalog.innate')}</h4><p>{array(value.native).map(asText).join(', ')}</p></div>}
    {!!array(value.eligible).length&&<details className="smt3-details"><summary>{t('smt3.skillCandidates')}</summary>
      <ul>{array(value.eligible).map(asObject).map((v,i)=><li key={i}>{asText(v.skill)} · {strings(v.donors).join(', ')}</li>)}</ul>
    </details>}
    {!!array(value.wanted).length&&array(value.wanted).some(v=>typeof v==='object')&&<div><h4>{t('smt3.inheritanceReason')}</h4>
      <ul>{array(value.wanted).map(asObject).map((v,i)=><li key={i}>{asText(v.skill)} · {asText(v.status).replaceAll('_',' ')} {v.learn_level? t('common.level',{level:integer(v.learn_level)??0}):''}</li>)}</ul></div>}
    {!!array(value.blocked).length&&<div><h4>{t('smt3.blocked')}</h4><ul>{array(value.blocked).map((v,i)=><li key={i}>{asText(v)}</li>)}</ul></div>}
    {!!steps.length&&<div className="smt3-plan-steps"><h3>{t('smt3.planSteps')}</h3>
      {steps.map((step,i)=>{
        const id=integer(step.id)??i+1,entity=entities.find(e=>e.name===str(step.name))
        const type=str(step.kind)
        const kinds:Record<string,MessageKey>={owned:'common.owned',owned_training:'smt3.ownedTraining',native_acquisition:'smt3.nativeAcquisition',fusion:'nav.fusion',conditional_fusion:'smt3.conditionalMode'}
        const training=array(step.training),retained=strings(step.skills),inherited=strings(step.selected_inherited)
        return <article className="smt3-step" key={id}><header><span>{id}</span>{entity&&<Portrait entity={entity}/>}<div><strong>{entity?personaLabel(entity):str(step.name)}</strong><small>{kinds[type]?t(kinds[type]):type.replaceAll('_',' ')} · {integer(step.level)!==undefined?t('common.level',{level:integer(step.level)!}):t('smt3.resultLevel')+': '+t('smt3.unknown')}</small></div></header>
          {!!array(step.ingredients).length&&<p>{t('fusion.ingredients')}: {array(step.ingredients).map(id=>'#'+asText(id)).join(' + ')}</p>}
          {!!training.length&&<p>{t('smt3.training')}: {training.map(asText).join(' · ')}</p>}
          {!!inherited.length&&<p>{t('smt3.inheritance')}: {inherited.join(', ')}</p>}
          {!!strings(step.discarded).length&&<p>{t('smt3.discarded')}: {strings(step.discarded).join(', ')}</p>}
          {!!retained.length&&<p>{t('smt3.selectedSkills')}: {retained.join(', ')}</p>}
          {!!step.condition&&<p className="muted">{asText(step.condition)}</p>}
          {!!step.variant&&<p className="muted">{t('smt3.variant')}: {asText(step.variant)}</p>}
        </article>})}
    </div>}
    {!!value.fusion&&<details className="smt3-details"><summary>{t('smt3.state')}</summary><ResultCard value={asObject(value.fusion)} entities={entities}/></details>}
  </ResultCard>
}
export function Smt3Build({catalog,selected,saved,save,library}:PageData & {saved?:import('./api').Entry;save:import('./api').Save;library:()=>void}){
  const {t,personaLabel}=useI18n(),entities=catalog.entities
  const [options,setOptions]=useState<Obj>(),[wanted,setWanted]=useState<string[]>(saved?.payload.skills??[])
  const draft=useRef(skillDraft?.target===selected.name?skillDraft:undefined).current
  useEffect(()=>{skillDraft=undefined},[])
  const [view,setView]=useState<'direct'|'plan'>(draft?'direct':'plan'),[version,setVersion]=useState<'hd'|'hd_prepatch'|'ps2'>('hd')
  const [mode,setMode]=useState<'fusion'|'conditional'|'mitama'>(draft?'conditional':'fusion')
  const [donors,setDonors]=useState<[DonorValue,DonorValue]>(draft?[{...emptyDonor(),name:draft.names[0],level:draft.levels[0]},{...emptyDonor(),name:draft.names[1],level:draft.levels[1]}]:[emptyDonor(),emptyDonor()])
  const [sacrifice,setSacrifice]=useState<DonorValue>(draft?{...emptyDonor(),name:draft.sacrifice,level:draft.levels[2]}:emptyDonor()),[state,setState]=useState<State>(draft?.state??defaultState),[xp,setXP]=useState<number|null>(draft?.xp??null)
  const [owned,setOwned]=useState<DonorValue[]>([]),[result,setResult]=useState<Obj>(),[maxSteps,setMaxSteps]=useState<number|null>(4)
  const [policy,setPolicy]=useState<'progression'|'classic'>('progression')
  const [saveError,setSaveError]=useState<MessageRef>(),[saving,setSaving]=useState(false),[title,setTitle]=useState(saved?.title??t('build.defaultName',{name:personaLabel(selected)}))
  const req=useRequest()
  const askOptions=async()=>{const r=await req.run<Obj>('/skill-options?target='+encodeURIComponent(selected.name));if(r)setOptions(r)}
  // Lookup once per target; stale responses never alter a new selection.
  useEffect(()=>{void askOptions();return req.cancel},[selected.name])
  const optionRows=[...array(options?.native),...array(options?.possible)].map(asObject)
  const allSkills=[...new Set([...catalog.skills.map(s=>s.name),...strings(options?.skill_names),...optionRows.map(o=>str(o.skill)).filter(Boolean),'Pierce'])].sort()
  const possible=[...new Set(optionRows.map(o=>str(o.skill)).filter(Boolean))].sort()
  const choices=possible.length?possible:allSkills
  const updateWanted=(skills:string[])=>{setWanted(skills);setResult(undefined)}
  const donorOK=(d:DonorValue)=>!!d.name&&(!d.variant||d.variant_available===true)
  const chosenNames=[...donors.map(d=>d.name),...(mode==='conditional'&&sacrifice.name?[sacrifice.name]:[])]
  const validDirect=donors.every(donorOK)&&new Set(chosenNames).size===chosenNames.length&&(!sacrifice.name||mode!=='conditional'||donorOK(sacrifice))
  const validPlan=!!wanted.length&&owned.every(donorOK)&&new Set(owned.map(d=>d.name)).size===owned.length
  async function analyze(){
    setResult(undefined)
    const r=await req.run<Obj>('/inheritance',{result:selected.name,donors,wanted,version,mode,
      sacrifice:mode==='conditional'&&sacrifice.name?sacrifice:null,state:mode==='conditional'?state:null,
      sacrifice_xp:mode==='conditional'&&sacrifice.name?xp:null})
    if(r)setResult(r)
  }
  async function prepareFinal(){
    setResult(undefined);const r=await req.run<Obj>('/plan-conditional-build',{result:selected.name,donors,wanted,version,mode:'conditional',sacrifice:sacrifice.name?sacrifice:null,state,sacrifice_xp:sacrifice.name?xp:null,max_steps:Math.min(6,maxSteps??4),policy});if(r)setResult(r)
  }
  async function plan(){
    setResult(undefined);const r=await req.run<Obj>('/plan-build',{result:selected.name,wanted,owned,version,max_steps:maxSteps??4,policy})
    if(r)setResult(r)
  }
  async function saveBuild(){setSaving(true);setSaveError(undefined);try{await save('build',{skills:wanted},title.trim()||t('build.defaultName',{name:personaLabel(selected)}))}catch(e){setSaveError(message(e))}finally{setSaving(false)}}
  return <section className="tool-page smt3-workbench-section">
    <div className="tool-head"><h1 className="display">{t('smt3.inheritance')}</h1><PersonaChoice label={t('smt3.targetDemon')} entities={entities} name={selected.name} onChange={n=>navigate('build',n)}/></div>
    <div className="smt3-tabs"><button type="button" className={'button '+(view==='plan'?'primary':'')} aria-pressed={view==='plan'} onClick={()=>{setView('plan');setResult(undefined)}}>{t('smt3.skillPlan')}</button>
      <button type="button" className={'button '+(view==='direct'?'primary':'')} aria-pressed={view==='direct'} onClick={()=>{setView('direct');setResult(undefined)}}>{t('smt3.directSkills')}</button></div>
    <Choice label={t('smt3.selection')} value={version} onChange={v=>{setVersion(v as typeof version);setResult(undefined)}}>
      <option value="hd">{t('smt3.versionHD')}</option><option value="hd_prepatch">{t('smt3.versionHDPrepatch')}</option><option value="ps2">{t('smt3.versionPS2')}</option>
    </Choice>
    <Choice label={t('smt3.routeMode')} value={policy} onChange={v=>{setPolicy(v as typeof policy);setResult(undefined)}}>
      <option value="progression">{t('smt3.stricter')}</option><option value="classic">{t('smt3.classic')}</option>
    </Choice>
    <div className="work-columns smt3-columns">
      <section>
        {!options&&<button type="button" className="button" disabled={req.busy} onClick={()=>void askOptions()}>{t('smt3.skillCandidates')}</button>}
        <SkillPicker names={choices} chosen={wanted} onChange={updateWanted} label={t('smt3.wanted')}/>
        {!!wanted.length&&<details className="smt3-details"><summary>{t('smt3.skillCandidates')}</summary>
          {optionRows.filter(v=>wanted.includes(str(v.skill))).map((v,i)=><article key={i}><strong>{str(v.skill)}</strong><p>{array(v.donors).slice(0,8).map(d=>{const x=asObject(d);return asText(x.name)+' '+t('common.level',{level:integer(x.level)??0})+(x.variant?' ('+asText(x.variant)+')':'')}).join(' · ')||t('catalog.innate')}</p></article>)}
        </details>}
        <div className="form"><label>{t('build.name')}<input value={title} onChange={e=>setTitle(e.target.value)} maxLength={100}/></label>
          <p className="muted">{t("smt3.saveSpec")}</p><RequestIssue error={saveError}/>
          <button type="button" className="button" disabled={saving||!wanted.length} onClick={()=>void saveBuild()}>{t('build.save')}</button>
          <button type="button" className="text-button" onClick={library}>{t('library.savedBuilds')}</button>
        </div>
      </section>
      <section>
        {view==='direct'?<>
          <Choice label={t('smt3.mode')} value={mode} onChange={v=>{setMode(v as typeof mode);setResult(undefined)}}>
            <option value="fusion">{t('smt3.basic')}</option><option value="conditional">{t('smt3.conditionalMode')}</option><option value="mitama">{t('smt3.mitamaMode')}</option>
          </Choice>
          {donors.map((d,i)=><DonorFields donor={d} label={t('fusion.ingredient',{number:i+1})} entities={entities} allSkills={allSkills} key={i}
            disabled={req.busy} onChange={next=>{setDonors(old=>old.map((v,j)=>j===i?next:v) as typeof donors);setResult(undefined)}}/>)}
          {mode==='conditional'&&<>
            <StateFields state={state} onChange={s=>{setState(s);setResult(undefined)}} entities={entities} disabled={req.busy}/>
            <DonorFields donor={sacrifice} label={t('smt3.sacrifice')} entities={entities} allSkills={allSkills} disabled={req.busy} onChange={d=>{setSacrifice(d);setResult(undefined)}}/>
            {sacrifice.name&&<NumberInput label={t('smt3.sacrificeXP')} value={xp} max={2147483647} onChange={n=>{setXP(n);setResult(undefined)}}/>}
          </>}
          <button type="button" className="button primary" disabled={!validDirect||req.busy} onClick={()=>void analyze()}>{t('smt3.analyzeSkills')} <ArrowRight size={17}/></button>
          {mode==='conditional'&&<><p className="muted">{t('smt3.conditionalPreparation')}</p><button type="button" className="button primary" disabled={!validDirect||!wanted.length||req.busy} onClick={()=>void prepareFinal()}>{t('smt3.prepareFinal')}</button></>}
        </>:<>
          <p className="muted">{t('smt3.ordinaryOnly')} {t('smt3.planHint')}</p>
          <NumberInput label={t('smt3.maxDepth')} value={maxSteps} min={0} max={8} onChange={n=>{setMaxSteps(n);setResult(undefined)}}/>
          <h2 className="subhead">{t('smt3.ownedDonors')}</h2>
          {owned.map((d,i)=><div key={i}><DonorFields donor={d} label={t('smt3.donor')+' '+(i+1)} entities={entities} allSkills={allSkills} disabled={req.busy}
            onChange={next=>{setOwned(old=>old.map((v,j)=>j===i?next:v));setResult(undefined)}}/>
            <button type="button" className="text-button" onClick={()=>{setOwned(old=>old.filter((_,j)=>i!==j));setResult(undefined)}}>{t('smt3.removeDonor')}</button></div>)}
          <button type="button" className="text-button" disabled={owned.length>=12||req.busy} onClick={()=>{setOwned(old=>[...old,emptyDonor()]);setResult(undefined)}}><Plus size={16}/> {t('smt3.addDonor')}</button>
          <button type="button" className="button primary" disabled={req.busy||!validPlan} onClick={()=>void plan()}>{t('smt3.findSkillRoute')} <ArrowRight size={17}/></button>
        </>}
        <RequestIssue error={req.error}/>
        {result&&<SkillResult value={result} entities={entities}/>}
      </section>
    </div>
  </section>
}


type Branch={id:string;name:string;recipe?:Obj;children:Branch[]}
function branch(id:string,name:string):Branch{return {id,name,children:[]}}
function branchAt(node:Branch,id:string):Branch|undefined{
  if(node.id===id)return node
  for(const c of node.children){const found=branchAt(c,id);if(found)return found}
}
function branchPath(node:Branch,id:string,path:string[]=[]):string[]|undefined{
  const next=[...path,node.name];if(node.id===id)return next
  for(const c of node.children){const found=branchPath(c,id,next);if(found)return found}
}
function replaceBranch(node:Branch,id:string,fn:(x:Branch)=>Branch):Branch{
  return node.id===id?fn(node):{...node,children:node.children.map(c=>replaceBranch(c,id,fn))}
}
function tally(node:Branch,exclude?:string):{used:number;unknown:number;steps:Branch[];leaves:Branch[]}{
  if(node.id===exclude)return {used:0,unknown:0,steps:[],leaves:[]}
  const children=node.children.map(c=>tally(c,exclude))
  const own=node.recipe?integer(node.recipe.deathstones_used)??0:0
  return {used:own+children.reduce((n,c)=>n+c.used,0),
    unknown:(node.recipe&&node.recipe.kind!=='evolution'&&integer(node.recipe.deathstones_used)===undefined?1:0)+children.reduce((n,c)=>n+c.unknown,0),
    steps:[...children.flatMap(c=>c.steps),...(node.recipe?[node]:[])],
    leaves:node.children.length?children.flatMap(c=>c.leaves):[node]}
}
function StateTreeNode({node,focus,owned,entities,onSelect,onClear}:{node:Branch;focus:string;owned:Set<string>;entities:Entity[];onSelect:(n:Branch)=>void;onClear:(id:string)=>void}){
  const {t,personaLabel}=useI18n(),entity=entities.find(e=>e.name===node.name)
  const state=asObject(node.recipe?.state),recipe=node.recipe
  return <li className="smt3-tree-node">
    <article className={'smt3-node-card '+(focus===node.id?'selected ':'')+(owned.has(node.name)&&!recipe?'owned':'')} data-advanced-node={node.id}>
      <button type="button" className="smt3-node-focus" aria-pressed={focus===node.id} onClick={()=>onSelect(node)}>
        {entity&&<Portrait entity={entity}/>}<span><strong>{entity?personaLabel(entity):node.name}</strong><small>{entity?t('common.level',{level:entity.level}):''} · {owned.has(node.name)&&!recipe?t('common.owned'):recipe?t('smt3.computed'):t('common.missing')}</small></span>
      </button>
      {recipe&&<div className="smt3-node-meta">
        <small>{recipe.kind==='evolution'?t('smt3.evolutionAction'):asText(recipe.kind).replaceAll('_',' ')}</small>
        {integer(state.phase)!==undefined&&<small>{t('smt3.phaseState',{phase:integer(state.phase)??0,curse:state.cursed?t('smt3.yes'):t('smt3.no')})}</small>}
        {integer(recipe.deathstones_used)!==undefined&&<small>{t('smt3.usedStones')}: {integer(recipe.deathstones_used)}</small>}
        {array(recipe.assumptions).length>0||recipe.status==='conditional'?<small className="muted">{t('smt3.conditionalNotice')}</small>:null}
        <button type="button" className="text-button" onClick={()=>onClear(node.id)}>{t('smt3.clearBranch')}</button>
      </div>}
    </article>
    {!!node.children.length&&<ul className="smt3-node-children">{node.children.map(c=><StateTreeNode node={c} focus={focus} owned={owned} entities={entities} key={c.id} onSelect={onSelect} onClear={onClear}/>)}</ul>}
  </li>
}
function AdvancedCascade({catalog,selected,owned:ownedList}:PageData & {owned:string[]}){
  const {t,personaLabel}=useI18n(),entities=catalog.entities,byName=new Map(entities.map(e=>[e.name,e]))
  const owned=new Set(ownedList), req=useRequest()
  const [root,setRoot]=useState<Branch>(()=>branch('root',selected.name))
  const [focus,setFocus]=useState('root'),[state,setState]=useState<State>(defaultState)
  const [budget,setBudget]=useState<number|null>(0),[mode,setMode]=useState<'progression'|'classic'>('progression')
  const [includeSacrifice,setIncludeSacrifice]=useState(true),[page,setPage]=useState<Reverse>()
  const [evolutions,setEvolutions]=useState<Obj[]>(),[notice,setNotice]=useState<string>()
  const current=branchAt(root,focus)??root,path=branchPath(root,current.id)??[root.name]
  const totals=tally(root),outside=tally(root,current.id)
  const remaining=Math.max(0,(budget??0)-outside.used)
  const stateForStep={...state,deathstones:remaining}
  const clear=()=>{req.invalidate();setPage(undefined);setEvolutions(undefined);setNotice(undefined)}
  function select(node:Branch){setFocus(node.id);clear()}
  function reset(id:string){setRoot(v=>replaceBranch(v,id,x=>branch(x.id,x.name)));setFocus(id);clear()}
  function validMaterials(names:string[]){
    if(!names.length||names.some(n=>!byName.has(n)))return false
    return names.every(n=>owned.has(n)||(!path.includes(n)&&(mode==='classic'||byName.get(n)!.level<byName.get(current.name)!.level)))
  }
  function choose(recipe:Obj){
    const materials=[...strings(recipe.ingredients),...(str(recipe.sacrifice)?[str(recipe.sacrifice)]:[])]
    const cost=integer(recipe.deathstones_used)
    if(str(recipe.result)!==current.name||recipe.status!=='found'||!validMaterials(materials)||cost===undefined||cost>remaining){
      setNotice(t('smt3.branchNotUsable'));return
    }
    const held={...recipe,state:recipe.state??stateForStep}
    setRoot(v=>replaceBranch(v,current.id,x=>({...x,recipe:held,children:materials.map((n,i)=>branch(x.id+'.'+i,n))})))
    clear()
  }
  async function recipes(offset=0,suggest=false){
    setPage(undefined);setNotice(undefined)
    const p=await req.run<Reverse>('/recipes',{...stateForStep,target:current.name,include_sacrifice:includeSacrifice,
      mode,owned:ownedList,lineage:path,offset,limit:suggest?1:40,preferred:suggest})
    if(p){if(suggest&&p.recipes.length)choose(p.recipes[0]);else setPage(p)}
  }
  async function findEvolution(){
    setEvolutions(undefined)
    const value=await req.run<Obj[]>('/evolution-requirements?target='+encodeURIComponent(current.name))
    if(value)setEvolutions(value)
  }
  async function chooseEvolution(row:Obj){
    const origin=str(row.origin),level=integer(row.origin_min_level)
    if(level===undefined||!validMaterials([origin])){setNotice(t('smt3.stricter'));return}
    const result=await req.run<Obj>('/evolve',{origin,current_level:level,protagonist_level:state.protagonist_level,
       unlocked:state.unlocked,level_up_confirmed:null,already_owned:null})
    if(!result)return
    if(!['eligible','conditional'].includes(str(result.status))||str(result.result)!==current.name){setNotice(t('smt3.blocked')+' · '+array(result.conditions).map(v=>formatDetail(v,t)).join(' · '));return}
    setRoot(v=>replaceBranch(v,current.id,x=>({...x,recipe:{...result,kind:'evolution',deathstones_used:0,state:stateForStep},children:[branch(x.id+'.0',origin)]})))
    clear()
  }
  function restore(){
    const saved=asObject(current.recipe?.state)
    if(typeof saved.cursed==='boolean'&&integer(saved.phase)!==undefined){
      setState({...defaultState,cursed:saved.cursed,phase:integer(saved.phase)!,defeated:saved.defeated===null?null:strings(saved.defeated),unlocked:saved.unlocked===null?null:strings(saved.unlocked),
        protagonist_level:integer(saved.protagonist_level)??null,sacrifice_unlocked:typeof saved.sacrifice_unlocked==='boolean'?saved.sacrifice_unlocked:null,new_game_plus:saved.new_game_plus===true})
      clear()
    }
  }
  return <section className="smt3-workbench-section">
    <h2 className="subhead">{t('smt3.advancedTree')}</h2>
    <p className="muted">{t('smt3.branchHint')} {t('smt3.ownedHint')} {t('smt3.sequentialSummons')}</p>
    <div className="smt3-fields">
      <NumberInput label={t('smt3.stones')} value={budget} max={999} required onChange={n=>{setBudget(n);clear()}}/>
      <Choice label={t('smt3.routeMode')} value={mode} onChange={v=>{setMode(v as typeof mode);setRoot(branch('root',selected.name));setFocus('root');clear()}}>
        <option value="progression">{t('smt3.stricter')}</option><option value="classic">{t('smt3.classic')}</option>
      </Choice>
      <span className="smt3-budget" data-smt3-used-stones={totals.used}>{t('smt3.budget',{used:totals.used,total:budget??0})}</span>
    </div>
    {totals.used>(budget??0)&&<Issue>{t('smt3.budgetExceeded')}</Issue>}
    {!!totals.unknown&&<Issue>{t('smt3.resourceUnknown')}</Issue>}
    <div className="smt3-tree-scroll"><ul className="smt3-tree-root"><StateTreeNode node={root} focus={current.id} owned={owned} entities={entities} onSelect={select} onClear={reset}/></ul></div>
    <div className="work-columns smt3-columns">
      <section>
        <h3>{personaLabel(byName.get(current.name)??{name:current.name})}</h3>
        <StateFields state={stateForStep} onChange={s=>{setState(s);clear()}} entities={entities} disabled={req.busy} hideStones/>
        {current.recipe&&<button type="button" className="text-button" onClick={restore}>{t('smt3.restoreState')}</button>}
        <label className="smt3-check"><input type="checkbox" checked={includeSacrifice} onChange={e=>{setIncludeSacrifice(e.target.checked);clear()}}/>{t('smt3.includeSacrifices')}</label>
        <div className="smt3-row"><button type="button" className="button primary" disabled={req.busy} onClick={()=>void recipes()}>{t('smt3.findRecipes')}</button>
          <button type="button" className="button" disabled={req.busy} onClick={()=>void recipes(0,true)}>{t('smt3.optimizeState')}</button>
          <button type="button" className="button" disabled={req.busy} onClick={()=>void findEvolution()}>{t('smt3.evolutionReverse')}</button></div>
        <p className="muted">{t('smt3.optimizeHint')}</p>
        <RequestIssue error={req.error}/>{notice&&<Issue>{notice}</Issue>}
      </section>
      <section>
        {page&&<RecipeList page={page} entities={entities} choose={choose} onPage={n=>void recipes(n)} busy={req.busy}/>}
        {evolutions?.length===0&&<p>{t('smt3.noStateRecipes')}</p>}
        {evolutions?.map((row,i)=><div className="smt3-donor-box" key={i}>
          <strong>{personaLabel(byName.get(str(row.origin))??{name:str(row.origin)})} → {personaLabel(byName.get(current.name)??{name:current.name})}</strong>
          <p>{t('smt3.currentLevel')}: {asText(row.origin_min_level)} · {t('smt3.protagonist')}: {asText(row.protagonist_min_level)}</p>
          <button type="button" className="button" disabled={req.busy} onClick={()=>void chooseEvolution(row)}>{t('smt3.chooseRecipe')}</button>
        </div>)}
        {current.recipe&&<ResultCard value={current.recipe} entities={entities}/>}
      </section>
    </div>
    {!!totals.steps.length&&<section className="smt3-route-order"><h3>{t('smt3.planSteps')}</h3>
      <ol>{totals.steps.map(node=><li key={node.id}>{node.children.map(c=>personaLabel(byName.get(c.name)??{name:c.name})).join(' + ')} → {personaLabel(byName.get(node.name)??{name:node.name})}
        <small>{node.recipe?.kind==='evolution'?t('smt3.evolutionAction'):t('smt3.phaseState',{phase:integer(asObject(node.recipe?.state).phase)??0,curse:asObject(node.recipe?.state).cursed?t('smt3.yes'):t('smt3.no')})}</small></li>)}</ol>
    </section>}
  </section>
}

export function Smt3Fusion({children,...props}:PageData & {children:ReactNode;owned:string[]}){
  const {t}=useI18n()
  const [view,setView]=useState<'base'|'state'|'evolution'|'mitama'|'tree'>('base')
  const views:Record<typeof view,MessageKey>={base:'smt3.basic',state:'smt3.advanced',evolution:'smt3.evolution',mitama:'smt3.enhancement',tree:'smt3.advancedTree'}
  if(props.metadata.smt3_advanced!=='stateful_v1')return <>{children}</>
  return <section>
    <div className="smt3-tabs" aria-label={t('smt3.scopeAdvanced')}>{(Object.keys(views) as (typeof view)[]).map(v=><button type="button" key={v} className={'button '+(view===v?'primary':'')} aria-pressed={view===v} onClick={()=>setView(v)}>{t(views[v])}</button>)}
      <button className="button" type="button" onClick={()=>navigate('build',props.selected.name)}>{t('smt3.inheritance')}</button>
    </div>
    {view==='base'?children:view==='state'?<ConditionalCalculator {...props}/>:view==='evolution'?<EvolutionPanel {...props}/>:view==='mitama'?<MitamaPanel {...props}/>:<AdvancedCascade key={props.selected.name} {...props}/>}
  </section>
}
export function Smt3TreeSwitch({children,...props}:PageData & {children:ReactNode;owned:string[]}){
  const {t}=useI18n()
  const [advanced,setAdvanced]=useState(false)
  if(props.game.id!=='smt3'||props.metadata.smt3_advanced!=='stateful_v1')return <>{children}</>
  return <section>
    <div className="smt3-tabs"><button type="button" className={'button '+(!advanced?'primary':'')} onClick={()=>setAdvanced(false)} aria-pressed={!advanced}>{t('catalog.fusionTree')}</button>
      <button type="button" className={'button '+(advanced?'primary':'')} onClick={()=>setAdvanced(true)} aria-pressed={advanced}>{t('smt3.advancedTree')}</button></div>
    {advanced?<><div className="tool-head"><PersonaChoice label={t('smt3.targetDemon')} entities={props.catalog.entities} name={props.selected.name} onChange={n=>navigate('tree',n)}/></div><AdvancedCascade key={props.selected.name} {...props}/></>:children}
  </section>
}
