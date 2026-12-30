import { useDeferredValue, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { BookOpen, Minus, Plus, Search, Waypoints } from 'lucide-react'
import {
  api, ApiError, message, normalize, validStrikersRecipe, type Catalog, type Entity, type Game,
  type PlanMode, type StrikersOwned, type StrikersPlan, type StrikersPlanNode, type StrikersPlanRequest,
} from './api'
import { Dialog, Issue } from './ui'
import { DataSources } from './Provenance'
import { useI18n, type MessageKey, type MessageRef } from './i18n'

const statusKeys: Record<StrikersPlan['status'], MessageKey> = {
  found: 'p5s.routeFound', already_owned: 'p5s.routeAlreadyOwned',
  no_verified_route: 'p5s.routeNotFound', incomplete: 'p5s.routeIncomplete',
}
const reasonKeys: Record<NonNullable<StrikersPlan['reason']>, MessageKey> = {
  progression_restricted: 'p5s.progressionRestricted', source_limited: 'p5s.sourceLimited', search_limit: 'p5s.searchLimit',
}
const originKeys: Record<StrikersPlanNode['origin'], MessageKey> = {
  owned: 'p5s.originOwned', acquire: 'p5s.originAcquire', fusion: 'p5s.originFusion',
}
const integer = (value: unknown, min = 0, max = Number.MAX_SAFE_INTEGER): value is number =>
  typeof value === 'number' && Number.isInteger(value) && value >= min && value <= max

// Verify response identity, actual gates and occurrence topology before showing
// instructions; do not infer missing levels or combine duplicate occurrences.
export function validStrikersPlan(result: StrikersPlan, request: StrikersPlanRequest, catalog: Catalog) {
  if (!result || result.target !== request.target || result.mode !== request.mode ||
      result.basis !== 'verified_fixed_recipes' || !Object.prototype.hasOwnProperty.call(statusKeys,result.status) ||
      result.reason !== null && !Object.prototype.hasOwnProperty.call(reasonKeys,result.reason) ||
      !Array.isArray(result.nodes) || !Array.isArray(result.missing) || !integer(result.operations)) return false
  if (result.status === 'no_verified_route' || result.status === 'incomplete')
    return result.reason !== null && (result.status === 'incomplete' ? result.reason === 'search_limit' : result.reason !== 'search_limit') &&
      !request.owned.some(item=>item.name===request.target) && result.root_id === null && result.nodes.length === 0 && result.missing.length === 0 && result.operations === 0
  if (result.reason !== null || result.root_id === null || result.root_id !== result.nodes.length) return false
  const byName = new Map(catalog.entities.map(entity => [entity.name,entity]))
  const owned = new Map(request.owned.map(item => [item.name,item.current_level]))
  const prior = new Map<number, StrikersPlanNode>()
  const consumed = new Set<number>()
  const missing: number[] = []
  let operations = 0
  for (const node of result.nodes) {
    const entity = byName.get(node?.persona)
    if (!node || !entity || node.id!==prior.size+1 || prior.has(node.id) ||
        !Object.prototype.hasOwnProperty.call(originKeys,node.origin) ||
        node.base_level !== entity.level || !integer(node.required_level,node.base_level,99) ||
        node.training_from_base !== node.required_level-node.base_level ||
        !Array.isArray(node.ingredients) || new Set(node.ingredients).size !== node.ingredients.length ||
        node.ingredients.some(id => !prior.has(id) || consumed.has(id)) ||
        node.area !== null && typeof node.area !== 'string' || node.origin !== 'acquire' && node.area !== null) return false
    if (node.origin === 'owned') {
      if (!owned.has(node.persona) || node.current_level !== owned.get(node.persona) || node.recipe !== null ||
          node.ingredients.length || node.training_levels !== (node.current_level === null ? null : Math.max(0,node.required_level-node.current_level))) return false
    } else {
      if (owned.has(node.persona) || node.current_level !== null || node.training_levels !== null) return false
      if (node.origin === 'acquire') {
        if (node.recipe !== null || node.ingredients.length || !node.area?.trim()) return false
        missing.push(node.id)
      } else {
        const recipe = node.recipe
        if (!recipe || !validStrikersRecipe(recipe,catalog) || recipe.result !== node.persona ||
            recipe.ingredients.length !== node.ingredients.length) return false
        for (let i=0;i<node.ingredients.length;i++) {
          const child=prior.get(node.ingredients[i])!, ingredient=recipe.ingredients[i]
          if (child.persona !== ingredient.name || child.required_level !== ingredient.min_level ||
              request.mode === 'progression' && child.origin !== 'owned' && child.required_level >= node.base_level) return false
        }
        operations++
        node.ingredients.forEach(id => consumed.add(id))
      }
    }
    prior.set(node.id,node)
  }
  const root=prior.get(result.root_id)
  if (!root || root.persona !== request.target || root.required_level!==root.base_level || consumed.has(root.id) ||
      consumed.size !== prior.size-1 || operations !== result.operations ||
      JSON.stringify(missing) !== JSON.stringify(result.missing)) return false
  return result.status === 'already_owned' ? root.origin === 'owned' && prior.size===1 && operations===0 && !missing.length
    : root.origin === 'fusion' && operations>0 && !owned.has(request.target)
}
function parseLevel(value: string, minimum: number): number | null | undefined {
  if (value === '') return null
  return /^\d{1,2}$/.test(value) && integer(Number(value),minimum,99) ? Number(value) : undefined
}

function StrikersInventory({ entities, values, onApply, onClose }: {
  entities: Entity[]; values: StrikersOwned[]; onApply: (next: StrikersOwned[]) => void; onClose: () => void
}) {
  const { t, personaLabel } = useI18n()
  const [picked,setPicked] = useState(new Map(values.map(item => [item.name,item.current_level === null ? '' : String(item.current_level)])))
  const [query,setQuery] = useState('')
  const search=normalize(useDeferredValue(query))
  const byName=new Map(entities.map(entity=>[entity.name,entity]))
  const valid=[...picked].every(([name,value])=>parseLevel(value,byName.get(name)!.level)!==undefined)
  return <Dialog title={t('p5s.inventoryTitle')} onClose={onClose}>
    <p>{t('p5s.inventoryHint')}</p>
    <label className="search mt-3"><Search size={17} /><input type="search" value={query} onChange={event=>setQuery(event.target.value)}
      aria-label={t('tree.findIngredients')} placeholder={t('tree.findIngredients')} /></label>
    <div className="strikers-inventory">
      {entities.filter(entity=>normalize(entity.name+' '+(entity.name_ja??'')).includes(search)).map(entity=><div key={entity.name}>
        <label className="check-label">
          <input type="checkbox" checked={picked.has(entity.name)} onChange={event=>{
            const next=new Map(picked)
            if(event.target.checked)next.set(entity.name,'');else next.delete(entity.name)
            setPicked(next)
          }} />{personaLabel(entity)} <small>{t('common.level',{level:entity.level})}</small>
        </label>
        {picked.has(entity.name)&&<label className="strikers-held-level">{t('p5s.currentLevel',{name:personaLabel(entity)})}
          <input type="number" step={1} min={entity.level} max={99} placeholder={t('p5s.levelUnreported')} value={picked.get(entity.name)}
            onChange={event=>setPicked(old=>new Map(old).set(entity.name,event.target.value))} />
        </label>}
      </div>)}
    </div>
    <div className="build-route-actions">
      <button className="button" onClick={()=>setPicked(new Map())}>{t('common.clear')}</button>
      <button className="button primary" disabled={!valid} onClick={()=>onApply([...picked].map(([name,value])=>({
        name,current_level:parseLevel(value,byName.get(name)!.level) as number|null
      })))}>{t('tree.useSelection',{count:picked.size})}</button>
    </div>
  </Dialog>
}

function CascadeResult({ result, catalog, game }: { result: StrikersPlan; catalog: Catalog; game: Game }) {
  const { t, locale, personaLabel } = useI18n()
  const byName=new Map(catalog.entities.map(entity=>[entity.name,entity]))
  const byId=new Map(result.nodes.map(node=>[node.id,node]))
  const label=(name:string)=>personaLabel(byName.get(name)??{name})
  const [collapsed,setCollapsed]=useState(new Set<number>())
  const [sourceIds,setSourceIds]=useState<string[]>()
  const depths=new Map<number,number>()
  function mapDepth(id:number,depth:number) {
    depths.set(id,depth)
    byId.get(id)?.ingredients.forEach(child=>mapDepth(child,depth+1))
  }
  if(result.root_id!==null)mapDepth(result.root_id,0)
  const maxDepth=Math.max(0,...depths.values())
  const [visibleDepth,setVisibleDepth]=useState(()=>window.matchMedia('(prefers-reduced-motion: reduce)').matches?maxDepth:0)
  const [reveal,setReveal]=useState(true)
  useEffect(()=>{
    const motion=window.matchMedia('(prefers-reduced-motion: reduce)')
    if(motion.matches||!reveal){setVisibleDepth(maxDepth);return}
    const step=Math.max(1,Math.ceil(maxDepth/6))
    const timer=window.setInterval(()=>setVisibleDepth(old=>{
      if(old+step>=maxDepth){window.clearInterval(timer);return maxDepth}
      return old+step
    }),150)
    const changed=()=>{if(motion.matches){window.clearInterval(timer);setVisibleDepth(maxDepth)}}
    motion.addEventListener('change',changed)
    return()=>{window.clearInterval(timer);motion.removeEventListener('change',changed)}
  },[maxDepth,reveal])
  function toggle(id:number) {
    setReveal(false)
    setVisibleDepth(maxDepth)
    setCollapsed(old=>{const next=new Set(old);if(next.has(id))next.delete(id);else next.add(id);return next})
  }
  function branch(id:number) {
    const node=byId.get(id)!,depth=depths.get(id)!
    if(depth>visibleDepth)return null
    const hasChildren=node.ingredients.length>0,expanded=!collapsed.has(id)
    return <li className="strikers-branch" data-strikers-node={id} data-strikers-origin={node.origin} data-strikers-depth={depth} key={id}>
      <article>
        <header><span className="muted">#{id}</span><strong>{label(node.persona)}</strong>
          <span>{t('p5s.requiredLevel',{level:node.required_level})}</span>
          {hasChildren&&<button className="square" type="button" aria-expanded={expanded}
            aria-label={t(expanded?'p5s.collapseBranch':'p5s.expandBranch',{name:label(node.persona)})} onClick={()=>toggle(id)}>
            {expanded?<Minus size={17}/>:<Plus size={17}/>}
          </button>}
        </header>
        <p>{t(originKeys[node.origin])} · {t('p5s.baseLevel',{level:node.base_level})}</p>
        {node.origin==='owned'
          ? <p>{node.current_level===null?t('p5s.trainingUnknown'):t('p5s.reportedLevel',{level:node.current_level})}
              {node.training_levels!==null&&node.training_levels>0?' · '+t('p5s.trainMore',{count:node.training_levels}):''}</p>
          : node.training_from_base>0&&<p>{t('p5s.trainingFromBase',{count:node.training_from_base})}</p>}
        {node.area&&<p className="summon-raw">{node.area}</p>}
        {node.recipe?.condition&&<p className="summon-raw">{node.recipe.condition}</p>}
      </article>
      {hasChildren&&expanded&&<ul>{node.ingredients.map(branch)}</ul>}
    </li>
  }
  return <section className="strikers-cascade-result" data-strikers-plan-status={result.status} data-reveal-depth={visibleDepth} aria-label={t('p5s.cascadeResult')}>
    <h3 className="subhead" role="status">{t(statusKeys[result.status])}</h3>
    {result.reason&&<p>{t(reasonKeys[result.reason])}</p>}
    {result.root_id!==null&&<>
      <p className="muted">{t('p5s.routeSummary',{operations:result.operations,missing:result.missing.length})}</p>
      <ul className="strikers-branches">{branch(result.root_id)}</ul>
      <button className="text-button" onClick={()=>setSourceIds(result.nodes.flatMap(node=>[byName.get(node.persona)!.source_id,...(node.recipe?[node.recipe.source_id]:[])]))}>
        <BookOpen size={16}/>{t('catalog.dataSources')}
      </button>
    </>}
    <p className="muted">{t('p5s.cascadeScope')}</p>
    {locale!=='en'&&result.nodes.some(node=>node.area||node.recipe?.condition)&&<p className="muted">{t('common.sourceFallback')}</p>}
    {sourceIds&&<DataSources game={game} catalog={catalog} sourceIds={sourceIds} onClose={()=>setSourceIds(undefined)}/>}
  </section>
}

type PlanState={key:string;kind:'loading'}|{key:string;kind:'result';value:StrikersPlan}|{key:string;kind:'error';error:MessageRef}

export function StrikersCascade({ game,catalog,target,owned }: { game:Game;catalog:Catalog;target:Entity;owned:string[] }) {
  const { t }=useI18n()
  const [mode,setMode]=useState<PlanMode>('progression')
  const [selection,setSelection]=useState<StrikersOwned[]>()
  const [inventory,setInventory]=useState(false)
  const [state,setState]=useState<PlanState>()
  const active=useRef<AbortController|undefined>(undefined)
  const available=useMemo(()=>{
    const names=new Set(catalog.entities.map(entity=>entity.name))
    return [...new Map((selection??owned.map(name=>({name,current_level:null}))).filter(item=>names.has(item.name)).map(item=>[item.name,item])).values()]
      .sort((a,b)=>a.name.localeCompare(b.name,'en'))
  },[selection,owned,catalog])
  const key=JSON.stringify([game.id,target.name,mode,available])
  const visible=state?.key===key?state:undefined
  const busy=visible?.kind==='loading'
  const previous=useRef(key)
  function clearPlan(){active.current?.abort();active.current=undefined;setState(undefined)}
  useLayoutEffect(()=>{if(previous.current!==key){previous.current=key;clearPlan()}},[key])
  useEffect(()=>()=>active.current?.abort(),[])
  async function optimize(){
    active.current?.abort()
    const controller=new AbortController()
    active.current=controller
    const request:StrikersPlanRequest={target:target.name,mode,owned:available}
    setState({key,kind:'loading'})
    try{
      const value=await api<StrikersPlan>('/games/'+game.id+'/strikers-plan','POST',request,undefined,controller.signal)
      if(active.current!==controller||controller.signal.aborted)return
      if(!validStrikersPlan(value,request,catalog))throw new ApiError(502,'Invalid Strikers fusion data.')
      setState({key,kind:'result',value})
    }catch(error){if(active.current===controller&&!controller.signal.aborted)setState({key,kind:'error',error:message(error)})}
    finally{if(active.current===controller)active.current=undefined}
  }
  return <section className="strikers-cascade" aria-label={t('p5s.cascadeTitle')}>
    <h2 className="subhead">{t('p5s.cascadeTitle')}</h2>
    <p className="muted">{t('p5s.cascadeScope')}</p>
    <div className="strikers-cascade-controls">
      <label>{t('p5s.cascadePolicy')}
        <select value={mode} onChange={event=>setMode(event.target.value as PlanMode)}>
          <option value="progression">{t('tree.progression')}</option>
          <option value="classic">{t('tree.classic')}</option>
        </select>
      </label>
      <p className="muted">{t(mode==='progression'?'p5s.progressionHint':'p5s.classicHint')}</p>
      <div className="build-route-actions">
        <button className="button" onClick={()=>setInventory(true)}>{t('common.countAvailable',{count:available.length})}</button>
        {selection!==undefined&&<button className="text-button" onClick={()=>setSelection(undefined)}>{t('buildRoute.useCollection')}</button>}
      </div>
      <div className="build-route-actions">
        <button className="button primary" disabled={busy} onClick={()=>void optimize()}><Waypoints size={17}/>{t(busy?'p5s.optimizingCascade':'p5s.optimizeCascade')}</button>
        {busy&&<button className="button" onClick={clearPlan}>{t('common.cancel')}</button>}
      </div>
    </div>
    {busy&&<p role="status">{t('p5s.optimizingCascade')}</p>}
    {visible?.kind==='error'&&<Issue>{t(visible.error)} <button className="text-button" onClick={()=>void optimize()}>{t('common.retry')}</button></Issue>}
    {visible?.kind==='result'&&<CascadeResult key={key} result={visible.value} catalog={catalog} game={game}/>}
    {inventory&&<StrikersInventory entities={catalog.entities} values={available} onClose={()=>setInventory(false)}
      onApply={values=>{setInventory(false);setSelection(values)}}/>}
  </section>
}
