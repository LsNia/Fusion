import { useEffect, useRef, useState } from 'react'
import { BookOpen, GitFork, Layers } from 'lucide-react'
import { api, message, type PlanMode, type Recipe } from './api'
import { msg, useI18n, type MessageRef } from './i18n'
import { Issue } from './ui'
import './noDataDemo.css'

type DemoItem = { name: string; level: number; stats: number[]; special: boolean }
type DemoCatalog = { synthetic: true; description: string; default_target: string; entities: DemoItem[]; recipes: Recipe[] }
type DemoPlan = { missing: string[]; operations: number; steps: Recipe[] }
const record = (value: unknown): value is Record<string, unknown> => !!value && typeof value === 'object' && !Array.isArray(value)
const recipeValid = (recipe: unknown, names: Set<string>): recipe is Recipe => record(recipe) &&
  typeof recipe.result === 'string' && names.has(recipe.result) && Array.isArray(recipe.ingredients) &&
  recipe.ingredients.length === 2 && new Set(recipe.ingredients).size === 2 &&
  recipe.ingredients.every(name => typeof name === 'string' && names.has(name)) &&
  recipe.kind === 'normal' && typeof recipe.condition === 'string'
function catalogValid(value: unknown): value is DemoCatalog {
  if (!record(value) || value.synthetic !== true || typeof value.description !== 'string' || typeof value.default_target !== 'string' ||
    !Array.isArray(value.entities) || value.entities.length < 2 || value.entities.length > 100 || !Array.isArray(value.recipes)) return false
  const names = new Set<string>()
  for (const entity of value.entities) {
    if (!record(entity) || typeof entity.name !== 'string' || !entity.name || names.has(entity.name) || typeof entity.level !== 'number' ||
      !Number.isInteger(entity.level) || entity.level < 1 || entity.level > 99 || typeof entity.special !== 'boolean' ||
      !Array.isArray(entity.stats) || entity.stats.length !== 5 || !entity.stats.every(stat => Number.isInteger(stat))) return false
    names.add(entity.name)
  }
  return names.has(value.default_target) && value.recipes.every(recipe => recipeValid(recipe, names))
}
function planValid(value: unknown, names: Set<string>): value is DemoPlan {
  return record(value) && typeof value.operations === 'number' && Number.isInteger(value.operations) && value.operations >= 0 &&
    Array.isArray(value.missing) && value.missing.every(name => typeof name === 'string' && names.has(name)) &&
    Array.isArray(value.steps) && value.steps.length === value.operations && value.steps.every(recipe => recipeValid(recipe, names))
}
type Result<T> = { kind: 'idle' | 'loading' } | { kind: 'ready'; value: T } | { kind: 'error'; error: MessageRef }
function useDemoAction<T>() {
  const active = useRef<AbortController | null>(null)
  const [state, setState] = useState<Result<T>>({ kind: 'idle' })
  useEffect(() => () => active.current?.abort(), [])
  function reset() { active.current?.abort(); active.current = null; setState({ kind: 'idle' }) }
  async function run(work: (signal: AbortSignal) => Promise<T | undefined>) {
    active.current?.abort()
    const controller = new AbortController(); active.current = controller
    setState({ kind: 'loading' })
    try {
      const value = await work(controller.signal)
      if (!controller.signal.aborted) setState(value === undefined ? { kind: 'error', error: msg('demo.invalidResponse') } : { kind: 'ready', value })
    } catch (error) {
      if (!controller.signal.aborted) setState({ kind: 'error', error: message(error) })
    }
  }
  return { state, run, reset }
}
const recipeText = (recipe: Recipe) => recipe.ingredients.join(' + ') + ' → ' + recipe.result

export function NoDataDemo() {
  const { t } = useI18n()
  const demo = useDemoAction<DemoCatalog>()
  return <section className="no-data-demo" aria-label={t('demo.noDataTitle')}>
    <BookOpen size={36} aria-hidden="true" />
    <h1 className="display">{t('demo.noDataTitle')}</h1>
    <p>{t('demo.noDataBody')}</p>
    <div><p>{t('demo.importExample')}</p><code>python -m app.seed --snapshot-dir /datasets --edition p5r</code></div>
    {demo.state.kind !== 'ready' && <button className="button primary" disabled={demo.state.kind === 'loading'} onClick={() => void demo.run(async signal => {
      const value = await api<unknown>('/demo', 'GET', undefined, undefined, signal)
      return catalogValid(value) ? value : undefined
    })}><Layers size={18} />{t(demo.state.kind === 'loading' ? 'demo.loading' : 'demo.try')}</button>}
    <Issue>{demo.state.kind === 'error' && t(demo.state.error)}</Issue>
    {demo.state.kind === 'ready' && <SyntheticDemo data={demo.state.value} />}
  </section>
}

