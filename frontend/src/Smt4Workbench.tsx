import {useEffect,useRef,useState,type ComponentType} from 'react'
import {ArrowRight, Plus, Search, X, GitFork} from 'lucide-react'
import {api,message,type Entity,type Entry,type Save} from './api'
import {type PageData} from './Compendium'
import {Choice,Issue,PersonaChoice,Portrait} from './ui'
import {useI18n,type MessageKey,type MessageRef} from './i18n'
import {navigate} from './navigation'
import {Smt3UnlockPicker} from './Smt3Select'

export type Obj=Record<string,unknown>
type State={protagonist_level:number|null;new_game_plus:boolean;unlocked:string[]|null;fusion_booster:number|null;unlimited_fusion:boolean;dlc_enabled:string[]|null;skill_slots:number|null}
export type Mode='ordinary'|'special'
const startingState:State={protagonist_level:null,new_game_plus:false,unlocked:null,fusion_booster:null,unlimited_fusion:false,dlc_enabled:null,skill_slots:null}
export const obj=(x:unknown):Obj=>x!==null&&typeof x==='object'&&!Array.isArray(x)?x as Obj:{}
export const list=(x:unknown):unknown[]=>Array.isArray(x)?x:[]
export const names=(x:unknown):string[]=>list(x).filter((v):v is string=>typeof v==='string')
export const str=(x:unknown)=>typeof x==='string'?x:''
export const fmt=(x:unknown):string=>x===null||x===undefined?'':Array.isArray(x)?x.map(fmt).filter(Boolean).join(' · '):typeof x==='object'?Object.entries(obj(x)).filter(([,v])=>v!==null&&v!==undefined).map(([k,v])=>k.replaceAll('_',' ')+': '+fmt(v)).join(' · '):String(x)
const statusLabels:Record<string,MessageKey>={found:'smt3.found',eligible:'smt3.eligible',conditional:'smt3.conditional',blocked:'smt3.blocked',unverified:'smt3.unverified',unsupported:'smt3.unsupported',no_recipe:'smt3.noRecipe',not_found:'smt3.noRecipe',incomplete:'smt3.incomplete',no_verified_route:'smt3.noPlan',possible:'smt3.eligible',verified:'smt3.computed',ready:'smt3.eligible',success:'smt3.found',ok:'smt3.found',available:'smt3.eligible'}
const statePayload=(game:string,s:State)=>game==='smt4a'?s:{...s,skill_slots:s.skill_slots??4}
export type Page={recipes:Obj[];total:number;offset:number;limit:number;truncated?:boolean;next_offset?:number|null}
export function useRequest(game:string){
  const [busy,setBusy]=useState(false),[error,setError]=useState<MessageRef>()
  const seq=useRef(0), controller=useRef<AbortController|null>(null)
  function clear(){++seq.current;controller.current?.abort();setBusy(false);setError(undefined)}
  useEffect(()=>()=>{++seq.current;controller.current?.abort()},[])
  async function run<T>(path:string,body?:unknown):Promise<T|undefined>{
    controller.current?.abort();const abort=new AbortController();controller.current=abort
    const id=++seq.current;setBusy(true);setError(undefined)
    try {const value=await api<T>('/games/'+game+'/advanced/'+path,body===undefined?'GET':'POST',body,undefined,abort.signal)
      return seq.current===id?value:undefined
    }catch(e){if(id===seq.current)setError(message(e))}
    finally{if(id===seq.current)setBusy(false)}
  }
  return {run,busy,error,clear}
}
export function RequestError({error}:{error?:MessageRef}){const {t}=useI18n();return <Issue>{error&&t(error)}</Issue>}
export function NumberField({label,value,onChange,min=0,max=99}:{label:string;value:number|null;onChange:(v:number|null)=>void;min?:number;max?:number}){
  return <label className="smt3-field">{label}<input type="number" step={1} min={min} max={max} value={value??''} onChange={e=>onChange(e.target.value===''?null:Number(e.target.value))}/></label>
}
function StateFields({state,onChange,entities,game}:{state:State;onChange:(s:State)=>void;entities:Entity[];game:string}){
 const {t}=useI18n(),patch=(v:Partial<State>)=>onChange({...state,...v})
 const unlockCandidates=game==='smt4'?entities.filter(e=>e.smt4?.unlock_category!=null&&(state.new_game_plus||e.smt4.unlock_category!=='New Game+')):entities
 return <fieldset className="smt3-state smt4-state"><legend>{t('smt3.state')}</legend>
   <div className="smt3-fields">
     <NumberField label={t('smt3.protagonist')} value={state.protagonist_level} min={1} max={game==='smt4a'?999:99} onChange={v=>patch({protagonist_level:v})}/>
     <Choice label={t('smt4.booster')} value={state.fusion_booster===null?'?':String(state.fusion_booster)} onChange={v=>patch({fusion_booster:v==='?'?null:Number(v)})}><option value="?">{t('smt4.booster')} · {t('smt3.unknown')}</option>{[0,1,2,4,6,9,12,15].map(n=><option key={n} value={String(n)}>{t('smt4.booster')} +{n}</option>)}</Choice>
   </div>
   <p className="muted">{t('smt4.stateHint')}</p>
   <label className="smt3-check"><input type="checkbox" checked={state.unlimited_fusion} disabled={game==='smt4'&&!state.new_game_plus} onChange={e=>patch({unlimited_fusion:e.target.checked})}/>{t('smt4.unlimited')}</label>
   <NumberField label={t('smt4.skillSlots')} value={state.skill_slots??(game==='smt4'?4:null)} min={4} max={8} onChange={v=>patch({skill_slots:v})}/>
   <details className="smt3-details"><summary>{t('smt4.dlc')}</summary><label className="smt3-check"><input type="checkbox" checked={state.dlc_enabled!==null} onChange={e=>patch({dlc_enabled:e.target.checked?[]:null})}/>{t('smt4.confirmDlc')}</label>{state.dlc_enabled!==null&&<Smt3UnlockPicker entities={entities.filter(e=>e.dlc)} value={state.dlc_enabled} onChange={v=>patch({dlc_enabled:v})}/>}</details>
   <label className="smt3-check"><input type="checkbox" checked={state.new_game_plus} onChange={e=>patch({new_game_plus:e.target.checked,...(game==='smt4'&&!e.target.checked?{unlimited_fusion:false,unlocked:state.unlocked?.filter(n=>entities.find(d=>d.name===n)?.smt4?.unlock_category!=='New Game+')??null}:{})})}/>{t('smt3.newGamePlus')}</label>
   <details className="smt3-details"><summary>{t('smt3.unlockNames')} {state.unlocked!==null?'('+state.unlocked.length+')':''}</summary>
    <p className="muted">{t('smt4.unlockHint')}</p>
    <label className="smt3-check"><input type="checkbox" checked={state.unlocked!==null} onChange={e=>patch({unlocked:e.target.checked?[]:null})}/>{t('smt3.unlockCheck')}</label>
    {state.unlocked!==null&&<><div className="smt3-row"><button type="button" className="text-button" onClick={()=>patch({unlocked:[]})}>{t('smt3.clearUnlocks')}</button><button type="button" className="text-button" onClick={()=>patch({unlocked:unlockCandidates.map(e=>e.name)})}>{t('smt3.unlockAll')}</button></div><Smt3UnlockPicker entities={unlockCandidates} value={state.unlocked} onChange={v=>patch({unlocked:v})}/></>}
   </details>
 </fieldset>
}
export function Result({value,entities}:{value:Obj;entities:Entity[]}){
 const {t,personaLabel}=useI18n()
 const result=str(value.result)||str(value.target),entity=entities.find(e=>e.name===result)
 const status=str(value.status),label=statusLabels[status]?t(statusLabels[status]):status.replaceAll('_',' ')
 const material=names(value.ingredients)
 return <section className="smt3-result" data-smt4-status={status} aria-live="polite">
  <header className="smt3-result-header">{entity&&<Portrait entity={entity}/>}<div><h3>{entity?personaLabel(entity):result||t('smt3.status')}</h3>{status&&<span className={'smt3-status smt3-'+status}>{label}</span>}</div></header>
  {material.length>0&&<p>{material.join(' + ')} {result&&(' → '+result)}</p>}
  {typeof value.result==='number'&&<div className="smt3-metrics"><span>{t('smt3.after')}: {value.result>0?'+'+value.result:value.result}</span></div>}
  {value.kind!=null&&<p className="muted">{fmt(value.kind).replaceAll('_',' ')}</p>}
  {(['conditions','missing','missing_conditions','assumptions','limits','reason','warnings','applied','excluded','required_unlocks','alternatives','capacity','eligible','available','native','blocked','retained','training','skills','selected','whisper','potential','boostable','next_level','minimum_level','skill_slots','native_skills','unavailable','reason_codes','retained_skills','consumed','essence','essence_remaining','affinities','innate_skill','magatsuhi','stat_bonus','potential_bonus','current_stats','result_stats','current_potentials','result_potentials','base','current','cap','requested','remaining'] as const).map(key=>value[key]!=null&&fmt(value[key])&&<div className="smt3-condition-list" key={key}><h4>{key==='conditions'?t('smt3.conditions'):key==='missing'||key==='missing_conditions'?t('smt3.missing'):key==='assumptions'?t('smt3.assumptions'):key==='capacity'?t('smt3.capacity'):key==='eligible'||key==='available'?t('smt3.eligible'):key==='blocked'?t('smt3.blocked'):key==='training'?t('smt3.training'):key==='selected'?t('smt3.selectedSkills'):key==='whisper'?t('smt4.whisper'):key.replaceAll('_',' ')}</h4><p>{fmt(value[key])}</p></div>)}
  {names(value.source_ids).length>0&&<p className="muted">{t('smt3.sources')}: {names(value.source_ids).join(', ')}</p>}
  {list(value.steps).length>0&&<section className="smt3-route-order"><h3>{t('smt3.planSteps')}</h3><ol>{list(value.steps).map((s,i)=>{const x=obj(s),m=names(x.ingredients),r=str(x.result)||str(x.name)||str(x.target);return <li key={i}><strong>{m.length?m.join(' + ')+' → ':''}{r||fmt(x)}</strong>{(x.inherited!=null||x.selected_skills!=null||x.selected!=null)&&<small>{t('smt3.inheritance')}: {fmt(x.inherited??x.selected_skills??x.selected)}</small>}{x.training!=null&&<small>{t('smt3.training')}: {fmt(x.training)}</small>}{(x.skills!=null||x.retained_skills!=null)&&<small>{t('smt3.selectedSkills')}: {fmt(x.skills??x.retained_skills)}</small>}{x.inputs!=null&&<small>{t('fusion.ingredients')}: {fmt(x.inputs)}</small>}{x.level!=null&&<small>{t('common.level',{level:Number(x.level)})}</small>}{x.kind!=null&&<small>{fmt(x.kind)}</small>}</li>})}</ol></section>}
 </section>
}
export function Recipes({page,choose,paginate,busy}:{page:Page;choose:(r:Obj)=>void;paginate:(n:number)=>void;busy:boolean}){
 const {t}=useI18n()
 return <div className="smt4-recipes">
  {!page.total?<p className="muted">{t('smt3.noStateRecipes')}</p>:<><div className="smt3-row"><span>{page.offset+1}–{Math.min(page.offset+page.recipes.length,page.total)} / {page.total}</span>
    <button className="button" disabled={busy||page.offset===0} onClick={()=>paginate(Math.max(0,page.offset-page.limit))}>{t('smt3.previousPage')}</button>
    <button className="button" disabled={busy||page.offset+page.recipes.length>=page.total} onClick={()=>paginate(page.offset+page.limit)}>{t('smt3.nextPage')}</button></div>
    {page.recipes.map((r,i)=><button type="button" className="smt4-recipe" key={i} onClick={()=>choose(r)} disabled={busy}><span><strong>{names(r.ingredients).join(' + ')}</strong><small>{fmt(r.kind)} · {statusLabels[str(r.status)]?t(statusLabels[str(r.status)]):fmt(r.status)} · {fmt(r.conditions)} {fmt(r.missing)}</small></span><ArrowRight size={17}/></button>)}</>}
 </div>
}
export function Materials({ingredients,setIngredients,entities,mode,setMode,max}:{ingredients:string[];setIngredients:(v:string[])=>void;entities:Entity[];mode:Mode;setMode:(v:Mode)=>void;max:number}){
 const {t}=useI18n()
 return <><Choice label={t('smt3.mode')} value={mode} onChange={v=>setMode(v as Mode)}><option value="ordinary">{t('smt4.ordinary')}</option><option value="special">{t('smt4.special')}</option></Choice>
 {ingredients.map((name,i)=><div className="smt4-material" key={i}><PersonaChoice label={t('fusion.ingredient',{number:i+1})} entities={entities.filter(e=>e.name===name||!ingredients.includes(e.name))} name={name} onChange={v=>setIngredients(ingredients.map((x,j)=>j===i?v:x))} empty/>{i>=2&&<button className="square" type="button" aria-label={t('smt3.removeDonor')} onClick={()=>setIngredients(ingredients.filter((_,j)=>i!==j))}><X size={15}/></button>}</div>)}
 {mode==='special'&&ingredients.length<max&&<button type="button" className="text-button" onClick={()=>setIngredients([...ingredients,''])}><Plus size={16}/> {t('smt3.addDonor')}</button>}</>
}
export function validIngredients(v:string[]){return v.length>=2&&v.every(Boolean)&&new Set(v).size===v.length}
export type DemonStateConfig<S>={initial:S;payload:(game:string,s:S)=>unknown;Fields:ComponentType<{game:string;state:S;onChange:(s:S)=>void;entities:Entity[]}>;scope:MessageKey}
const ivConfig:DemonStateConfig<State>={initial:startingState,payload:statePayload,Fields:StateFields,scope:'smt4.scope'}
export function Smt4FusionView(props:PageData){return <DemonFusionView {...props} config={ivConfig}/>}
export function DemonFusionView<S>({game,catalog,selected,metadata,config}:PageData&{config:DemonStateConfig<S>}){
 const {t}=useI18n(),entities=catalog.entities,req=useRequest(game.id)
 const [state,setState]=useState(config.initial),[mode,setMode]=useState<Mode>('ordinary'),[ingredients,setIngredients]=useState<string[]>(['','']),[target,setTarget]=useState(selected.name)
 const [result,setResult]=useState<Obj>(),[page,setPage]=useState<Page>(),[requirements,setRequirements]=useState<Obj>(),[includeBlocked,setIncludeBlocked]=useState(false)
 const clear=()=>{req.clear();setResult(undefined);setPage(undefined);setRequirements(undefined)}
 const update=(s:S)=>{clear();setState(s)}
 async function compute(ings=ingredients,m=mode){setResult(undefined);const r=await req.run<Obj>('fuse',{ingredients:ings,state:config.payload(game.id,state),mode:m});if(r)setResult(r)}
 async function recipes(offset=0){setPage(undefined);const v=await req.run<Page>('recipes',{target,state:config.payload(game.id,state),offset,limit:30,include_blocked:includeBlocked});if(v)setPage(v)}
 function choose(r:Obj){const ings=names(r.ingredients),m=str(r.kind).includes('special')?'special':'ordinary';setIngredients(ings);setMode(m);void compute(ings,m)}
 return <section className="tool-page smt3-workbench-section smt4-workbench"><h1 className="display">{t('nav.fusion')}</h1><p className="muted">{t(config.scope)}</p>
 <config.Fields game={game.id} state={state} onChange={update} entities={entities}/>
 <div className="work-columns smt3-columns">
 <section><h2 className="subhead">{t('fusion.ingredients')}</h2><form onSubmit={e=>{e.preventDefault();void compute()}} className="smt3-donor-box">
 <Materials ingredients={ingredients} entities={entities} mode={mode} max={metadata.max_ingredients??4} setIngredients={v=>{req.clear();setResult(undefined);setIngredients(v)}} setMode={m=>{req.clear();setResult(undefined);setMode(m);if(m==='ordinary')setIngredients(ingredients.slice(0,2))}}/>
 <button className="button primary" disabled={!validIngredients(ingredients)||req.busy} type="submit">{t('fusion.calculate')} <ArrowRight size={16}/></button></form>
 {result&&<Result value={result} entities={entities}/>}</section>
 <section><h2 className="subhead">{t('smt3.recipesState')}</h2><PersonaChoice entities={entities} name={target} label={t('smt3.targetDemon')} onChange={v=>{req.clear();setPage(undefined);setRequirements(undefined);setTarget(v)}}/>
 <label className="smt3-check"><input type="checkbox" checked={includeBlocked} onChange={e=>{req.clear();setPage(undefined);setIncludeBlocked(e.target.checked)}}/>{t('smt4.showBlocked')}</label><div className="smt3-row"><button type="button" className="button primary" disabled={req.busy} onClick={()=>void recipes()}><Search size={16}/>{t('smt3.findRecipes')}</button><button type="button" className="button" disabled={req.busy} onClick={()=>void req.run<Obj>('requirements?target='+encodeURIComponent(target)).then(v=>{if(v)setRequirements(v)})}>{t('smt4.requirements')}</button></div>
 {requirements&&<section className="smt3-result"><h3>{t('smt4.requirements')} · {target}</h3>{(['acquisition','condition','conditions','unlock','unlock_category','fixed_recipe','special','evolution','evolution_origins','evolutions','accident','assumptions'] as const).map(k=>fmt(requirements[k])&&<p key={k}>{fmt(requirements[k])}</p>)}{requirements.dlc===true&&<p>{t('catalog.dlc')}</p>}{requirements.new_game_plus===true&&<p>{t('smt3.newGamePlus')}</p>}<p className="muted">{t('smt3.sources')}: {fmt(requirements.source_ids)}</p></section>}
 {page&&<Recipes page={page} busy={req.busy} choose={choose} paginate={n=>void recipes(n)}/>}</section>
 </div><RequestError error={req.error}/>{req.busy&&<p role="status">{t('tree.loading')}</p>}</section>
}
type Node={id:string;name:string;children:Node[];recipe?:Obj}
const node=(name:string,id='root'):Node=>({name,id,children:[]})
function find(root:Node,id:string):Node|undefined{return root.id===id?root:root.children.map(n=>find(n,id)).find(Boolean)}
function replace(root:Node,id:string,newNode:Node):Node{return root.id===id?newNode:{...root,children:root.children.map(n=>replace(n,id,newNode))}}
function lineage(root:Node,id:string):string[]{if(root.id===id)return [root.name];for(const c of root.children){const p=lineage(c,id);if(p.length)return [root.name,...p]}return []}

