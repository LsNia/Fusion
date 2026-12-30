import { useDeferredValue, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { ExternalLink, GitFork, Search, Waypoints } from 'lucide-react'
import {
  api, ApiError, message, normalize, type BuildRouteAssumption, type BuildRouteCapacity,
  type BuildRouteLimitation, type BuildRouteNode, type BuildRouteRequest, type BuildRouteResult,
  type BuildRouteUnmetReason, type Catalog, type Entity, type Game, type PlanMode,
} from './api'
import { Dialog, Issue } from './ui'
import { navigate } from './navigation'
import { useI18n, type MessageKey, type MessageRef } from './i18n'

const statusKeys: Record<BuildRouteResult['status'], MessageKey> = {
  found: 'buildRoute.found', incomplete: 'buildRoute.incomplete',
  unsupported: 'buildRoute.unsupported', not_found: 'buildRoute.notFound',
}
const reasonKeys: Record<BuildRouteUnmetReason, MessageKey> = {
  search_limit: 'buildRoute.reasonSearchLimit',
  scope_limited: 'buildRoute.reasonScope',
  skill_unavailable: 'buildRoute.reasonSkillUnavailable',
  no_native_donor: 'buildRoute.reasonNoNativeDonor',
  native_capacity: 'buildRoute.reasonNativeCapacity',
  no_route_in_model: 'buildRoute.reasonNoModelRoute',
  not_searched: 'buildRoute.reasonNotSearched',
}
const assumptionKeys: Record<BuildRouteAssumption, MessageKey> = {
  species_marks_only: 'buildRoute.assumptionSpecies',
  native_training: 'buildRoute.assumptionTraining',
  known_retained_skills_only: 'buildRoute.assumptionRetained',
  documented_unlocks_assumed: 'buildRoute.assumptionUnlocks',
}
const limitationKeys: Record<BuildRouteLimitation, MessageKey> = {
  other_acquisition_not_modeled: 'buildRoute.limitOtherAcquisition',
  fusion_bonus_levels_not_modeled: 'buildRoute.limitBonusLevels',
  save_conditions_not_verified: 'buildRoute.limitSaveConditions',
  capacity_lower_bound: 'buildRoute.limitCapacity',
  unverified_recipes_excluded: 'buildRoute.limitUnverified',
  randomized_selection_not_simulated: 'buildRoute.limitRandomized',
  level_variants_not_enumerated: 'buildRoute.limitLevelVariants',
}
const originKeys: Record<BuildRouteNode['origin'], MessageKey> = {
  owned: 'buildRoute.originOwned', acquire: 'buildRoute.originAcquire', fusion: 'buildRoute.originFusion',
}
const capacityKeys: Record<BuildRouteCapacity['basis'], MessageKey> = {
  occupied_known: 'buildRoute.capacityOccupied',
  distinct_non_native_known: 'buildRoute.capacityNonNative',
  distinct_eligible_known: 'buildRoute.capacityEligible',
}
const hasKey = (object: object, key: unknown) =>
  typeof key === 'string' && Object.prototype.hasOwnProperty.call(object, key)
const strings = (value: unknown): value is string[] =>
  Array.isArray(value) && value.every(item => typeof item === 'string')
const integer = (value: unknown, min = 0, max = Number.MAX_SAFE_INTEGER): value is number =>
  typeof value === 'number' && Number.isInteger(value) && value >= min && value <= max
const sameNames = (a: string[], b: string[]) =>
  a.length === b.length && JSON.stringify([...a].sort()) === JSON.stringify([...b].sort())
function isSource(source: { url: string; label: string }) {
  if (!source || typeof source.url !== 'string' || typeof source.label !== 'string') return false
  try { return ['http:', 'https:'].includes(new URL(source.url).protocol) } catch { return false }
}

// Fail closed if a response does not belong to this exact request, or cannot
// be displayed as a coherent sequence of real, previous donor occurrences.
// The server remains the authority for rules, capacities and route validity.
function isDisplayableRoute(result: BuildRouteResult, request: BuildRouteRequest, catalog: Catalog) {
  if (!result || !hasKey(statusKeys, result.status) ||
      result.reason !== null && !hasKey(reasonKeys, result.reason) ||
      result.target !== request.target || result.mode !== request.mode ||
      !strings(result.wanted) || !sameNames(result.wanted, request.wanted) ||
      !strings(result.achieved) || !Array.isArray(result.unmet) || !Array.isArray(result.nodes) ||
      !integer(result.operations) || !strings(result.missing) ||
      !['manual_eligibility', 'randomized_eligibility'].includes(result.selection) ||
      result.basis !== 'base_recipes_actual_levels' || result.scope !== 'ordinary_native_donor' ||
      !strings(result.assumptions) || !result.assumptions.every(key => hasKey(assumptionKeys, key)) ||
      !strings(result.limitations) || !result.limitations.every(key => hasKey(limitationKeys, key)) ||
      !Array.isArray(result.sources) || !result.sources.every(isSource)) return false
  if (result.unmet.some(item => !item || typeof item.skill !== 'string' || !hasKey(reasonKeys, item.reason)) ||
      !sameNames([...result.achieved, ...result.unmet.map(item => item.skill)], request.wanted)) return false
  const personas = new Set(catalog.entities.map(entity => entity.name))
  const skills = new Set(catalog.skills.map(skill => skill.name))
  const knownSkills = (names: unknown): names is string[] => strings(names) && names.every(name => skills.has(name))
  const prior = new Map<number, BuildRouteNode>()
  const consumed = new Set<number>()
  if (!result.missing.every(name => personas.has(name))) return false
  for (const node of result.nodes) {
    if (!node || !integer(node.id) || prior.has(node.id) || !personas.has(node.persona) ||
        !hasKey(originKeys, node.origin) || !integer(node.level, 1, 99) ||
        !knownSkills(node.initial_skills) || node.initial_skills.length > 8 ||
        !knownSkills(node.skills) || node.skills.length > 8 ||
        !Array.isArray(node.native) || !Array.isArray(node.transfers) ||
        !Array.isArray(node.ingredients) || !integer(node.capacity, 0, 8) ||
        node.transfers.length > node.capacity ||
        node.native.some(item => !item || !skills.has(item.skill) || !integer(item.learned_at, 0, node.level)) ||
        new Set(node.ingredients).size !== node.ingredients.length ||
        node.ingredients.some(id => !integer(id) || !prior.has(id) || consumed.has(id))) return false
    if (node.origin === 'fusion') {
      const recipe = node.recipe
      if (!recipe || recipe.result !== node.persona || !strings(recipe.ingredients) ||
          !['normal', 'special', 'treasure'].includes(recipe.kind) || typeof recipe.condition !== 'string' ||
          !sameNames(recipe.ingredients, node.ingredients.map(id => prior.get(id)!.persona)) ||
          node.transfers.length > 0 && !node.capacity_evidence) return false
    } else if (node.recipe !== null || node.ingredients.length || node.transfers.length) return false
    if (node.capacity_evidence) {
      const proof = node.capacity_evidence
      if (!hasKey(capacityKeys, proof.basis) || !integer(proof.input_occupied_count) ||
          !integer(proof.counted_skills) || !integer(proof.result_innate_count, 0, 8) ||
          typeof proof.conservative !== 'boolean') return false
    }
    for (const transfer of node.transfers) {
      if (!transfer || !skills.has(transfer.skill) || !node.ingredients.includes(transfer.from_id) ||
          !prior.get(transfer.from_id)?.skills.includes(transfer.skill)) return false
    }
    for (const id of node.ingredients) consumed.add(id)
    prior.set(node.id, node)
  }
  const final = result.final_id === null ? undefined : prior.get(result.final_id)
  if (result.final_id !== null && (!final || final.persona !== request.target ||
      result.achieved.some(skill => !final.skills.includes(skill)))) return false
  if (result.final_id === null && result.achieved.length) return false
  return result.status !== 'found' || !!final && !result.unmet.length
}

function BuildInventory({ entities, values, onApply, onClose }: {
  entities: Entity[]; values: string[]; onApply: (next: string[]) => void; onClose: () => void
}) {
  const { t, personaLabel } = useI18n()
  const [picked, setPicked] = useState(new Set(values))
  const [query, setQuery] = useState('')
  const text = normalize(useDeferredValue(query))
  return <Dialog title={t('tree.availableIngredients')} onClose={onClose}>
    <p>{t('buildRoute.inventoryHint')}</p>
    <label className="search mt-3"><Search size={17} />
      <input type="search" aria-label={t('tree.findIngredients')} placeholder={t('tree.findIngredients')}
        value={query} onChange={event => setQuery(event.target.value)} />
    </label>
    <div className="build-route-inventory">
      {entities.filter(entity => normalize(entity.name + ' ' + (entity.name_ja ?? '')).includes(text)).map(entity =>
        <label key={entity.name}>
          <input type="checkbox" checked={picked.has(entity.name)} onChange={event => {
            const next = new Set(picked)
            if (event.target.checked) next.add(entity.name)
            else next.delete(entity.name)
            setPicked(next)
          }} />
          <span>{personaLabel(entity)}</span><small>{t('common.level', { level: entity.level })}</small>
        </label>
      )}
    </div>
    <div className="build-route-actions">
      <button className="button" onClick={() => setPicked(new Set())}>{t('common.clear')}</button>
      <button className="button primary" onClick={() => onApply([...picked])}>{t('tree.useSelection', { count: picked.size })}</button>
    </div>
  </Dialog>
}

function RouteResult({ result, catalog, game }: { result: BuildRouteResult; catalog: Catalog; game: Game }) {
  const { t, locale, personaLabel, recipeKind } = useI18n()
  const entities = new Map(catalog.entities.map(entity => [entity.name, entity]))
  const nodes = new Map(result.nodes.map(node => [node.id, node]))
  const label = (name: string) => personaLabel(entities.get(name) ?? { name })
  const occurrence = (id: number) => t('buildRoute.occurrence', { id, name: label(nodes.get(id)!.persona) })
  return <section className="build-route-result" aria-label={t('buildRoute.result')}
    data-build-route-status={result.status}>
    <h3 className="build-route-status" role="status">{t(statusKeys[result.status])}</h3>
    {result.reason && <p>{t(reasonKeys[result.reason])}</p>}
    <p><strong>{t('buildRoute.achieved')}</strong> {result.achieved.length ? result.achieved.join(', ') : t('buildRoute.none')}</p>
    {!!result.unmet.length && <>
      <strong>{t('buildRoute.unmet')}</strong>
      <ul>{result.unmet.map(item => <li key={item.skill}><strong>{item.skill}</strong>: {t(reasonKeys[item.reason])}</li>)}</ul>
    </>}
    {result.nodes.length > 0 && <p className="muted">{t('buildRoute.summary', { operations: result.operations, missing: result.missing.length })}</p>}
    <p className="muted">{t(result.selection === 'randomized_eligibility' ? game.id === 'p3-fes' || game.id === 'p3p' ? 'buildRoute.randomizedEdition' : 'buildRoute.randomized' : 'buildRoute.eligible')}</p>
    <p className="muted">{t('buildRoute.basis')}</p>
    {!!result.nodes.length && <>
      <h3 className="subhead">{t('buildRoute.steps')}</h3>
      <ol className="build-route-steps" aria-label={t('buildRoute.steps')}>
        {result.nodes.map(node => {
          const entity = entities.get(node.persona)!
          const training = node.native.filter(item => item.learned_at > 0 && !node.initial_skills.includes(item.skill)).sort((a, b) => a.learned_at - b.learned_at)
          const starting = node.initial_skills
          const proof = node.capacity_evidence
          return <li className="build-route-step" key={node.id} data-build-route-node={node.id}>
            <header><span className="muted">#{node.id}</span><strong>{label(node.persona)}</strong>
              <span className="muted">{t('common.level', { level: node.level })}</span>
            </header>
            <strong>{t(originKeys[node.origin])}{node.recipe && ' · ' + recipeKind(node.recipe.kind)}</strong>
            {node.origin === 'acquire' && (entity.area || entity.floor || entity.condition) &&
              <p className="muted build-route-raw">{[entity.area, entity.floor, entity.condition].filter(Boolean).join(' · ')}</p>}
            {node.origin !== 'fusion' && <p className="muted">{t('buildRoute.startingSkills')}: {starting.length ? starting.join(', ') : t('buildRoute.none')}</p>}
            {!!node.ingredients.length && <div>
              <strong>{t('buildRoute.ingredients')}</strong>
              <ul>{node.ingredients.map(id => <li key={id}>{occurrence(id)} · {t('common.level', { level: nodes.get(id)!.level })}</li>)}</ul>
            </div>}
            {!!node.transfers.length && <div>
              <strong>{t('buildRoute.transfers')}</strong>
              <ul>{node.transfers.map((transfer, i) => <li key={transfer.skill + '/' + transfer.from_id + '/' + i}>
                {t('buildRoute.transferFrom', { skill: transfer.skill, donor: occurrence(transfer.from_id) })}
              </li>)}</ul>
            </div>}
            {node.recipe?.condition && <p className="muted build-route-raw">{node.recipe.condition}</p>}
            {!!training.length && <div>
              <strong>{t('buildRoute.training')}</strong>
              <ul>{training.map((item, i) => <li key={item.skill + '/' + i}>{t('buildRoute.learnAt', { skill: item.skill, level: item.learned_at })}</li>)}</ul>
            </div>}
            {proof && <details>
              <summary>{t('buildRoute.capacitySlots', { used: node.transfers.length, capacity: node.capacity })}</summary>
              <p>{t(capacityKeys[proof.basis])}</p>
              <p>{t('buildRoute.capacityCounts', {
                occupied: proof.input_occupied_count, counted: proof.counted_skills, innate: proof.result_innate_count,
              })}</p>
              {proof.conservative && <p>{t('buildRoute.limitCapacity')}</p>}
            </details>}
            <details open={result.final_id === node.id ? true : undefined}>
              <summary>{t('buildRoute.retainedSkills', { count: node.skills.length })}</summary>
              {node.origin === 'fusion' && <p>{t('buildRoute.startingSkills')}: {starting.length ? starting.join(', ') : t('buildRoute.none')}</p>}
              <p>{node.skills.length ? node.skills.join(', ') : t('buildRoute.none')}</p>
            </details>
          </li>
        })}
      </ol>
    </>}
    {locale !== 'en' && result.nodes.some(node => node.recipe?.condition ||
      node.origin === 'acquire' && (entities.get(node.persona)?.area || entities.get(node.persona)?.condition)) &&
      <p className="muted">{t('common.sourceFallback')}</p>}
    <details className="build-route-caveats" open={result.status !== 'found' ? true : undefined}>
      <summary>{t('buildRoute.scope')}</summary>
      {!!result.assumptions.length && <ul>{result.assumptions.map(code => <li key={code}>{t(assumptionKeys[code])}</li>)}</ul>}
      {!!result.limitations.length && <ul>{result.limitations.map(code => <li key={code}>{t(limitationKeys[code])}</li>)}</ul>}
      {!!result.sources.length && <>
        <strong>{t('buildRoute.sources')}</strong>
        <ul className="build-route-sources">{result.sources.map(source => <li key={source.url}>
          <a href={source.url} target="_blank" rel="noreferrer">{source.label} <ExternalLink size={14} /></a>
        </li>)}</ul>
      </>}
    </details>
    <button className="text-button" onClick={() => navigate('tree', result.target, game.id)}>
      <GitFork size={16} />{t('buildRoute.personaOnlyTree')}
    </button>
    <p className="muted">{t('buildRoute.personaOnlyHint')}</p>
  </section>
}

type RouteState =
  | { key: string; kind: 'loading' | 'cancelled' }
  | { key: string; kind: 'result'; result: BuildRouteResult }
  | { key: string; kind: 'error'; error: MessageRef }

export function BuildRoute({ game, catalog, target, wanted, owned, ready }: {
  game: Game; catalog: Catalog; target: Entity; wanted: string[]; owned: string[]; ready: boolean
}) {
  const { t } = useI18n()
  const [mode, setMode] = useState<PlanMode>('progression')
  const [selection, setSelection] = useState<string[]>()
  const [inventory, setInventory] = useState(false)
  const [state, setState] = useState<RouteState>()
  const active = useRef<{ key: string; controller: AbortController } | undefined>(undefined)
  const available = useMemo(() => [...new Set(selection ?? owned)].sort(), [selection, owned])
  const key = JSON.stringify([game.id, target.name, wanted, available, mode])
  const visible = state?.key === key ? state : undefined
  const busy = visible?.kind === 'loading'

  // On any committed edit, permanently discard the previous result, even if
  // the user later restores exactly the same selection. Abort before paint so
  // no old loading state can be resurrected on A -> B -> A.
  const previousKey = useRef(key)
  useLayoutEffect(() => {
    if (previousKey.current !== key) {
      previousKey.current = key
      active.current?.controller.abort()
      active.current = undefined
      setState(undefined)
    }
  }, [key])
  useEffect(() => () => {
    active.current?.controller.abort()
    active.current = undefined
  }, [])

  async function search() {
    if (!ready || !wanted.length || wanted.length > 8) return
    active.current?.controller.abort()
    const request = { key, controller: new AbortController() }
    active.current = request
    setState({ key, kind: 'loading' })
    const body: BuildRouteRequest = { target: target.name, wanted: [...wanted], owned: available, mode }
    try {
      const result = await api<BuildRouteResult>('/games/' + game.id + '/optimize-build', 'POST', body, undefined, request.controller.signal)
      if (active.current !== request || request.controller.signal.aborted) return
      if (!isDisplayableRoute(result, body, catalog)) throw new ApiError(502, 'Build route could not be verified.')
      setState({ key, kind: 'result', result })
    } catch (error) {
      if (active.current === request && !request.controller.signal.aborted) setState({ key, kind: 'error', error: message(error) })
    } finally {
      if (active.current === request) active.current = undefined
    }
  }

  function cancel() {
    active.current?.controller.abort()
    active.current = undefined
    setState({ key, kind: 'cancelled' })
  }

  return <section className="build-route" aria-label={t('buildRoute.title')}>
    <h2 className="subhead">{t('buildRoute.title')}</h2>
    <p className="muted">{t('buildRoute.hint')}</p>
    <div className="build-route-controls">
      <label>{t('buildRoute.policy')}
        <select value={mode} onChange={event => setMode(event.target.value as PlanMode)}>
          <option value="progression">{t('tree.progression')}</option>
          <option value="classic">{t('tree.classic')}</option>
        </select>
      </label>
      <p className="muted">{t(mode === 'progression' ? 'buildRoute.progressionHint' : 'buildRoute.classicHint')}</p>
      <div className="build-route-actions">
        <button className="button" onClick={() => setInventory(true)}>{t('common.countAvailable', { count: available.length })}</button>
        {selection !== undefined && <button className="text-button" onClick={() => setSelection(undefined)}>{t('buildRoute.useCollection')}</button>}
      </div>
      <div className="build-route-actions">
        <button className="button primary" disabled={!ready || busy} onClick={() => void search()}>
          <Waypoints size={17} />{t(busy ? 'buildRoute.searching' : 'buildRoute.action')}
        </button>
        {busy && <button className="button" onClick={cancel}>{t('common.cancel')}</button>}
      </div>
      {!ready && <p className="muted">{t('buildRoute.chooseSkills')}</p>}
    </div>
    {busy && <p role="status">{t('buildRoute.searching')}</p>}
    {visible?.kind === 'cancelled' && <p role="status">{t('buildRoute.cancelled')}</p>}
    {visible?.kind === 'error' && <Issue>{t(visible.error)} <button className="text-button" onClick={() => void search()}>{t('common.retry')}</button></Issue>}
    {visible?.kind === 'result' && <RouteResult key={key} result={visible.result} catalog={catalog} game={game} />}
    {inventory && <BuildInventory entities={catalog.entities} values={available} onClose={() => setInventory(false)}
      onApply={values => { setInventory(false); setSelection(values) }} />}
  </section>
}