function SyntheticDemo({ data }: { data: DemoCatalog }) {
  const { t } = useI18n()
  const names = new Set(data.entities.map(item => item.name))
  const [ingredients, setIngredients] = useState([data.entities[0].name, data.entities[1].name])
  const [target, setTarget] = useState(data.default_target)
  const [owned, setOwned] = useState<string[]>([])
  const [mode, setMode] = useState<PlanMode>('progression')
  const fusion = useDemoAction<Recipe>(), plan = useDemoAction<DemoPlan>()
  const options = data.entities.map(item => <option key={item.name} value={item.name}>{item.name} · {t('common.level', { level: item.level })}</option>)
  return <section className="synthetic-demo" aria-label={t('demo.title')} data-synthetic="true">
    <h2 className="display">{t('demo.title')}</h2>
    <p className="synthetic-disclaimer">{t('demo.disclaimer')}</p>
    <details><summary>{t('demo.recipes')}</summary><ul className="demo-steps">{data.recipes.map(recipe => <li key={recipeText(recipe)}>{recipeText(recipe)}</li>)}</ul></details>
    <div className="demo-tools">
      <form className="demo-tool" onSubmit={event => {
        event.preventDefault()
        const chosen = [...ingredients]
        void fusion.run(async signal => {
          const value = await api<unknown>('/demo/fuse', 'POST', { ingredients: chosen }, undefined, signal)
          return recipeValid(value, names) && value.ingredients.every(name => chosen.includes(name)) ? value : undefined
        })
      }}>
        <h3 className="subhead">{t('fusion.calculator')}</h3>
        {ingredients.map((name, i) => <label key={i}>{t('demo.item', { number: i + 1 })}<select value={name} onChange={event => {
          fusion.reset(); setIngredients(previous => previous.map((item, index) => index === i ? event.target.value : item))
        }}>{options}</select></label>)}
        <button className="button primary" disabled={ingredients[0] === ingredients[1] || fusion.state.kind === 'loading'}>{t(fusion.state.kind === 'loading' ? 'fusion.calculating' : 'fusion.calculate')}</button>
        <Issue>{ingredients[0] === ingredients[1] ? t('error.demoDistinct') : fusion.state.kind === 'error' && t(fusion.state.error)}</Issue>
        {fusion.state.kind === 'ready' && <div className="demo-fuse-result" role="status"><strong>{t('demo.result')}</strong><p>{recipeText(fusion.state.value)}</p></div>}
      </form>
      <form className="demo-tool" onSubmit={event => {
        event.preventDefault()
        const request = { target, owned: [...owned], mode }
        void plan.run(async signal => {
          const value = await api<unknown>('/demo/optimize', 'POST', request, undefined, signal)
          return planValid(value, names) ? value : undefined
        })
      }}>
        <h3 className="subhead">{t('demo.route')}</h3>
        <label>{t('demo.target')}<select value={target} onChange={event => { plan.reset(); setTarget(event.target.value) }}>{options}</select></label>
        <label>{t('tree.recipePolicy')}<select value={mode} onChange={event => { plan.reset(); setMode(event.target.value as PlanMode) }}>
          <option value="progression">{t('tree.progression')}</option><option value="classic">{t('tree.classic')}</option>
        </select></label>
        <fieldset><legend>{t('demo.owned')}</legend><div className="demo-owned">{data.entities.map(item => <label key={item.name}>
          <input type="checkbox" checked={owned.includes(item.name)} onChange={event => { plan.reset(); setOwned(previous => event.target.checked ? [...previous, item.name] : previous.filter(name => name !== item.name)) }} />{item.name}
        </label>)}</div></fieldset>
        <button className="button primary" disabled={plan.state.kind === 'loading'}><GitFork size={17} />{t(plan.state.kind === 'loading' ? 'tree.findingRoutes' : 'tree.optimize')}</button>
        <Issue>{plan.state.kind === 'error' && t(plan.state.error)}</Issue>
        {plan.state.kind === 'ready' && <div className="demo-plan-result" role="status">
          <strong>{t(plan.state.value.operations === 1 ? 'tree.summaryOne' : 'tree.summaryMany', { missing: plan.state.value.missing.length, operations: plan.state.value.operations })}</strong>
          {plan.state.value.missing.length > 0 ? <p>{t('tree.supplySeparately', { names: plan.state.value.missing.join(', ') })}</p> : plan.state.value.operations === 0 && <p>{t('tree.alreadyAvailable')}</p>}
          {plan.state.value.steps.length > 0 && <ol className="demo-steps">{plan.state.value.steps.map((recipe, i) => <li key={i}>{recipeText(recipe)}</li>)}</ol>}
        </div>}
      </form>
    </div>
  </section>
}
