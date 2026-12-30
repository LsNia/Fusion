import { useDeferredValue, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { BookOpen, Search, Sparkles, Target } from 'lucide-react'
import {
  api, ApiError, message, normalize, type Catalog, type Entity, type SummoningGoal, type SummoningPlan,
  type SummoningRequirements, type TarotMethod,
} from './api'
import type { PageData } from './Compendium'
import { Choice, Issue, Portrait } from './ui'
import { DataSources } from './Provenance'
import { navigate } from './navigation'
import { useI18n, type MessageKey, type MessageRef } from './i18n'

const statusKeys: Record<SummoningPlan['status'], MessageKey> = {
  card_requirements_met: 'p2.cardRequirementsMet', missing_cards: 'p2.missingCards',
  not_applicable: 'p2.notApplicable', unverified: 'p2.unverified',
}
const text = (value: unknown): value is string => typeof value === 'string' && !!value.trim()
const optionalText = (value: unknown): value is string | null => value === null || text(value)
const integer = (value: unknown, min = 0, max = 999): value is number =>
  typeof value === 'number' && Number.isInteger(value) && value >= min && value <= max
const countValue = (value: string) => value === '' ? 0 : /^\d{1,3}$/.test(value) ? Number(value) : undefined

// The API is the authority for source-backed requirements. Reject malformed or
// stale responses rather than displaying zero-cost or invented alternatives.
function validRequirements(result: SummoningRequirements, target: Entity, catalog: Catalog) {
  if (!result || result.target !== target.name || !Array.isArray(result.methods) || !result.methods.length) return false
  let tarotCount = 0
  for (const method of result.methods) {
    if (!method || !catalog.sources.some(source => source.id === method.source_id)) return false
    switch (method.kind) {
      case 'tarot':
        if (++tarotCount > 1 || method.arcana !== target.arcana || !integer(method.count, 1) ||
            !optionalText(method.material_card) || !optionalText(method.condition)) return false
        break
      case 'mutation':
        if (!text(method.from) || method.from === target.name || !catalog.entities.some(entity => entity.name === method.from) ||
            !optionalText(method.condition)) return false
        break
      case 'story': case 'unknown':
        if (!text(method.condition)) return false
        break
      default: return false
    }
  }
  return true
}

function validPlan(result: SummoningPlan, request: SummoningGoal, requirements: SummoningRequirements,
  target: Entity, catalog: Catalog) {
  if (!validRequirements(result, target, catalog) || result.target !== request.target ||
      result.basis !== 'card_requirements_only' ||
      JSON.stringify(result.methods) !== JSON.stringify(requirements.methods)) return false
  const method = requirements.methods.find((item): item is TarotMethod => item.kind === 'tarot')
  if (!method) return result.arcana === null && result.required_tarot === null &&
    result.direct_tarot_used === null && result.free_tarot_used === null && result.missing_tarot === null &&
    result.material_required === null && result.material_present === null &&
    result.status === (requirements.methods.some(item => item.kind === 'unknown') ? 'unverified' : 'not_applicable')
  if (result.arcana !== method.arcana || result.required_tarot !== method.count ||
      !integer(result.direct_tarot_used) || !integer(result.free_tarot_used) || !integer(result.missing_tarot) ||
      result.direct_tarot_used !== Math.min(method.count, request.tarot_count) ||
      result.free_tarot_used !== (method.arcana === 'Fool' ? 0 : Math.min(request.free_count, method.count - result.direct_tarot_used)) ||
      result.direct_tarot_used + result.free_tarot_used + result.missing_tarot !== method.count ||
      result.material_required !== method.material_card ||
      result.material_present !== (method.material_card === null ? null : request.material_cards.includes(method.material_card))) return false
  return result.status === (result.missing_tarot > 0 || result.material_present === false ? 'missing_cards' : 'card_requirements_met')
}

type RequirementState = { key: string; kind: 'loading' } |
  { key: string; kind: 'result'; value: SummoningRequirements } | { key: string; kind: 'error'; error: MessageRef }
type PlanState = { kind: 'loading'; key: string } |
  { kind: 'result'; key: string; value: SummoningPlan } | { kind: 'error'; key: string; error: MessageRef }

function PlanResult({ result }: { result: SummoningPlan }) {
  const { t, arcana } = useI18n()
  return <section className="summon-result" data-summoning-status={result.status} aria-label={t('p2.cardCheckResult')}>
    <h3 role="status">{t(statusKeys[result.status])}</h3>
    {result.required_tarot !== null && <dl className="summon-counts">
      <div><dt>{t('p2.requiredTarot')}</dt><dd>{result.required_tarot} · {arcana(result.arcana!)}</dd></div>
      <div><dt>{t('p2.directUsed')}</dt><dd>{result.direct_tarot_used}</dd></div>
      <div><dt>{t('p2.freeUsed')}</dt><dd>{result.free_tarot_used}</dd></div>
      <div><dt>{t('p2.missingTarot')}</dt><dd>{result.missing_tarot}</dd></div>
    </dl>}
    {result.material_required && <p>{t(result.material_present ? 'p2.materialPresent' : 'p2.materialMissing', { name: result.material_required })}</p>}
    <p className="muted">{t('p2.cardOnlyHint')}</p>
  </section>
}

export function SummoningPlanner({ game, catalog, selected, lookup, toggle }: PageData) {
  const { locale, t, arcana, personaLabel } = useI18n()
  const [query, setQuery] = useState('')
  const [arcanaFilter, setArcanaFilter] = useState('')
  const [arcanas, setArcanas] = useState<Record<string, string>>({})
  const [free, setFree] = useState('')
  const [materials, setMaterials] = useState<string[]>([])
  const [requirements, setRequirements] = useState<RequirementState>()
  const [plan, setPlan] = useState<PlanState>()
  const [retry, setRetry] = useState(0)
  const [sources, setSources] = useState(false)
  const activePlan = useRef<AbortController | undefined>(undefined)
  const path = '/games/' + game.id
  const targetKey = JSON.stringify([game.id, selected.name])
  const activeRequirements = requirements?.key === targetKey ? requirements : undefined
  const detail = activeRequirements?.kind === 'result' ? activeRequirements.value : undefined
  const method = detail?.methods.find((item): item is TarotMethod => item.kind === 'tarot')
  const direct = method ? arcanas[method.arcana] ?? '' : ''
  const values = { tarot_count: countValue(direct), free_count: countValue(method ? free : '') }
  const planKey = JSON.stringify([targetKey, direct, method ? free : '', method?.material_card && materials.includes(method.material_card)])
  const currentPlan = plan?.key === planKey ? plan : undefined
  const busy = currentPlan?.kind === 'loading'
  const catalogArcanas = useMemo(() => [...new Set(catalog.entities.map(entity => entity.arcana))].sort(), [catalog])
  const byName = useMemo(() => new Map(catalog.entities.map(entity => [entity.name, entity])), [catalog])
  const search = normalize(useDeferredValue(query))
  const targets = catalog.entities.filter(entity => (!arcanaFilter || entity.arcana === arcanaFilter) &&
    normalize([entity.name, entity.name_ja ?? '', arcana(entity.arcana)].join(' ')).includes(search))

  function clearPlan() {
    activePlan.current?.abort()
    activePlan.current = undefined
    setPlan(undefined)
  }
  // Clear a previous target completely, including A -> B -> A.
  useLayoutEffect(() => {
    clearPlan()
    setSources(false)
    setRequirements(undefined)
  }, [targetKey])
  useEffect(() => {
    const controller = new AbortController()
    setRequirements({ key: targetKey, kind: 'loading' })
    api<SummoningRequirements>(path + '/summoning?target=' + encodeURIComponent(selected.name), 'GET', undefined, undefined, controller.signal)
      .then(result => {
        if (controller.signal.aborted) return
        if (!validRequirements(result, selected, catalog)) throw new ApiError(502, 'Invalid summoning data.')
        setRequirements({ key: targetKey, kind: 'result', value: result })
      })
      .catch(error => {
        if (!controller.signal.aborted) setRequirements({ key: targetKey, kind: 'error', error: message(error) })
      })
    return () => controller.abort()
  }, [targetKey, retry, catalog, path])
  useEffect(() => () => activePlan.current?.abort(), [])

  async function checkCards() {
    if (!detail || values.tarot_count === undefined || values.free_count === undefined) return
    activePlan.current?.abort()
    const controller = new AbortController()
    activePlan.current = controller
    const request: SummoningGoal = {
      target: selected.name, tarot_count: values.tarot_count, free_count: values.free_count,
      material_cards: method?.material_card && materials.includes(method.material_card) ? [method.material_card] : [],
    }
    setPlan({ key: planKey, kind: 'loading' })
    try {
      const result = await api<SummoningPlan>(path + '/summoning-plan', 'POST', request, undefined, controller.signal)
      if (activePlan.current !== controller || controller.signal.aborted) return
      if (!validPlan(result, request, detail, selected, catalog)) throw new ApiError(502, 'Invalid summoning data.')
      setPlan({ key: planKey, kind: 'result', value: result })
    } catch (error) {
      if (activePlan.current === controller && !controller.signal.aborted) setPlan({ key: planKey, kind: 'error', error: message(error) })
    } finally {
      if (activePlan.current === controller) activePlan.current = undefined
    }
  }

  return <section className="tool-page summon-planner" aria-label={t('p2.summonTitle')}>
    <div className="tool-head">
      <h1 className="display">{t('p2.summonTitle')}</h1>
      <p className="muted">{t('p2.cardOnlyHint')}</p>
    </div>
    <div className="work-columns">
      <section>
        <h2 className="subhead">{t('p2.chooseTarget')}</h2>
        <div className="skill-search">
          <label className="search"><Search size={17} /><input type="search" value={query} onChange={event => setQuery(event.target.value)}
            aria-label={t('catalog.search')} placeholder={t('catalog.searchPlaceholder')} /></label>
          <Choice label={t('catalog.arcana')} value={arcanaFilter} onChange={setArcanaFilter}>
            <option value="">{t('catalog.allArcana')}</option>
            {catalogArcanas.map(value => <option key={value} value={value}>{arcana(value)}</option>)}
          </Choice>
        </div>
        <div className="summon-targets" aria-label={t('p2.chooseTarget')}>
          {targets.map(entity => <button key={entity.name} className="summon-target" aria-current={entity.name === selected.name ? 'true' : undefined}
            onClick={() => navigate('summon', entity.name, game.id)}>
            <Portrait entity={entity} /><strong>{personaLabel(entity)} <small>{t('common.levelArcana', { level: entity.level, arcana: arcana(entity.arcana) })}</small></strong>
          </button>)}
          {!targets.length && <p className="muted">{t('p2.noTargets')}</p>}
        </div>
      </section>
      <section>
        <h2 className="subhead">{t('p2.methods')}</h2>
        <button className="identity" onClick={() => navigate('compendium', selected.name, game.id)}>
          <Portrait entity={selected} /><strong>{personaLabel(selected)}<small>{t('common.levelArcana', { level: selected.level, arcana: arcana(selected.arcana) })}</small></strong>
        </button>
        <button className="button" aria-pressed={!!lookup('goal', selected.name)} onClick={() => toggle('goal', selected.name)}>
          <Target size={17} />{t(lookup('goal', selected.name) ? 'tree.removeGoal' : 'tree.setGoal')}
        </button>
        {activeRequirements?.kind === 'error'
          ? <Issue>{t(activeRequirements.error)} <button className="text-button" onClick={() => setRetry(value => value + 1)}>{t('common.retry')}</button></Issue>
          : !detail ? <p role="status">{t('p2.loadingRequirements')}</p> : <>
            <div className="summon-methods">
              {detail.methods.map((item, i) => <article className="summon-route" data-summoning-method={item.kind} key={i}>
                <h3>{t(item.kind === 'tarot' ? 'p2.methodTarot' : item.kind === 'story' ? 'p2.methodStory' : item.kind === 'mutation' ? 'p2.methodMutation' : 'p2.methodUnknown')}</h3>
                {item.kind === 'tarot' && <>
                  <p>{t('p2.tarotRequirement', { count: item.count, arcana: arcana(item.arcana) })}</p>
                  {item.material_card && <p>{t('p2.materialCard', { name: item.material_card })}</p>}
                </>}
                {item.kind === 'mutation' && <p>{t('p2.mutationFrom', { name: personaLabel(byName.get(item.from)!) })}
                  {' '}<button className="text-button" onClick={() => navigate('compendium', item.from, game.id)}>{t('tree.openEntry')}</button></p>}
                {item.condition && <p className="summon-raw">{item.condition}</p>}
              </article>)}
            </div>
            {locale !== 'en' && detail.methods.some(item => item.condition || item.kind === 'tarot' && item.material_card) &&
              <p className="muted">{t('common.sourceFallback')}</p>}
            <button className="text-button" onClick={() => setSources(true)}><BookOpen size={16} />{t('catalog.dataSources')}</button>
            <form className="form summon-holdings" onSubmit={event => { event.preventDefault(); void checkCards() }}>
              {method && <>
                <h3 className="subhead">{t('p2.holdings')}</h3>
                <label>{t('p2.directCards', { arcana: arcana(method.arcana) })}
                  <input type="number" min={0} max={999} step={1} placeholder="0" value={direct}
                    onChange={event => { clearPlan(); setArcanas(old => ({ ...old, [method.arcana]: event.target.value })) }} />
                </label>
                <label>{t('p2.freeCards')}
                  <input type="number" min={0} max={999} step={1} placeholder="0" value={free}
                    onChange={event => { clearPlan(); setFree(event.target.value) }} />
                </label>
                <p className="muted">{t(method.arcana === 'Fool' ? 'p2.foolNoFree' : 'p2.freeConversion')}</p>
                {method.material_card && <label className="check-label">
                  <input type="checkbox" checked={materials.includes(method.material_card)} onChange={event => {
                    clearPlan()
                    const card = method.material_card!
                    setMaterials(old => event.target.checked ? [...new Set([...old, card])] : old.filter(value => value !== card))
                  }} />{t('p2.materialHeld', { name: method.material_card })}
                </label>}
              </>}
              <button className="button primary" disabled={busy || values.tarot_count === undefined || values.free_count === undefined}>
                <Sparkles size={17} />{t(busy ? 'p2.checkingCards' : 'p2.checkCards')}
              </button>
              {busy && <button className="button" type="button" onClick={clearPlan}>{t('common.cancel')}</button>}
            </form>
            {currentPlan?.kind === 'error' && <Issue>{t(currentPlan.error)} <button className="text-button" onClick={() => void checkCards()}>{t('common.retry')}</button></Issue>}
            {currentPlan?.kind === 'result' && <PlanResult result={currentPlan.value} />}
          </>}
      </section>
    </div>
    {sources && detail && <DataSources game={game} catalog={catalog} sourceIds={[selected.source_id, ...detail.methods.map(item => item.source_id)]}
      onClose={() => setSources(false)} />}
  </section>
}
