import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { ArrowRight, BookOpen, Plus, Target, X } from 'lucide-react'
import {
  api, ApiError, message, validStrikersRecipe, type Catalog, type StrikersRecipe, type StrikersRecipes,
  type StrikersFuseRequest, type StrikersFuseResult, type StrikersLevelStatus,
} from './api'
import type { PageData } from './Compendium'
import { Issue, PersonaChoice, Portrait } from './ui'
import { DataSources } from './Provenance'
import { navigate } from './navigation'
import { useI18n, type MessageKey, type MessageRef } from './i18n'
import { StrikersCascade } from './StrikersCascade'

type LoadState<T> = { key: string; kind: 'loading' } | { key: string; kind: 'result'; value: T } |
  { key: string; kind: 'error'; error: MessageRef }
const levelKeys: Record<StrikersLevelStatus, MessageKey> = {
  met: 'p5s.levelsMet', missing: 'p5s.levelsMissing', unknown: 'p5s.levelsUnknown',
}
const int = (value: unknown, min: number, max: number): value is number =>
  typeof value === 'number' && Number.isInteger(value) && value >= min && value <= max
const sameNames = (a: string[], b: string[]) =>
  a.length === b.length && JSON.stringify([...a].sort()) === JSON.stringify([...b].sort())

function validReverse(value: StrikersRecipes, target: string, catalog: Catalog) {
  return !!value && value.target === target && value.basis === 'verified_fixed_recipes' &&
    Array.isArray(value.recipes) && value.recipes.every(recipe => validStrikersRecipe(recipe, catalog) && recipe.result === target)
}
function validDirect(value: StrikersFuseResult, request: StrikersFuseRequest, catalog: Catalog) {
  if (!value || value.basis !== 'verified_fixed_recipes' || !Array.isArray(value.recipes) ||
      value.status !== (value.recipes.length ? 'matches' : 'no_verified_recipe')) return false
  const reported = new Map(request.ingredients.map((name, i) => [name, request.current_levels?.[i] ?? null]))
  return value.recipes.every(match => {
    if (!match || !validStrikersRecipe(match.recipe, catalog) ||
        request.target && match.recipe.result !== request.target ||
        !sameNames(match.recipe.ingredients.map(ingredient => ingredient.name), request.ingredients) ||
        !Array.isArray(match.checks) || match.checks.length !== match.recipe.ingredients.length) return false
    const checksValid = match.checks.every((check, i) => {
      const ingredient = match.recipe.ingredients[i], current = reported.get(ingredient.name)
      return !!check && check.name === ingredient.name && check.min_level === ingredient.min_level &&
        check.current_level === current &&
        check.missing_levels === (current === null ? null : Math.max(0, ingredient.min_level - current!))
    })
    const expected = match.checks.some(check => (check.missing_levels ?? 0) > 0) ? 'missing'
      : match.checks.some(check => check.current_level === null) ? 'unknown' : 'met'
    return checksValid && match.level_status === expected
  })
}
function parseLevel(value: string, minimum: number): number | null | undefined {
  if (value === '') return null
  return /^\d{1,2}$/.test(value) && int(Number(value), minimum, 99) ? Number(value) : undefined
}