function replayTree(value:Obj,target:string,owned:Set<string>,levels:Map<string,Entity>,policy:'progression'|'classic'):Node|undefined{
 const steps=list(value.steps).map(obj),missing=names(value.missing),leaves:string[]=[]
 let pos=steps.length-1,count=0,invalid=false
 const expand=(name:string,id:string,ancestors:Set<string>):Node=>{
   const terminal=node(name,id)
   if(++count>1000||ancestors.has(name)&&!owned.has(name)){invalid=true;return terminal}
   const recipe=steps[pos],ingredients=recipe?names(recipe.ingredients):[]
   if(owned.has(name)){return terminal}
   if(!recipe||str(recipe.result)!==name){leaves.push(name);return terminal}
   if(!validIngredients(ingredients)||ingredients.some(n=>!levels.has(n)||(!owned.has(n)&&policy==='progression'&&(levels.get(n)?.level??Infinity)>=(levels.get(name)?.level??0)))){invalid=true;return terminal}
   pos--
   const next=new Set([...ancestors,name])
   const children:Node[]=Array(ingredients.length)
   // Consume exactly the reverse of the server's postorder, not a species-wide map.
   for(let i=ingredients.length-1;i>=0;i--)children[i]=expand(ingredients[i],id+'.'+i,next)
   return {...terminal,recipe,children}
 }
 const root=expand(target,'root',new Set())
 return !invalid&&pos===-1&&JSON.stringify(leaves.sort())===JSON.stringify(missing.sort())?root:undefined
}
function TreeNodes({row,focus,onSelect,entities,owned}:{row:Node;focus:string;onSelect:(n:Node)=>void;entities:Entity[];owned:Set<string>}){
 const {t,personaLabel}=useI18n(),e=entities.find(x=>x.name===row.name)
 return <li className="smt3-tree-node"><article className={'smt3-node-card '+(focus===row.id?'selected ':'')+(owned.has(row.name)&&!row.recipe?'owned':'')}><button type="button" className="smt3-node-focus" aria-pressed={focus===row.id} onClick={()=>onSelect(row)}>{e&&<Portrait entity={e}/>}<span><strong>{e?personaLabel(e):row.name}</strong><small>{e&&t('common.level',{level:e.level})} · {row.recipe?t('smt3.computed'):owned.has(row.name)?t('common.owned'):t('common.missing')}</small></span></button>{row.recipe&&<div className="smt3-node-meta">{fmt(row.recipe.kind)} · {statusLabels[str(row.recipe.status)]?t(statusLabels[str(row.recipe.status)]):fmt(row.recipe.status)}{str(row.recipe.status)==='conditional'&&<small>{t('smt3.conditionalNotice')}</small>}</div>}</article>{row.children.length>0&&<ul className="smt3-node-children">{row.children.map(c=><TreeNodes key={c.id} row={c} focus={focus} onSelect={onSelect} entities={entities} owned={owned}/>)}</ul>}</li>
}
type StatefulTreeProps=PageData&{owned:string[];saved?:Entry;save:Save;library:()=>void}
export function Smt4TreeView(props:StatefulTreeProps){return <DemonTreeView {...props} config={ivConfig}/>}
export function DemonTreeView<S>({game,catalog,selected,owned:initial,saved,save,library,config}:StatefulTreeProps&{config:DemonStateConfig<S>}){
 const {t}=useI18n(),entities=catalog.entities,req=useRequest(game.id)
 const [state,setState]=useState(config.initial),[policy,setPolicy]=useState<'progression'|'classic'>(saved?.payload.mode??'progression')
 const [root,setRoot]=useState(()=>node(selected.name)),[focus,setFocus]=useState('root'),[ownedNames,setOwnedNames]=useState(saved?.payload.owned??initial)
 const [title,setTitle]=useState(saved?.title??selected.name),[saveError,setSaveError]=useState<MessageRef>()
 const [page,setPage]=useState<Page>(),[plan,setPlan]=useState<Obj>(),[notice,setNotice]=useState(false)
 const owned=new Set(ownedNames),current=find(root,focus)??root
 const byName=new Map(entities.map(e=>[e.name,e]))
 const clear=()=>{req.clear();setPage(undefined);setPlan(undefined);setNotice(false)}
 const reset=()=>{clear();setFocus('root');setRoot(node(selected.name))}
 async function recipes(offset=0){setPage(undefined);const v=await req.run<Page>('recipes',{target:current.name,state:config.payload(game.id,state),offset,limit:50,lineage:lineage(root,current.id),owned:ownedNames,mode:policy});if(v)setPage(v)}
 function useRecipe(r:Obj){
  const mat=names(r.ingredients),ancestors=lineage(root,current.id),level=byName.get(current.name)?.level??0
  if(!validIngredients(mat)||mat.some(n=>!owned.has(n)&&(ancestors.includes(n)||policy==='progression'&&(byName.get(n)?.level??Infinity)>=level))||!['found','eligible','verified','success','ok','available','conditional'].includes(str(r.status))){setNotice(true);return}
  setRoot(old=>replace(old,current.id,{...current,recipe:r,children:mat.map((n,i)=>node(n,current.id+'.'+i))}));clear()
 }
 async function optimize(){setPlan(undefined);const v=await req.run<Obj>('plan',{target:selected.name,state:config.payload(game.id,state),owned:ownedNames,mode:policy});if(v){setPlan(v);if(str(v.status)==='found'){const witness=replayTree(v,selected.name,owned,byName,policy);if(witness){setRoot(witness);setFocus('root');setPage(undefined)}}}}
 return <section className="tool-page smt3-workbench-section smt4-workbench"><div className="tool-head"><h1 className="display">{t('catalog.fusionTree')}</h1><PersonaChoice entities={entities} name={selected.name} onChange={n=>navigate('tree',n)} label={t('smt3.targetDemon')}/></div>
 <config.Fields game={game.id} state={state} entities={entities} onChange={v=>{reset();setState(v)}}/>
 <Choice label={t('smt3.routeMode')} value={policy} onChange={v=>{reset();setPolicy(v as typeof policy)}}><option value="progression">{t('smt3.stricter')}</option><option value="classic">{t('smt3.classic')}</option></Choice>
 <details className="smt3-details"><summary>{t('smt3.ownedDonors')} ({ownedNames.length})</summary><Smt3UnlockPicker entities={entities} value={ownedNames} onChange={v=>{reset();setOwnedNames(v)}}/></details>
 <p className="muted">{t('smt4.treeHint')}</p><div className="smt3-row"><label className="smt3-field">{t('smt4.specName')}<input maxLength={100} value={title} onChange={e=>setTitle(e.target.value)}/></label><button className="button" onClick={()=>void save('plan',{owned:ownedNames,mode:policy},title).catch(e=>setSaveError(message(e)))}>{t('library.savePlan')}</button><button className="button" onClick={library}>{t('library.savedPlans')}</button></div><p className="muted">{t('smt4.saveSpec')}</p><RequestError error={saveError}/>
 <div className="smt3-tree-scroll"><ul className="smt3-tree-root"><TreeNodes row={root} focus={current.id} entities={entities} owned={owned} onSelect={r=>{clear();setFocus(r.id)}}/></ul></div>
 <div className="smt3-row"><button className="button primary" disabled={req.busy||owned.has(current.name)} onClick={()=>void recipes()}>{t('smt3.findRecipes')} · {current.name}</button><button className="button" disabled={req.busy} onClick={()=>void optimize()}><GitFork size={16}/>{t('tree.optimize')}</button>{current.recipe&&<button className="button" onClick={()=>{setRoot(old=>replace(old,current.id,node(current.name,current.id)));clear()}}>{t('smt3.clearBranch')}</button>}</div>
 {notice&&<Issue>{t('smt3.branchNotUsable')}</Issue>}{page&&<Recipes page={page} choose={useRecipe} busy={req.busy} paginate={n=>void recipes(n)}/>}
 {plan&&<Result value={plan} entities={entities}/>}<RequestError error={req.error}/>{req.busy&&<p role="status">{t('tree.loading')}</p>}</section>
}
export function SkillPicker({all,value,onChange,label}:{all:string[];value:string[];onChange:(v:string[])=>void;label:string}){
 const {t}=useI18n(),[query,setQuery]=useState('')
 const shown=all.filter(n=>n.toLowerCase().includes(query.toLowerCase()))
 return <div className="smt3-skill-picker"><h3>{label} ({value.length}/8)</h3><div className="smt3-selected-skills">{value.map(s=><button type="button" className="button" key={s} onClick={()=>onChange(value.filter(n=>n!==s))}>{s}<X size={14}/></button>)}</div>
 <label className="search"><Search size={16}/><input aria-label={t('smt3.skillFilter')} placeholder={t('smt3.skillFilter')} type="search" value={query} onChange={e=>setQuery(e.target.value)}/></label><div className="smt3-skill-options">{shown.map(n=><label key={n} className="smt3-check"><input type="checkbox" checked={value.includes(n)} disabled={value.length>=8&&!value.includes(n)} onChange={e=>onChange(e.target.checked?[...value,n]:value.filter(x=>x!==n))}/>{n}</label>)}</div></div>
}
export function Smt4BuildView({game,catalog,selected,metadata,saved,save,library}:PageData&{saved?:Entry;save:Save;library:()=>void}){
 const {t}=useI18n(),entities=catalog.entities,skills=catalog.skills.map(s=>s.name),goalSkills=catalog.skills.filter(s=>s.transferable||Object.prototype.hasOwnProperty.call(selected.skills,s.name)).map(s=>s.name),req=useRequest(game.id)
 const [state,setState]=useState(startingState),[mode,setMode]=useState<Mode>('ordinary'),[ingredients,setIngredients]=useState<string[]>(['','']),[wanted,setWanted]=useState<string[]>(saved?.payload.skills??[])
 const [title,setTitle]=useState(saved?.title??selected.name),[saveError,setSaveError]=useState<MessageRef>()
 const [actual,setActual]=useState<(string[]|null)[]>([null,null]),[levels,setLevels]=useState<(number|null)[]>([null,null]),[result,setResult]=useState<Obj>()
 const [section,setSection]=useState<'direct'|'plan'|'whisper'|'evolution'>(saved?'plan':'direct')
 const [whisperDemon,setWhisperDemon]=useState({name:selected.name,level:null as number|null,skills:null as string[]|null}),[protagonistSkills,setProtagonistSkills]=useState<string[]>([]),[protagonistSlots,setProtagonistSlots]=useState(4),[awakening,setAwakening]=useState(false),[levelUp,setLevelUp]=useState(false),[alreadyOwned,setAlreadyOwned]=useState(false)
 function clear(){req.clear();setResult(undefined)}
 const updateMaterials=(v:string[])=>{clear();setActual(v.map((n,i)=>n===ingredients[i]?actual[i]??null:null));setLevels(v.map((n,i)=>n===ingredients[i]?levels[i]??null:null));setIngredients(v)}
 const donors=ingredients.map((name,i)=>({name,level:levels[i],skills:actual[i]}))
 const [owned,setOwned]=useState<{name:string;level:number|null;skills:string[]|null}[]>([])
 const [policy,setPolicy]=useState<'progression'|'classic'>('progression')
 async function action(){clear();const base={target:selected.name,state:statePayload(game.id,state)};const iv=game.id==='smt4';const payload=section==='direct'?(iv?{ingredients:donors,target:selected.name,state:base.state,mode,selected:wanted}:{ingredients:donors,state:base.state,mode,desired_skills:wanted}):section==='plan'?{...base,owned,mode:policy,skills:wanted}:section==='whisper'?(iv?{...whisperDemon,level:whisperDemon.level??entities.find(e=>e.name===whisperDemon.name)?.level,whispered:awakening,flynn_skills:protagonistSkills,event_ready:levelUp?true:null,state:base.state}:{demon:whisperDemon,state:base.state,desired_skills:wanted,protagonist_skills:protagonistSkills,protagonist_skill_slots:protagonistSlots,awakening,event_ready:levelUp?true:null}):(iv?{...whisperDemon,level:whisperDemon.level??entities.find(e=>e.name===whisperDemon.name)?.level,state:base.state,level_up_confirmed:levelUp,already_owned:alreadyOwned}:{demon:whisperDemon,state:base.state,event_ready:levelUp?true:null,result_owned:alreadyOwned?true:false});const v=await req.run<Obj>(section==='direct'?'inheritance':section==='plan'?'plan-build':section,payload);if(v)setResult(v)}
 const maximum=game.id==='smt4a'?999:99
 return <section className="tool-page smt3-workbench-section smt4-workbench"><div className="tool-head"><h1 className="display">{t('nav.build')}</h1><PersonaChoice entities={entities} name={selected.name} onChange={n=>navigate('build',n)} label={t('smt3.targetDemon')}/></div>
 <StateFields game={game.id} state={state} entities={entities} onChange={v=>{clear();setState(v)}}/>
 <div className="smt3-tabs">{(['direct','plan','whisper','evolution'] as const).map(s=><button type="button" className={'button '+(s===section?'primary':'')} key={s} aria-pressed={s===section} onClick={()=>{clear();setSection(s);if(s==='plan')setWanted(old=>old.filter(n=>goalSkills.includes(n)))}}>{t(s==='direct'?'smt3.directSkills':s==='plan'?'smt3.skillPlan':s==='evolution'?'smt3.evolution':'smt4.whisper')}</button>)}</div>
 <div className="work-columns smt3-columns"><section>
 {section!=='evolution'&&!(section==='whisper'&&game.id==='smt4')&&<SkillPicker all={section==='plan'?goalSkills:skills} value={wanted} onChange={v=>{clear();setWanted(v)}} label={t('smt3.wanted')}/>}
 {section==='plan'?<><div className="smt3-row"><label className="smt3-field">{t('smt4.specName')}<input maxLength={100} value={title} onChange={e=>setTitle(e.target.value)}/></label><button type="button" className="button" disabled={!wanted.length||wanted.some(n=>!goalSkills.includes(n))} onClick={()=>void save('build',{skills:wanted},title).catch(e=>setSaveError(message(e)))}>{t('smt4.saveBuild')}</button><button type="button" className="button" onClick={library}>{t('library.savedBuilds')}</button></div><p className="muted">{t('smt4.saveSpec')}</p><RequestError error={saveError}/><Choice label={t('smt3.routeMode')} value={policy} onChange={v=>{clear();setPolicy(v as typeof policy)}}><option value="progression">{t('smt3.stricter')}</option><option value="classic">{t('smt3.classic')}</option></Choice><p className="muted">{t('smt3.planHint')}</p>{owned.map((d,i)=><fieldset className="smt3-donor-box" key={i}><legend>{t('smt3.donor')} {i+1}</legend><PersonaChoice entities={entities} name={d.name} empty onChange={n=>{clear();setOwned(owned.map((x,j)=>j===i?{name:n,level:null,skills:null}:x))}}/><NumberField label={t('smt3.currentLevel')} value={d.level} min={entities.find(e=>e.name===d.name)?.level??1} max={maximum} onChange={v=>{clear();setOwned(owned.map((x,j)=>j===i?{...x,level:v}:x))}}/><label className="smt3-check"><input type="checkbox" checked={d.skills!==null} onChange={e=>{clear();setOwned(owned.map((x,j)=>j===i?{...x,skills:e.target.checked?[]:null}:x))}}/>{t('smt3.skillsReport')}</label>{d.skills&&<SkillPicker all={skills} value={d.skills} onChange={v=>{clear();setOwned(owned.map((x,j)=>j===i?{...x,skills:v}:x))}} label={t('smt3.selectedSkills')}/>}<button type="button" className="text-button" onClick={()=>{clear();setOwned(owned.filter((_,j)=>i!==j))}}>{t('smt3.removeDonor')}</button></fieldset>)}<button type="button" className="text-button" disabled={owned.length>=12} onClick={()=>{clear();setOwned([...owned,{name:'',level:null,skills:null}])}}>{t('smt3.addDonor')}</button></>:section==='whisper'||section==='evolution'?<fieldset className="smt3-donor-box"><legend>{t(section==='whisper'?'smt4.whisper':'smt3.evolution')}</legend><PersonaChoice entities={entities} name={whisperDemon.name} onChange={n=>{clear();setWhisperDemon({name:n,level:null,skills:null})}}/><NumberField label={t('smt3.currentLevel')} value={whisperDemon.level} min={entities.find(e=>e.name===whisperDemon.name)?.level??1} max={maximum} onChange={v=>{clear();setWhisperDemon(d=>({...d,level:v}))}}/><label className="smt3-check"><input type="checkbox" checked={whisperDemon.skills!==null} onChange={e=>{clear();setWhisperDemon(d=>({...d,skills:e.target.checked?[]:null}))}}/>{t('smt3.skillsReport')}</label>{whisperDemon.skills!==null&&<SkillPicker all={skills} value={whisperDemon.skills} onChange={v=>{clear();setWhisperDemon(d=>({...d,skills:v}))}} label={t('smt3.selectedSkills')}/>} {section==='whisper'&&<>{game.id==='smt4a'&&<NumberField label={t('smt4.protagonistSlots')} value={protagonistSlots} min={4} max={8} onChange={v=>{clear();setProtagonistSlots(v??4)}}/>}<SkillPicker all={skills} value={protagonistSkills} onChange={v=>{clear();setProtagonistSkills(v)}} label={t('smt4.protagonistSkills')}/><label className="smt3-check"><input type="checkbox" checked={awakening} onChange={e=>{clear();setAwakening(e.target.checked)}}/>{t(game.id==='smt4a'?'smt4.awakeningSlot':'smt4.whisperConsumed')}</label>{<label className="smt3-check"><input type="checkbox" checked={levelUp} onChange={e=>{clear();setLevelUp(e.target.checked)}}/>{t('smt4.eventReady')}</label>}</>}{section==='evolution'&&<><label className="smt3-check"><input type="checkbox" checked={levelUp} onChange={e=>{clear();setLevelUp(e.target.checked)}}/>{t('smt3.confirmedLevelUp')}</label><label className="smt3-check"><input type="checkbox" checked={alreadyOwned} onChange={e=>{clear();setAlreadyOwned(e.target.checked)}}/>{t('smt3.alreadyOwned')}</label></>}</fieldset>:<>
 <Materials entities={entities} ingredients={ingredients} mode={mode} setMode={m=>{clear();setMode(m);if(m==='ordinary')updateMaterials(ingredients.slice(0,2))}} setIngredients={updateMaterials} max={metadata.max_ingredients??4}/>
 {ingredients.map((name,i)=><fieldset key={i} className="smt3-donor-box"><legend>{name||t('fusion.ingredient',{number:i+1})}</legend><NumberField label={t('smt3.currentLevel')} min={entities.find(e=>e.name===name)?.level??1} value={levels[i]??null} max={maximum} onChange={v=>{clear();setLevels(ingredients.map((_,j)=>j===i?v:levels[j]??null))}}/><label className="smt3-check"><input type="checkbox" checked={actual[i]!=null} onChange={e=>{clear();setActual(ingredients.map((_,j)=>j===i?(e.target.checked?[]:null):actual[j]??null))}}/>{t('smt3.skillsReport')}</label>{actual[i]!=null?<SkillPicker all={skills} value={actual[i]??[]} onChange={v=>{clear();setActual(ingredients.map((_,j)=>j===i?v:actual[j]??null))}} label={t('smt3.selectedSkills')}/>:<p className="muted">{t('smt3.nativeAssumption')}</p>}</fieldset>)}</>}
 <button type="button" className="button primary" disabled={req.busy||(section==='plan'?(!wanted.length||owned.some(d=>!d.name)):section==='direct'?!validIngredients(ingredients):!whisperDemon.name)} onClick={()=>void action()}>{t(section==='plan'?'smt3.findSkillRoute':'smt3.analyzeSkills')} <ArrowRight size={16}/></button><RequestError error={req.error}/></section><section>{result?<Result value={result} entities={entities}/>:<p className="muted">{t('smt3.noResults')}</p>}{req.busy&&<p role="status">{t('tree.loading')}</p>}</section></div></section>
}
