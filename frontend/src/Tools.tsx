import { useDeferredValue, useEffect, useMemo, useState } from 'react'
import { ArrowRight, Check, ChevronRight, GitFork, Info, Plus, Search, X } from 'lucide-react'
import { api, editionAssumptions, fusionCapabilities, hasPagedRecipes, message, normalize, recipePageFrom, recipePath, supportsCurrentTripleLevels, type Entity, type Entry, type Recipe, type RecipePage, type Save, type Skill } from './api'
import { Affinities, SkillInfo, Stats, type PageData } from './Compendium'
import { Choice, ElementIcon, Issue, PersonaChoice, Portrait, RecipePager } from './ui'
import { navigate } from './navigation'
import { useI18n, type MessageRef } from './i18n'
import { BuildRoute } from './BuildRoute'

function useTargetData<T>(path: string) {
  const { t } = useI18n()
  const [data, setData] = useState<{ path: string; value: T }>()
  const [error, setError] = useState<{ path: string; message: MessageRef }>()
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    let current = true
    setError(undefined)
    api<T>(path).then(value => { if (current) setData({ path, value }) })
      .catch(e => { if (current) setError({ path, message: message(e) }) })
    return () => { current = false }
  }, [path, attempt])
  const retry = () => setAttempt(n => n + 1)
  return {
    data: data?.path === path ? data.value : undefined,
    retry,
    problem: error?.path === path ? <Issue>{t(error.message)} <button type="button" className="text-button" onClick={retry}>{t('common.retry')}</button></Issue> : null,
  }
}

function Identity({ entity }: { entity: Entity }) {
  const { t, personaLabel, arcana } = useI18n()
  return <button className="identity" onClick={() => navigate('compendium', entity.name)}>
    <Portrait entity={entity} /><strong>{personaLabel(entity)}<small>{t('common.levelArcana', { level: entity.level, arcana: arcana(entity.arcana) })}</small></strong><ChevronRight size={17} />
  </button>
}