export function StrikersFusion({ game, catalog, selected, lookup, toggle, owned }: PageData & { owned: string[] }) {
  const { t, locale, personaLabel } = useI18n()
  const [names, setNames] = useState(['', ''])
  const [levels, setLevels] = useState(['', ''])
  const [target, setTarget] = useState('')
  const [reverse, setReverse] = useState<LoadState<StrikersRecipes>>()
  const [direct, setDirect] = useState<LoadState<StrikersFuseResult>>()
  const [retry, setRetry] = useState(0)
  const [sourceIds, setSourceIds] = useState<string[]>()
  const activeFuse = useRef<AbortController | undefined>(undefined)
  const byName = useMemo(() => new Map(catalog.entities.map(entity => [entity.name, entity])), [catalog])
  const label = (name: string) => personaLabel(byName.get(name) ?? { name })
  const path = '/games/' + game.id
  const key = JSON.stringify([game.id, names, levels, target])
  const selectedKey = JSON.stringify([game.id, selected.name])
  const currentReverse = reverse?.key === selectedKey ? reverse : undefined
  const currentDirect = direct?.key === key ? direct : undefined
  const busy = currentDirect?.kind === 'loading'
  const reportedLevels = names.map((name, i) => parseLevel(levels[i] ?? '', byName.get(name)?.level ?? 1))
  const distinct = new Set(names).size === names.length
  const valid = names.every(name => byName.has(name)) && distinct && reportedLevels.every(level => level !== undefined)

  function clearDirect() {
    activeFuse.current?.abort()
    activeFuse.current = undefined
    setDirect(undefined)
  }
  function updatePair(next: string[], nextLevels: string[], nextTarget = target) {
    clearDirect()
    setNames(next)
    setLevels(nextLevels)
    setTarget(nextTarget)
  }
  useLayoutEffect(() => {
    setReverse(undefined)
    setSourceIds(undefined)
  }, [selectedKey])
  useEffect(() => {
    const controller = new AbortController()
    setReverse({ key: selectedKey, kind: 'loading' })
    api<StrikersRecipes>(path + '/strikers-recipes?target=' + encodeURIComponent(selected.name), 'GET', undefined, undefined, controller.signal)
      .then(result => {
        if (controller.signal.aborted) return
        if (!validReverse(result, selected.name, catalog)) throw new ApiError(502, 'Invalid Strikers fusion data.')
        setReverse({ key: selectedKey, kind: 'result', value: result })
      })
      .catch(error => {
        if (!controller.signal.aborted) setReverse({ key: selectedKey, kind: 'error', error: message(error) })
      })
    return () => controller.abort()
  }, [selectedKey, path, catalog, retry])
  useEffect(() => () => activeFuse.current?.abort(), [])

  async function calculate() {
    if (!valid) return
    activeFuse.current?.abort()
    const controller = new AbortController()
    activeFuse.current = controller
    const request: StrikersFuseRequest = {
      ingredients: [...names], current_levels: reportedLevels as (number | null)[],
      ...(target ? { target } : {}),
    }
    setDirect({ key, kind: 'loading' })
    try {
      const result = await api<StrikersFuseResult>(path + '/strikers-fuse', 'POST', request, undefined, controller.signal)
      if (activeFuse.current !== controller || controller.signal.aborted) return
      if (!validDirect(result, request, catalog)) throw new ApiError(502, 'Invalid Strikers fusion data.')
      setDirect({ key, kind: 'result', value: result })
    } catch (error) {
      if (activeFuse.current === controller && !controller.signal.aborted) setDirect({ key, kind: 'error', error: message(error) })
    } finally { if (activeFuse.current === controller) activeFuse.current = undefined }
  }
  function useRecipe(recipe: StrikersRecipe) {
    updatePair(recipe.ingredients.map(ingredient => ingredient.name), recipe.ingredients.map(() => ''), recipe.result)
  }

  return <section className="tool-page strikers-fusion" aria-label={t('p5s.fusionTitle')}>
    <div className="tool-head">
      <h1 className="display">{t('p5s.fusionTitle')}</h1>
      <p className="muted">{t('p5s.fusionScope')}</p>
    </div>
    <div className="work-columns">
      <section>
        <h2 className="subhead">{t('fusion.ingredients')}</h2>
        <form className="form" onSubmit={event => { event.preventDefault(); void calculate() }}>
          {names.map((name, i) => {
            const entity = byName.get(name)
            return <div className="strikers-material" key={i}>
              <div className="ingredient">
                {entity ? <Portrait entity={entity} /> : <span className="number">{i + 1}</span>}
                <PersonaChoice empty entities={catalog.entities} name={name} label={t('fusion.ingredient', { number: i + 1 })}
                  onChange={value => updatePair(names.map((old,j) => i === j ? value : old), levels.map((old,j) => i === j ? '' : old))} />
                {names.length > 2 && <button type="button" className="square" aria-label={t('fusion.removeIngredient', { number: i + 1 })}
                  onClick={() => updatePair(names.filter((_,j) => i !== j), levels.filter((_,j) => i !== j))}><X size={17} /></button>}
              </div>
              {entity && <label>{t('p5s.currentLevel', { name: label(entity.name) })}
                <input type="number" step={1} min={entity.level} max={99} placeholder={t('p5s.levelUnreported')} value={levels[i] ?? ''}
                  onChange={event => updatePair(names, levels.map((old,j) => i === j ? event.target.value : old))} />
              </label>}
            </div>
          })}
          {names.length < 5 && <button className="text-button" type="button" onClick={() => updatePair([...names,''],[...levels,''])}><Plus size={16} />{t('fusion.addIngredient')}</button>}
          {!distinct && names.every(Boolean) && <p className="muted">{t('p5s.distinctIngredients')}</p>}
          <label>{t('p5s.optionalTarget')}
            <select value={target} onChange={event => updatePair(names,levels,event.target.value)}>
              <option value="">{t('p5s.anyTarget')}</option>
              {catalog.entities.map(entity => <option key={entity.name} value={entity.name}>{label(entity.name)}</option>)}
            </select>
          </label>
          <p className="muted">{t('p5s.levelInputHint')}</p>
          <button className="button primary" disabled={!valid || busy}>{t(busy ? 'fusion.calculating' : 'p5s.findMatches')} <ArrowRight size={17} /></button>
          {busy && <button className="button" type="button" onClick={clearDirect}>{t('common.cancel')}</button>}
        </form>
        {currentDirect?.kind === 'error' && <Issue>{t(currentDirect.error)} <button className="text-button" onClick={() => void calculate()}>{t('common.retry')}</button></Issue>}
        {currentDirect?.kind === 'result' && <section className="strikers-results" data-strikers-status={currentDirect.value.status} aria-label={t('p5s.matchResults')}>
          <h3 className="subhead" role="status">{t(currentDirect.value.status === 'matches' ? 'p5s.matchCount' : 'p5s.noVerifiedRecipe', { count: currentDirect.value.recipes.length })}</h3>
          {currentDirect.value.recipes.map((match, i) => <article className="strikers-match" data-strikers-level-status={match.level_status} key={i}>
            <button type="button" className="identity" onClick={() => navigate('compendium', match.recipe.result, game.id)}>
              <Portrait entity={byName.get(match.recipe.result)!} /><strong>{label(match.recipe.result)}</strong>
            </button>
            <strong>{t(levelKeys[match.level_status])}</strong>
            <ul className="strikers-checks">
              {match.checks.map((check,j) => <li key={j}>
                <span>{label(check.name)} · {t('p5s.requiredLevel', { level: check.min_level })}</span>
                <small>{check.current_level === null ? t('p5s.levelUnreported') : t('p5s.reportedLevel', { level: check.current_level })}
                  {check.missing_levels !== null && check.missing_levels > 0 ? ' · ' + t('p5s.trainMore', { count: check.missing_levels }) : ''}</small>
              </li>)}
            </ul>
            {match.recipe.condition && <p className="summon-raw">{match.recipe.condition}</p>}
            <button className="text-button" onClick={() => setSourceIds([match.recipe.source_id])}><BookOpen size={16} />{t('catalog.dataSources')}</button>
          </article>)}
          <p className="muted">{t('p5s.fusionScope')}</p>
        </section>}
      </section>
      <section>
        <h2 className="subhead">{t('p5s.recipesForTarget')}</h2>
        <PersonaChoice entities={catalog.entities} name={selected.name} onChange={name => navigate('fusion',name,game.id)} label={t('fusion.recipeTarget')} />
        <button className="button mt-3" aria-pressed={!!lookup('goal',selected.name)} onClick={() => toggle('goal',selected.name)}>
          <Target size={17} />{t(lookup('goal',selected.name) ? 'tree.removeGoal' : 'tree.setGoal')}
        </button>
        {currentReverse?.kind === 'error'
          ? <Issue>{t(currentReverse.error)} <button className="text-button" onClick={() => setRetry(n => n+1)}>{t('common.retry')}</button></Issue>
          : !currentReverse || currentReverse.kind === 'loading' ? <p role="status">{t('fusion.findingRecipes')}</p>
          : !currentReverse.value.recipes.length ? <p className="muted">{t('p5s.noVerifiedRecipe')}</p>
          : <>
            <p className="muted my-3">{t('p5s.useRecipeHint')}</p>
            <div className="strikers-recipe-list">
              {currentReverse.value.recipes.map((recipe,i) => <button type="button" className="strikers-recipe" data-strikers-recipe key={i} onClick={() => useRecipe(recipe)}>
                <ul>{recipe.ingredients.map((ingredient,j) => <li key={j}>{label(ingredient.name)} · {t('p5s.requiredLevel', { level:ingredient.min_level })}</li>)}</ul>
                {recipe.condition && <small>{recipe.condition}</small>}
              </button>)}
            </div>
            <button className="text-button" onClick={() => setSourceIds(currentReverse.value.recipes.map(recipe => recipe.source_id))}><BookOpen size={16} />{t('catalog.dataSources')}</button>
          </>}
      </section>
    </div>
    <StrikersCascade game={game} catalog={catalog} target={selected} owned={owned} />
    {locale !== 'en' && <p className="muted">{t('common.sourceFallback')}</p>}
    {sourceIds && <DataSources game={game} catalog={catalog} sourceIds={sourceIds} onClose={() => setSourceIds(undefined)} />}
  </section>
}