export function Calculator({ game, catalog, metadata, selected }: PageData) {
  const { locale, t, personaLabel, recipeKind } = useI18n()
  const [names, setNames] = useState(['', ''])
  const [level, setLevel] = useState('')
  const [currentLevels, setCurrentLevels] = useState(['', ''])
  const [chosenKind, setChosenKind] = useState<Recipe['kind']>()
  const [offset, setOffset] = useState(0)
  const [result, setResult] = useState<Recipe>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<MessageRef>()
  const [query, setQuery] = useState('')
  const byName = useMemo(() => new Map(catalog.entities.map(e => [e.name, e])), [catalog])
  const label = (name: string) => personaLabel(byName.get(name) ?? { name })
  const entities = names.map(name => byName.get(name))
  const base = metadata.features.treasures && entities.length === 2 && entities.some(e => e?.treasure) ? entities.find(e => e && !e.treasure) : undefined
  const path = '/games/' + game.id
  const paged = hasPagedRecipes(game.id)
  const currentTripleLevels = supportsCurrentTripleLevels(game.id)
  const currentLevelsEnabled = currentTripleLevels && names.length === 3 && chosenKind !== 'special' && entities.every(Boolean)
  const { data: rawRecipes, problem, retry } = useTargetData<Recipe[] | RecipePage>(recipePath(game.id, selected.name, offset))
  const page = rawRecipes === undefined ? undefined : recipePageFrom(game.id, rawRecipes, offset)
  const recipes = page?.recipes
  const recipeProblem = problem ?? (rawRecipes !== undefined && !page
    ? <Issue>{t('error.serverUnavailable')} <button type="button" className="text-button" onClick={retry}>{t('common.retry')}</button></Issue> : null)
  const text = normalize(useDeferredValue(query))
  const available = recipes?.filter(r => {
    const canonical = normalize([r.kind, ...r.ingredients].join(' '))
    const localized = normalize([recipeKind(r.kind), ...r.ingredients.map(label)].join(' '))
    return canonical.includes(text) || localized.includes(text)
  })
  const assumptions = editionAssumptions(game.id)
  const sourceFallback = locale !== 'en' && (
    !!result?.condition || !!available?.some(r => r.condition) ||
    (page?.total === 0 && !!(selected.condition || selected.area))
  )
  function update(next: string[], kind?: Recipe['kind']) {
    setNames(next)
    setChosenKind(kind)
    setCurrentLevels(next.map(() => ''))
    setLevel('')
    setResult(undefined)
    setError(undefined)
  }
  async function calculate() {
    setBusy(true)
    setResult(undefined)
    setError(undefined)
    try {
      const input = { ingredients: names, level: base && level ? Number(level) : undefined,
        current_levels: currentLevelsEnabled && currentLevels.some(Boolean)
          ? entities.map((entity, i) => currentLevels[i] ? Number(currentLevels[i]) : entity!.level) : undefined,
      }
      setResult(await api<Recipe>(path + '/fuse', 'POST', input))
    } catch (e) { setError(message(e)) } finally { setBusy(false) }
  }
  return <section className="tool-page">
    <div className="tool-head">
      <h1 className="display">{t('fusion.calculator')}</h1>
      <p className="muted">{game.title}{assumptions && ' · ' + t(assumptions)}</p>
      {game.id === 'smt3' && <p className="muted">{t(metadata.smt3_advanced==='stateful_v1'?'smt3.baseScope':'common.smt3Scope')}</p>}
      {currentTripleLevels && <p className="muted">{t('fusion.goldenBaseLevels')}</p>}
      {sourceFallback && <p className="muted">{t('common.sourceFallback')}</p>}
    </div>
    <div className="work-columns">
      <section>
        <h2 className="subhead">{t('fusion.ingredients')}</h2>
        <form onSubmit={event => { event.preventDefault(); void calculate() }}>
          <fieldset disabled={busy} className="form">
            {entities.map((entity, i) => <div key={i} className="ingredient">
              {entity ? <Portrait entity={entity} /> : <span className="number">{i + 1}</span>}
              <PersonaChoice empty label={t('fusion.ingredient', { number: i + 1 })} entities={catalog.entities} name={names[i]}
                onChange={name => update(names.map((value, j) => i === j ? name : value))} />
              {names.length > 2 && <button className="square" type="button" aria-label={t('fusion.removeIngredient', { number: i + 1 })}
                onClick={() => update(names.filter((_, j) => i !== j))}><X size={17} /></button>}
            </div>)}
            {names.length < (metadata.max_ingredients ?? fusionCapabilities(game.id)?.maxIngredients ?? 6) && <button className="text-button" type="button" onClick={() => update([...names, ''])}><Plus size={16} /> {t('fusion.addIngredient')}</button>}
            {base && <label>{t('fusion.currentLevel', { name: personaLabel(base) })}
              <input type="number" value={level} min={base.level} max={99} placeholder={String(base.level)} onChange={e => {
                setLevel(e.target.value); setResult(undefined); setError(undefined)
              }} />
            </label>}
            {currentLevelsEnabled && <div className="current-level-fields">
              <p className="muted">{t('fusion.goldenCurrentLevels')}</p>
              {entities.map((entity, i) => entity && <label key={i}>{t('fusion.currentLevel', { name: personaLabel(entity) })}
                <input type="number" step={1} min={entity.level} max={99} placeholder={String(entity.level)} value={currentLevels[i] ?? ''}
                  onChange={event => {
                    setCurrentLevels(old => old.map((value, j) => i === j ? event.target.value : value))
                    setError(undefined); setResult(undefined)
                  }} />
              </label>)}
            </div>}
            <Issue>{error && t(error)}</Issue>
            <button disabled={names.includes('')} className="button primary">{t(busy ? 'fusion.calculating' : 'fusion.calculate')} <ArrowRight size={17} /></button>
          </fieldset>
        </form>
        {result && <div className="outcome" aria-live="polite">
          <h2 className="subhead capitalize">{t('fusion.resultHeading', { kind: recipeKind(result.kind) })}</h2>
          <Identity entity={byName.get(result.result)!} />
          {result.condition && <p className="muted">{result.condition}</p>}
          <button className="text-button" onClick={() => navigate('tree', result.result)}><GitFork size={16} /> {t('fusion.openTree')}</button>
        </div>}
      </section>
      <section className="recipes">
        <h2 className="subhead">{t('fusion.recipesFor')}</h2>
        <PersonaChoice label={t('fusion.recipeTarget')} entities={catalog.entities} name={selected.name} onChange={name => navigate('fusion', name)} />
        <p className="muted my-3">{t('fusion.selectRecipe')}</p>
        {recipeProblem ?? (!page ? <p role="status">{t('fusion.findingRecipes')}</p> : page.total === 0 ?
          <p>{t('fusion.noBaseRecipes')} {selected.condition || selected.area}</p> : <>
            <label className="search"><Search size={16} /><input type="search" aria-label={t('fusion.filterRecipes')} placeholder={t('fusion.filterPlaceholder')} value={query} onChange={e => setQuery(e.target.value)} /></label>
            {paged && <RecipePager page={page} onChange={setOffset} />}
            <div className="recipe-list">
              {!available?.length && <p className="muted py-4">{t(paged ? 'fusion.noPageMatches' : 'fusion.noMatchingRecipes')}</p>}
              {available?.map(recipe => <button key={recipe.ingredients.join('|')} disabled={busy} onClick={() => {
                update(recipe.ingredients, recipe.kind)
                document.querySelector('.tool-head')?.scrollIntoView({ block: 'nearest' })
              }}>
                <span><strong>{recipe.ingredients.map(label).join(' + ')}</strong><small>{recipeKind(recipe.kind)}{recipe.condition && ' · ' + recipe.condition}</small></span><ChevronRight size={17} />
              </button>)}
            </div>
          </>)}
      </section>
    </div>
  </section>
}

function Loadout({ names, skills, show, remove }: {
  names: string[]; skills: Map<string, Skill>; show: (skill: Skill) => void; remove?: (name: string) => void
}) {
  const { t } = useI18n()
  return <div className="loadout">
    {names.map(name => {
      const skill = skills.get(name)
      return skill && <div key={name}>
        <button type="button" onClick={() => show(skill)}><ElementIcon element={skill.element} />{name} <Info size={15} /></button>
        {remove && <button type="button" className="square" aria-label={t('common.remove', { name })} onClick={() => remove(name)}><X size={16} /></button>}
      </div>
    })}
    {!names.length && <p className="muted my-4">{t('build.start')}</p>}
  </div>
}

export function BuildPlanner({ catalog, metadata, game, selected, save, saved, records, library }: PageData & {
  save: Save; saved?: Entry; records: Entry[]; library: () => void
}) {
  const { locale, t, personaLabel, school: schoolLabel } = useI18n()
  const [chosen, setChosen] = useState(saved?.payload.skills ?? Object.keys(selected.skills).filter(name => selected.skills[name] === 0))
  const [editedTitle, setTitle] = useState<string | undefined>(saved?.title || undefined)
  const title = editedTitle ?? t('build.defaultName', { name: personaLabel(selected) })
  const [search, setSearch] = useState('')
  const [school, setSchool] = useState('')
  const [compare, setCompare] = useState('')
  const [error, setError] = useState<MessageRef>()
  const [busy, setBusy] = useState(false)
  const [info, setInfo] = useState<Skill>()
  const { data: allowed, problem } = useTargetData<string[]>('/games/' + game.id + '/allowed-skills?target=' + encodeURIComponent(selected.name))
  const skills = useMemo(() => new Map(catalog.skills.map(skill => [skill.name, skill])), [catalog])
  const options = useMemo(() => allowed?.map(n => skills.get(n)).filter((s): s is Skill => !!s)
    .sort((a, b) => Number(b.name in selected.skills) - Number(a.name in selected.skills)), [allowed, skills, selected])
  const availableSchools = new Set(options?.map(skill => skill.element))
  const ordinary = metadata.inheritance_scope === 'ordinary_native_donor'
  const schools = ordinary ? metadata.skill_elements.filter(value => availableSchools.has(value)) : Array.from(availableSchools).sort()
  const query = normalize(useDeferredValue(search))
  const filtered = options?.filter(s => (!school || s.element === school) && normalize(s.name + ' ' + s.effect).includes(query))
  const owned = useMemo(() => records.filter(record => record.kind === 'owned').map(record => record.entity), [records])
  const builds = records.filter(record => record.kind === 'build')
  const comparison = builds.find(entry => String(entry.id) === compare)
  const other = catalog.entities.find(entity => entity.name === comparison?.entity)
  const remove = (name: string) => setChosen(previous => previous.filter(n => n !== name))

  return <section className="tool-page">
    <div className="tool-head">
      <h1 className="display">{t('build.planner')}</h1>
      <PersonaChoice name={selected.name} onChange={name => navigate('build', name)} entities={catalog.entities} />
      <button className="button" onClick={library}>{t('library.savedBuilds')}</button>
    </div>
    <div className="work-columns planner">
      <section>
        <h2 className="subhead">{t('build.slots', { count: chosen.length })}</h2>
        <Loadout names={chosen} skills={skills} show={setInfo} remove={remove} />
        <form className="form" onSubmit={async event => {
          event.preventDefault()
          setBusy(true)
          setError(undefined)
          try { await save('build', { skills: chosen }, title.trim()) } catch (e) { setError(message(e)) } finally { setBusy(false) }
        }}>
          <label>{t('build.name')}<input required value={title} onChange={e => setTitle(e.target.value)} maxLength={100} /></label>
          <Issue>{error && t(error)}</Issue>
          <button className="button primary" disabled={!title.trim() || !chosen.length || busy || !allowed}>
            {t(busy ? 'account.saving' : saved ? 'build.update' : 'build.save')}
          </button>
        </form>
        <BuildRoute game={game} catalog={catalog} target={selected} wanted={chosen} owned={owned}
          ready={!!allowed && chosen.length > 0 && chosen.every(name => allowed.includes(name))} />
        <Identity entity={selected} />
        <Stats entity={selected} />
        <Affinities entity={selected} metadata={metadata} game={game.id} legend={false} />
      </section>
      <section>
        <h2 className="subhead">{t('build.availableSkills')}</h2>
        <p className="muted mb-4">{t('build.inheritanceHint', { name: !ordinary && selected.inherits ? schoolLabel(selected.inherits) : personaLabel(selected) })}</p>
        <p className="muted mb-4">{t(game.id === 'p3-fes' ? 'build.fesInheritanceScope' : game.id === 'p3p' ? 'build.portableInheritanceScope' : game.id === 'p3' ? 'build.originalP3InheritanceScope' : game.id === 'p4' ? 'build.originalP4InheritanceScope' : game.id === 'p4g' ? 'build.goldenInheritanceScope' : ordinary ? 'build.ordinaryInheritanceScope' : 'build.inheritanceScope')}</p>
        {locale !== 'en' && <p className="muted">{t('common.sourceFallback')}</p>}
        <div className="skill-search">
          <label className="search"><Search size={16} /><input type="search" aria-label={t('build.searchSkills')} value={search} onChange={e => setSearch(e.target.value)} placeholder={t('build.searchPlaceholder')} /></label>
          <Choice label={t('build.skillType')} value={school} onChange={setSchool}>
            <option value="">{t('build.allTypes')}</option>
            {schools.map(value => <option key={value} value={value}>{schoolLabel(value)}</option>)}
          </Choice>
        </div>
        {problem ?? (!allowed ? <p role="status">{t('build.checkingInheritance')}</p> : <div className="skill-list">
          {!filtered?.length && <p className="muted py-4">{t('build.noMatchingSkills')}</p>}
          {filtered?.map(skill => {
            const active = chosen.includes(skill.name)
            return <div key={skill.name}>
              <button className="choose-skill" aria-pressed={active} disabled={!active && chosen.length >= 8}
                onClick={() => active ? remove(skill.name) : setChosen(previous => [...previous, skill.name])}>
                <ElementIcon element={skill.element} />
                <span>{skill.name}<small>{t(skill.name in selected.skills ? 'build.native' : 'build.inherited')}{skill.cost && ' · ' + skill.cost}</small></span>
                {active ? <Check size={17} /> : <Plus size={17} />}
              </button>
              <button className="square" title={t('build.skillDetails')} aria-label={t('common.about', { name: skill.name })} onClick={() => setInfo(skill)}><Info size={16} /></button>
            </div>
          })}
        </div>)}
        {builds.length > 0 && <div className="compare">
          <h2 className="subhead">{t('build.compare')}</h2>
          <Choice label={t('build.compare')} value={compare} onChange={setCompare}>
            <option value="">{t('build.selectSaved')}</option>
            {builds.map(entry => <option key={entry.id} value={entry.id}>{entry.title} · {personaLabel(catalog.entities.find(entity => entity.name === entry.entity) ?? { name: entry.entity })}</option>)}
          </Choice>
          {comparison && other && <>
            <Identity entity={other} />
            <Loadout names={comparison.payload.skills ?? []} skills={skills} show={setInfo} />
            <Stats entity={other} />
            <Affinities entity={other} metadata={metadata} game={game.id} legend={false} />
          </>}
        </div>}
      </section>
    </div>
    {info && <SkillInfo skill={info} source={catalog.sources.find(source => source.id === info.source_id)} close={() => setInfo(undefined)} />}
  </section>
}
