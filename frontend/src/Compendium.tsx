import { useDeferredValue, useEffect, useLayoutEffect, useMemo, useRef, useState, type CSSProperties } from 'react'
import { ArrowDownWideNarrow, ArrowLeft, BookOpen, Check, ChevronRight, CircleCheck, CirclePlus, GitFork, Heart, Info, Layers, ListFilter, Pin, Search, SlidersHorizontal, Sparkles, Swords, X } from 'lucide-react'
import { motion } from 'framer-motion'
import { byLevel, isSpellCardEdition, isStrikersEdition, isTarotEdition, isResistantAffinity, isWeakAffinity, normalize, type AffinityResponse, type Catalog, type EditionMetadata, type Entity, type Game, type Skill, type Source, type Toggle } from './api'
import { Choice, Dialog, ElementIcon, Portrait, type Lookup } from './ui'
import { navigate } from './navigation'
import { DataSources, SourceEntry } from './Provenance'
import { useI18n, type MessageKey } from './i18n'
import { P2DetailFields } from './P2Details'
import { P1Affinities, P1DetailFields } from './P1Details'

export type PageData = {
  game: Game; catalog: Catalog; metadata: EditionMetadata; selected: Entity; lookup: Lookup; toggle: Toggle
}

export function Compendium(props: PageData & { collection?: boolean; detail?: boolean }) {
  const { catalog, metadata, selected, lookup, toggle, collection = false, detail = false } = props
  const elements = metadata.affinity_elements
  const tarot = isTarotEdition(props.game.id)
  const spellCards = isSpellCardEdition(props.game.id)
  const strikers = isStrikersEdition(props.game.id)
  const { t, persona, personaLabel, arcana: arcanaLabel, element: elementLabel } = useI18n()
  const [query, setQuery] = useState('')
  const [arcana, setArcana] = useState('')
  const [sort, setSort] = useState('low')
  const [filter, setFilter] = useState('')
  const [element, setElement] = useState('')
  const [advanced, setAdvanced] = useState(false)
  const [weak, setWeak] = useState('')
  const [minimum, setMinimum] = useState('')
  const [maximum, setMaximum] = useState('')
  const search = useRef<HTMLInputElement>(null)
  const rows = useRef<HTMLDivElement>(null)
  const arcanas = useMemo(() => Array.from(new Set(catalog.entities.map(e => e.arcana))).sort(), [catalog])
  const text = useDeferredValue(normalize(query))
  const results = useMemo(() => {
    const filtered = catalog.entities.filter(e => {
      if (text && !normalize([e.name, e.name_ja, e.arcana, arcanaLabel(e.arcana), metadata.features.traits ? e.trait : '', ...Object.keys(e.skills)].join(' ')).includes(text)) return false
      if (arcana && e.arcana !== arcana) return false
      if (minimum && e.level < Number(minimum) || maximum && e.level > Number(maximum)) return false
      if (element && !isResistantAffinity(metadata.affinity_codes[e.elems[elements.indexOf(element)]])) return false
      if (weak && !isWeakAffinity(metadata.affinity_codes[e.elems[elements.indexOf(weak)]])) return false
      switch (filter) {
        case 'owned': return lookup('owned', e.name)
        case 'missing': return !lookup('owned', e.name)
        case 'favorite': return lookup('favorite', e.name)
        case 'dlc': return e.dlc
        case 'treasure': return metadata.features.treasures && e.treasure
        case 'special': return e.special
        default: return true
      }
    })
    return filtered.sort((a, b) => {
      if (sort === 'high') return b.level - a.level || byLevel(a, b)
      if (sort === 'name') return a.name.localeCompare(b.name, 'en')
      if (sort === 'arcana') return a.arcana.localeCompare(b.arcana, 'en') || byLevel(a, b)
      return byLevel(a, b)
    })
  }, [text, arcana, element, weak, filter, minimum, maximum, sort, catalog, lookup, arcanaLabel, metadata, elements])

  const reset = () => {
    setQuery(''); setArcana(''); setFilter(''); setElement(''); setWeak(''); setMinimum(''); setMaximum('')
  }
  useEffect(() => {
    const shortcut = (event: KeyboardEvent) => {
      if (event.key === '/' && !event.ctrlKey && !event.metaKey && !document.querySelector('dialog[open]') &&
        !(event.target instanceof HTMLInputElement) && search.current?.offsetWidth) {
        event.preventDefault()
        search.current.focus()
      }
    }
    window.addEventListener('keydown', shortcut)
    return () => window.removeEventListener('keydown', shortcut)
  }, [])
  useEffect(() => {
    if (rows.current) rows.current.scrollTop = 0
  }, [text, arcana, filter, minimum, maximum, sort, element, weak])
  const obtained = catalog.entities.filter(e => lookup('owned', e.name)).length
  const percentage = (100 * obtained / catalog.entities.length).toFixed(1)
  const activeFilters = [filter, element, weak, minimum, maximum].filter(Boolean).length
  const levelParts = t('common.level', { level: '{level}' }).split('{level}')
  return <div className={collection ? 'collection' : 'compendium' + (detail ? ' show-detail' : '')}>
    <section className="index" aria-label={t('catalog.index')}>
      <div className="index-top">
        <div className="index-heading">
          <h1 className="display">{t(collection ? 'nav.collection' : 'catalog.indexHeading')}</h1>
          <span className="count" aria-live="polite">{collection ? t(tarot ? 'p2.ownedCount' : 'common.countOwned', { owned: obtained, total: catalog.entities.length }) : t(tarot ? 'p2.referenceCount' : 'common.countPersonas', { count: results.length })}</span>
        </div>
        {collection && <div className="completion">
          <progress value={obtained} max={catalog.entities.length} aria-label={t('catalog.progress')} />
          <b>{t('common.percent', { value: percentage })}</b>
        </div>}
        {collection && tarot && <p className="muted" style={{ gridColumn: '1/-1' }}>{t('p2.collectionHint')}</p>}
        {collection && spellCards && <p className="muted" style={{ gridColumn: '1/-1' }}>{t('p1.collectionHint')}</p>}
        {collection && strikers && <p className="muted" style={{ gridColumn: '1/-1' }}>{t('p5s.collectionHint')}</p>}
        {collection && (props.game.id === 'p4' || props.game.id === 'p4g') && <p className="muted" style={{ gridColumn: '1/-1' }}>{t('catalog.goldenPlanningInventory')}</p>}
        <div className="search-bar">
          <label className="search">
            <Search size={19} />
            <input ref={search} type="search" aria-label={t('catalog.search')} value={query} placeholder={t('catalog.searchPlaceholder')}
              onChange={event => setQuery(event.target.value)} />
            {!query && <kbd>/</kbd>}
          </label>
          <button type="button" className={'square filter-button' + (activeFilters || advanced ? ' active' : '')}
            title={t('catalog.moreFilters')} aria-label={t('catalog.moreFilters')} aria-expanded={advanced} onClick={() => setAdvanced(!advanced)}>
            <SlidersHorizontal size={19} />{activeFilters > 0 && <span>{activeFilters}</span>}
          </button>
        </div>
        <div className="sort-bar">
          <Choice label={t('catalog.arcana')} icon={<Layers size={15} />} value={arcana} onChange={setArcana}>
            <option value="">{t('catalog.allArcana')}</option>
            {arcanas.map(a => <option key={a} value={a}>{arcanaLabel(a)}</option>)}
          </Choice>
          <Choice label={t('catalog.sortBy')} icon={<ArrowDownWideNarrow size={16} />} value={sort} onChange={setSort}>
            <option value="low">{t('catalog.levelAscending')}</option><option value="high">{t('catalog.levelDescending')}</option>
            <option value="name">{t('catalog.nameAZ')}</option><option value="arcana">{t('catalog.arcana')}</option>
          </Choice>
        </div>
        {(collection || advanced) && <div className="filter-extra">
          <Choice label={t('catalog.collectionStatus')} icon={<ListFilter size={16} />} value={filter} onChange={setFilter}>
            <option value="">{t('catalog.allPersonas')}</option><option value="owned">{t('common.owned')}</option><option value="missing">{t('common.missing')}</option>
            <option value="favorite">{t('library.favorites')}</option>{!tarot && !spellCards && !strikers && <option value="special">{t('catalog.specialFusion')}</option>}
            {metadata.features.treasures && <option value="treasure">{t('catalog.treasureDemons')}</option>}{!tarot && !spellCards && !strikers && <option value="dlc">{t('catalog.dlcOnly')}</option>}
          </Choice>
        </div>}
        {advanced && <div className="advanced">
          <label>{t('catalog.minLevel')}<input type="number" value={minimum} placeholder="1" min={1} max={props.game.id==='smt4a'?120:99} onChange={e => setMinimum(e.target.value)} /></label>
          <label>{t('catalog.maxLevel')}<input type="number" value={maximum} placeholder={props.game.id==="smt4a"?"120":"99"} min={1} max={props.game.id==="smt4a"?120:99} onChange={e => setMaximum(e.target.value)} /></label>
          <Choice label={t('catalog.resistanceOrBetter')} value={element} onChange={setElement}>
            <option value="">{t('catalog.resistsOrBetter')}</option>{elements.map(e => <option key={e} value={e}>{spellCards && e === 'curse' ? t('p1.curseSchool') : spellCards && e === 'earth' ? t('p1.earthSchool') : elementLabel(e)}</option>)}
          </Choice>
          <Choice label={t('catalog.weakness')} value={weak} onChange={setWeak}>
            <option value="">{t('catalog.weakness')}</option>{elements.map(e => <option key={e} value={e}>{spellCards && e === 'curse' ? t('p1.curseSchool') : spellCards && e === 'earth' ? t('p1.earthSchool') : elementLabel(e)}</option>)}
          </Choice>
          <button className="text-button" onClick={reset}><X size={15} /> {t('catalog.clearFilters')}</button>
        </div>}
      </div>
      <div className="index-rows" ref={rows}>
        {results.map(entity => {
          const owned = !!lookup('owned', entity.name)
          const chosen = !collection && selected.name === entity.name
          return <div key={entity.name} className={'persona-row' + (chosen ? ' chosen' : '')}>
            <button type="button" className="view" aria-label={t('common.view', { name: personaLabel(entity) })} title={personaLabel(entity)} aria-current={chosen ? 'true' : undefined}
              onClick={() => navigate('compendium', entity.name)}>
              <Portrait entity={entity} />
              <span className="row-name"><strong>{persona(entity)}</strong><span>{arcanaLabel(entity.arcana)}</span></span>
              {lookup('favorite', entity.name) && <Heart size={14} fill="currentColor" aria-label={t('catalog.favorite')} />}
              <span className="row-level">{levelParts[0]}<b>{entity.level}</b>{levelParts[1]}</span>
            </button>
            <button className={'square owned' + (owned ? ' marked' : '')} onClick={() => toggle('owned', entity.name)}
              aria-label={t('catalog.ownedName', { name: personaLabel(entity) })} aria-pressed={owned} title={t(owned ? 'catalog.removeCollection' : 'catalog.markOwned')}>
              {owned ? <CircleCheck size={19} /> : <CirclePlus size={19} />}
            </button>
          </div>
        })}
        {!results.length && <div className="empty">
          <p>{t('catalog.noMatches')}</p>
          <button className="button" onClick={reset}>{t('catalog.clearFilters')}</button>
        </div>}
      </div>
    </section>
    {!collection && <Dossier {...props} key={selected.name} />}
  </div>
}

const responseKeys: Record<AffinityResponse, MessageKey> = {
  neutral: 'affinity.neutral', neutral_50: 'affinity.neutral50', weak: 'affinity.weak', resist: 'affinity.resist', null: 'affinity.null', repel: 'affinity.repel', drain: 'affinity.drain',
  weak_200: 'affinity.weak', weak_150: 'affinity.weak', neutral_100: 'affinity.neutral',
  resist_75: 'affinity.resist', resist_50: 'affinity.resist', resist_25: 'affinity.resist',
  repel_50: 'affinity.repel', repel_100: 'affinity.repel', drain_100: 'affinity.drain',
  weak_300:'affinity.weak', weak_175:'affinity.weak', weak_125:'affinity.weak', repel_200:'affinity.repel', drain_50:'affinity.drain',
}
const p2Coefficients: Partial<Record<AffinityResponse, number>> = {
  weak_300: 300, weak_200: 200, weak_175: 175, weak_150: 150, weak_125: 125, neutral_100: 100, resist_75: 75, resist_50: 50, resist_25: 25,
  repel_50: 50, repel_100: 100, repel_200: 200, drain_50: 50, drain_100: 100,
}
export function Affinities({ entity, metadata, game, legend = true }: { entity: Entity; metadata: EditionMetadata; game: string; legend?: boolean }) {
  const elements = metadata.affinity_elements
  const [expanded, setExpanded] = useState(false)
  const { locale, t, element } = useI18n()
  const p2Labels = (kind: AffinityResponse) => {
    const response = t(responseKeys[kind] ?? 'common.unknown')
    const coefficient = p2Coefficients[kind]
    const abbreviated = kind.startsWith('resist_') ? t('affinity.resistCompact') : response
    return coefficient === undefined ? { full: response, visible: response }
      : { full: t('p2.affinityCoefficient', { response, value: coefficient }),
          visible: t('p2.affinityCoefficientShort', { response: abbreviated, value: coefficient }) }
  }
  const grid = useRef<HTMLDListElement>(null)
  // Calculate a stable column floor from every possible localized label, not
  // just the current Persona's affinities. Keep the complete words and let
  // the grid choose how many columns fit, including in the Build planner.
  useLayoutEffect(() => {
    const node = grid.current
    if (!node) return
    let disposed = false
    function measure() {
      if (disposed || !node) return
      const heading = node.querySelector('dt')
      const response = node.querySelector('.match:not([data-response="neutral_50"]) dd')
      if (!heading || !response) return
      const probe = document.createElement('div')
      probe.lang = locale
      probe.setAttribute('aria-hidden', 'true')
      Object.assign(probe.style, {
        position: 'fixed', visibility: 'hidden', pointerEvents: 'none', left: '0', top: '0',
        display: 'grid', gridTemplateColumns: 'min-content', width: 'min-content',
        minWidth: '0', maxWidth: 'none', margin: '0', padding: '0', border: '0',
      })
      const addLabels = (sample: Element, labels: string[]) => {
        const style = getComputedStyle(sample)
        for (const text of labels) {
          const label = document.createElement('span')
          label.textContent = text
          Object.assign(label.style, {
            whiteSpace: 'normal', overflowWrap: 'normal', wordBreak: 'normal', hyphens: 'none',
            fontFamily: style.fontFamily, fontSize: style.fontSize, fontStyle: style.fontStyle, fontWeight: style.fontWeight,
            fontStretch: style.fontStretch, letterSpacing: style.letterSpacing, wordSpacing: style.wordSpacing,
            textTransform: style.textTransform, fontKerning: style.fontKerning,
            margin: '0', padding: '0', border: '0',
          })
          probe.appendChild(label)
        }
      }
      addLabels(heading, elements.map(element))
      addLabels(response, [...new Set(Object.values(metadata.affinity_codes))].map(kind =>
        (isTarotEdition(game) || isStrikersEdition(game)) ? p2Labels(kind).visible :
          kind === 'neutral' ? '—' : kind === 'neutral_50' ? t('affinity.neutral50Short') : kind === 'resist' ? t('affinity.resistCompact') : t(responseKeys[kind])))
      document.body.appendChild(probe)
      const width = Math.ceil(probe.getBoundingClientRect().width + 6)
      probe.remove()
      node.style.setProperty('--affinity-min', width + 'px')
    }
    measure()
    void document.fonts.ready.then(measure)
    document.fonts.addEventListener('loadingdone', measure)
    return () => {
      disposed = true
      document.fonts.removeEventListener('loadingdone', measure)
    }
  }, [elements, metadata, locale, t, element])
  return <section className="affinities">
    <div className="section-heading">
      <h2>{t('catalog.affinities')}</h2>
      {legend && <button className="text-button" aria-expanded={expanded} onClick={() => setExpanded(!expanded)}><Info size={15} /> {t('catalog.legend')}</button>}
    </div>
    <dl ref={grid} style={{ '--affinity-columns': elements.length, '--affinity-compact': Math.min(5, Math.ceil(elements.length / 2)) } as CSSProperties}>
      {elements.map((e, i) => {
        const kind = metadata.affinity_codes[entity.elems[i]]
        const label = t(responseKeys[kind] ?? 'common.unknown')
        const compact = kind === 'resist' ? t('affinity.resistCompact') : label
        const tarotLabels = isTarotEdition(game) || isStrikersEdition(game) ? p2Labels(kind) : undefined
        return <div key={e} className={'match match-' + entity.elems[i]} data-element={e} data-response={kind}>
          <dt><ElementIcon element={e} size={22} />{element(e)}</dt>
          {tarotLabels
            ? <dd title={tarotLabels.full}><span aria-hidden="true">{tarotLabels.visible}</span><span className="sr-only">{tarotLabels.full}</span></dd>
            : <dd title={label}>{compact !== label ? <><span aria-hidden="true">{compact}</span><span className="sr-only">{label}</span></> : kind === 'neutral' ? '—' : kind === 'neutral_50' ? t('affinity.neutral50Short') : label}</dd>}
        </div>
      })}</dl>
    {expanded && <p className="muted mt-3">{t(isTarotEdition(game) || isStrikersEdition(game) ? 'p2.affinityLegend' : 'catalog.affinityLegend')}{Object.values(metadata.affinity_codes).includes('neutral_50') && ' ' + t(game === 'p4' ? 'catalog.originalP4AffinityNeutral50' : 'catalog.affinityNeutral50')}</p>}
  </section>
}

export function Stats({ entity }: { entity: Entity }) {
  const { t } = useI18n()
  const smt4=entity.smt4a??entity.smt4, smt5=entity.smt5v??entity.smt5
  const maximum = smt4||smt5?Math.max(5,Math.ceil(Math.max(...entity.stats)/10)*10):Math.min(99, Math.max(5, Math.ceil(Math.max(...entity.stats) / 5) * 5))
  return <section className="stats">
    <div className="section-heading"><h2>{t('catalog.baseStats')}</h2><span className="muted">{t('catalog.scale', { max: maximum })}</span></div>
    {(entity.smt3||smt4||smt5) && <p className="muted">HP {(entity.smt3||smt4||smt5)?.hp} · MP {(entity.smt3||smt4||smt5)?.mp}</p>}
    <dl>{(smt5 ? ['Strength','Vitality','Magic','Agility','Luck'] as const : smt4 ? ['Strength','Dexterity','Magic','Agility','Luck'] as const : entity.smt3 ? ['Strength','Magic','Vitality','Agility','Luck'] as const : entity.p2 || entity.p1 ? ['Strength', 'Vitality', 'Dexterity', 'Agility', 'Luck'] as const
      : ['Strength', 'Magic', 'Endurance', 'Agility', 'Luck'] as const).map((name, i) =>
      <div key={name}><dt>{t(`stat.${name}`)}</dt><dd>{entity.stats[i]}</dd><span aria-hidden="true" className="bar">
        <span style={{ width: entity.stats[i] * 100 / maximum + '%' }} />
      </span></div>)}</dl>
  </section>
}

export function SkillInfo({ skill, source, close, spellCardEdition = false, comboReference = false }: { skill: Skill; source?: Source; close: () => void; spellCardEdition?: boolean; comboReference?: boolean }) {
  const { locale, t, school } = useI18n()
  return <Dialog title={skill.name} onClose={close}>
    <p className="flex items-center gap-2 capitalize mb-3">
      <ElementIcon element={skill.element} /> {spellCardEdition && skill.element === 'curse' ? t('p1.curseSchool') : spellCardEdition && skill.element === 'earth' ? t('p1.earthSchool') : school(skill.element)}
      {comboReference ? <span className="muted">{t('p5s.comboReference')}</span> : spellCardEdition ? <span className="muted">{t('p1.spVariesByPersona')}</span> : skill.cost && <span className="muted">{skill.cost}</span>}
    </p>
    {locale !== 'en' && <p className="muted mb-2">{t('common.sourceFallback')}</p>}
    {comboReference && <p className="muted mb-2">{t('p5s.comboScope')}</p>}
    <p>{skill.effect}</p>
    {skill.unique && <p className="mt-4 muted">{t('catalog.exclusiveSkill', { name: skill.unique })}</p>}
    {source && <><h3 className="provenance-group">{t('source.skillSource')}</h3><SourceEntry source={source} /></>}
  </Dialog>
}

// Keep the edition typography, but fit its longest naturally unbreakable
// segment into the actual poster text column. The browser's min-content
// measurement respects the font, language, case and genuine line breaks.
function PosterTitle({ name, size, lang, locale }: { name: string; size: string; lang: string; locale: string }) {
  const ref = useRef<HTMLHeadingElement>(null)
  useLayoutEffect(() => {
    const title = ref.current
    const column = title?.parentElement
    const poster = column?.parentElement
    if (!title || !column || !poster) return
    let disposed = false

    function fit() {
      if (disposed || !title || !column || column.clientWidth === 0) return
      title.style.fontSize = ''
      const style = getComputedStyle(title)
      const desired = Number.parseFloat(style.fontSize)
      const available = column.clientWidth - Number.parseFloat(style.paddingLeft) - Number.parseFloat(style.paddingRight) - 4
      if (!(desired > 0) || !(available > 0)) return

      const probe = document.createElement('span')
      probe.lang = lang
      probe.setAttribute('aria-hidden', 'true')
      probe.textContent = name
      Object.assign(probe.style, {
        position: 'fixed', visibility: 'hidden', pointerEvents: 'none', left: '0', top: '0',
        display: 'block', width: 'min-content', maxWidth: 'none', minWidth: '0', margin: '0', padding: '0', border: '0',
        whiteSpace: 'normal', overflowWrap: 'normal', wordBreak: 'normal', hyphens: 'none',
        fontFamily: style.fontFamily, fontSize: style.fontSize, fontStyle: style.fontStyle, fontWeight: style.fontWeight,
        fontStretch: style.fontStretch, fontKerning: style.fontKerning, fontFeatureSettings: style.fontFeatureSettings,
        fontVariationSettings: style.fontVariationSettings, fontVariantLigatures: style.fontVariantLigatures,
        letterSpacing: style.letterSpacing, wordSpacing: style.wordSpacing, textTransform: style.textTransform,
      })
      document.body.appendChild(probe)
      const unbreakable = probe.getBoundingClientRect().width
      probe.remove()
      if (unbreakable > available) {
        title.style.fontSize = Math.max(1, Math.floor(desired * available / unbreakable * 10) / 10) + 'px'
      }
    }

    fit()
    // Width changes only; a fitted heading can change height without needing
    // another measurement. Hidden mobile dossiers refit when opened.
    let widthKey = column.clientWidth + '/' + poster.clientWidth
    const observer = new ResizeObserver(() => {
      const next = column.clientWidth + '/' + poster.clientWidth
      if (next !== widthKey) { widthKey = next; fit() }
    })
    observer.observe(column)
    observer.observe(poster)
    const app = title.closest('.app')
    const themeObserver = new MutationObserver(fit)
    if (app) themeObserver.observe(app, { attributes: true, attributeFilter: ['data-theme'] })
    void document.fonts.ready.then(fit)
    document.fonts.addEventListener('loadingdone', fit)
    return () => {
      disposed = true
      observer.disconnect()
      themeObserver.disconnect()
      document.fonts.removeEventListener('loadingdone', fit)
      title.style.fontSize = ''
    }
  }, [name, size, lang, locale])
  return <h1 ref={ref} className={size} lang={lang}>{name}</h1>
}

function Dossier({ selected: entity, catalog, metadata, toggle, lookup, game }: PageData) {
  const { locale, t, persona, personaLabel, arcana, school, sourceStatus } = useI18n()
  const [info, setInfo] = useState<Skill>()
  const [comboReference, setComboReference] = useState(false)
  const [sources, setSources] = useState(false)
  const primarySource = catalog.sources.find(source => source.id === entity.source_id)
  const favorite = !!lookup('favorite', entity.name)
  const pinned = !!lookup('pin', entity.name)
  const owned = !!lookup('owned', entity.name)
  const skills = useMemo(() => new Map(catalog.skills.map(skill => [skill.name, skill])), [catalog])
  const skillRows = Object.entries(entity.skills).sort((a, b) => a[1] - b[1])
  const tarot = isTarotEdition(game.id)
  const spellCards = isSpellCardEdition(game.id)
  const strikers = isStrikersEdition(game.id)
  const ranked = tarot || spellCards
  const trait = metadata.features.traits ? skills.get(entity.trait) : undefined
  const treasure = metadata.features.treasures && entity.treasure
  const displayName = persona(entity)
  const displayLength = locale === 'ja' && entity.name_ja ? displayName.length * 1.5 : displayName.length
  const size = displayLength > 17 ? 'long' : displayLength > 10 ? 'medium' : ''
  return <motion.article aria-label={t('common.details', { name: personaLabel(entity) })} className="dossier"
    initial={{ opacity: 0.8, x: 5 }} animate={{ opacity: 1, x: 0 }} transition={{ duration: 0.14 }}>
    <button className="back-index text-button" onClick={() => navigate('compendium')}><ArrowLeft size={17} /> {t('catalog.index')}</button>
    <header className="poster">
      <Portrait entity={entity} large />
      <div className="poster-text">
        <div className="poster-meta"><span className="level">{t('common.level', { level: entity.level })}</span><Layers size={17} /> {arcana(entity.arcana)}</div>
        <PosterTitle name={displayName} size={size} lang={locale === 'ja' && entity.name_ja ? 'ja' : 'en'} locale={locale} />
        {entity.name_ja && <p className="japanese" lang={locale === 'ja' ? 'en' : 'ja'}>{locale === 'ja' ? entity.name : entity.name_ja}</p>}
        <div className="poster-ctas">
          {strikers
            ? <button className="button paper" onClick={() => navigate('fusion', entity.name)}><Layers size={18} /> {t('p5s.fusionTitle')}</button>
            : spellCards
            ? <button className="button paper" onClick={() => navigate('card-fusion', entity.name)}><Layers size={18} /> {t('p1.cardFusionTitle')}</button>
            : tarot
            ? <button className="button paper" onClick={() => navigate('summon', entity.name)}><Sparkles size={18} /> {t('p2.summonTitle')}</button>
            : <>
              <button className="button paper" onClick={() => navigate('tree', entity.name)}><GitFork size={18} /> {t('catalog.fusionTree')}</button>
              {(game.id !== 'smt3'||metadata.smt3_advanced==='stateful_v1') && <button className="button black" onClick={() => navigate('build', entity.name)}><Swords size={17} /> {t('catalog.planBuild')}</button>}
            </>}
        </div>
      </div>
      <div className="poster-actions">
        <button className="square" title={t(favorite ? 'catalog.removeFavorite' : 'catalog.addFavorite')} aria-label={t('catalog.favorite')} aria-pressed={favorite} onClick={() => toggle('favorite', entity.name)}>
          <Heart fill={favorite ? 'currentColor' : 'none'} size={19} />
        </button>
        <button className="square" title={t(pinned ? 'catalog.unpinPersona' : 'catalog.pinPersona')} aria-label={t('catalog.pinPersona')} aria-pressed={pinned} onClick={() => toggle('pin', entity.name)}>
          <Pin fill={pinned ? 'currentColor' : 'none'} size={18} />
        </button>
      </div>
    </header>
    <div className="trait-strip">
      {trait && <button onClick={() => {setComboReference(false);setInfo(trait)}}><Sparkles size={16} /><span>{t('catalog.trait')}</span><strong>{trait.name}</strong><ChevronRight size={14} /></button>}
      {metadata.inheritance_scope === 'p5_native_donor' && entity.inherits && <div><span>{t('catalog.inherits')}</span><ElementIcon element={entity.inherits} size={16} /><strong>{school(entity.inherits)}</strong></div>}
      <button className="obtain" aria-pressed={owned} onClick={() => toggle('owned', entity.name)}>{owned ? <Check size={17} /> : <CirclePlus size={17} />}{t(owned ? 'common.owned' : 'catalog.markOwnedShort')}</button>
    </div>
    <div className="sheet">
      {spellCards ? <P1Affinities entity={entity} metadata={metadata} /> : <Affinities entity={entity} metadata={metadata} game={game.id} />}
      <div className="attributes">
        <Stats entity={entity} />

        <section className="skills">
          <div className="section-heading"><h2>{t('catalog.skills')}</h2><span className="muted">{t(ranked ? 'p2.learnedAtRank' : 'catalog.learnedAt')}</span></div>
          {skillRows.map(([name, level]) => {
            const skill = skills.get(name)
            return <button key={name} onClick={() => {setComboReference(false);setInfo(skill)}} disabled={!skill}>
              {skill && <ElementIcon element={skill.element} size={16} />}
              <strong>{name}</strong><span>{ranked ? t('p2.rankAt', { rank: level }) : level === 0 ? t('catalog.innate') : t('common.level', { level })}</span><ChevronRight size={14} />
            </button>
          })}
        </section>
      </div>
      {(entity.smt4a?.potentials??entity.smt5v?.potentials??entity.smt5?.potentials)&&<section className="stats smt4-potentials"><h2>{t('smt4.potentials')}</h2><dl>{Object.entries((entity.smt4a?.potentials??entity.smt5v?.potentials??entity.smt5?.potentials)!).map(([element,value])=><div key={element}><dt><ElementIcon element={element}/>{school(element)}</dt><dd>{value>0?'+'+value:value}</dd></div>)}</dl></section>}
      {(entity.smt4a?.ailments??entity.smt5v?.ailments??entity.smt5?.ailments)&&<section className="stats smt4-potentials"><h2>{t('smt4.ailments')}</h2><dl>{Object.entries((entity.smt4a?.ailments??entity.smt5v?.ailments??entity.smt5?.ailments)!).map(([name,value])=><div key={name}><dt>{t(('smt4.ailment.'+name) as MessageKey)}</dt><dd>{value==='-'?'—':value==='wk'?t('affinity.weak'):value==='rs'?t('affinity.resistCompact'):value==='nu'?t('affinity.null'):value==='rp'?t('affinity.repel'):value==='ab'?t('affinity.drain'):value??t('smt3.unknown')}</dd></div>)}</dl></section>}
      {entity.smt5v?.innate&&<section className="smt5-innate"><h2>{t('smt5.innate')}</h2><button className="text-button" disabled={!skills.has(entity.smt5v.innate)} onClick={()=>setInfo(skills.get(entity.smt5v!.innate!))}><Sparkles size={16}/>{entity.smt5v.innate}</button><p className="muted">{t('smt5.innateHint')}</p></section>}
      {!!(entity.smt5v?.magatsuhi??entity.smt5?.magatsuhi)?.length&&<section className="smt5-innate"><h2>{t('smt5.magatsuhi')}</h2><p className="muted">{t('smt5.magatsuhiHint')}</p>{(entity.smt5v?.magatsuhi??entity.smt5?.magatsuhi??[]).map((row,i)=>{const name=typeof row==='string'?row:row.skill;return <div key={i} className="smt5-magatsuhi-row">{skills.has(name)?<button className="text-button" onClick={()=>setInfo(skills.get(name))}>{name}</button>:<span>{name}</span>}{typeof row!=='string'&&<small>{row.kind==='talisman'?t('smt5.talisman'):row.kind==='periapt'?t('smt5.periapt'):row.kind}{row.requirements!=null?' · '+(Array.isArray(row.requirements)?row.requirements.join(', '):typeof row.requirements==='string'?row.requirements:JSON.stringify(row.requirements)):''}</small>}</div>})}</section>}
      {entity.smt4?.evolution&&<section className="acquire"><h2>{t('smt3.evolution')}</h2><button className="text-button" onClick={()=>navigate('compendium',entity.smt4!.evolution!.result)}>{entity.smt4.evolution.result} · {t('common.level',{level:entity.smt4.evolution.level})}</button></section>}
      {tarot && entity.p2 && <P2DetailFields entity={entity} />}
      {spellCards && entity.p1 && <P1DetailFields entity={entity} />}
      {strikers && !!entity.p5s?.combo_skills.length && <section className="skills strikers-combos">
        <div className="section-heading"><h2>{t('p5s.comboSkills')}</h2></div>
        <p className="muted">{t('p5s.comboScope')}</p>
        {entity.p5s.combo_skills.map((extra,i) => {
          const skill=skills.get(extra.name)
          return <button key={i} onClick={()=>{setComboReference(true);setInfo(skill)}} disabled={!skill}>
            {skill&&<ElementIcon element={skill.element} size={16}/>}<strong>{extra.name}</strong><ChevronRight size={14}/>
          </button>
        })}
      </section>}
      <footer>
        {(entity.area || entity.condition || entity.dlc || treasure || entity.special) && <div className="acquire">
          <h2>{t('catalog.acquisition')}</h2>
          {locale !== 'en' && (entity.area || entity.condition) && <p className="muted">{t('common.sourceFallback')}</p>}
          {entity.area && <p>{[entity.area, entity.floor].filter(Boolean).join(' · ')}</p>}
          {metadata.features.traits && !!entity.bonus_traits?.length && <p>{t('catalog.additionalTraits', { names: entity.bonus_traits.join(', ') })}</p>}
          {entity.condition && <p>{entity.condition}</p>}
          {[entity.dlc && t('catalog.dlc'), treasure && t('catalog.treasureDemon'), entity.special && t('catalog.specialFusion')].filter(Boolean).join(' · ')}
        </div>}
        <div className="flex flex-wrap items-center justify-between gap-2">
          <button className="text-button" onClick={() => setSources(true)}><BookOpen size={16} /> {t('source.recordSources')}{primarySource && ' · ' + sourceStatus(primarySource.status)}</button>
          <button className="text-button" onClick={() => navigate(spellCards ? 'card-fusion' : tarot ? 'summon' : 'fusion', entity.name)}>{t(strikers ? 'p5s.fusionTitle' : spellCards ? 'p1.cardFusionTitle' : tarot ? 'p2.summonTitle' : 'catalog.fusionRecipes')} <ChevronRight size={16} /></button>
        </div>
      </footer>
    </div>
    {info && <SkillInfo skill={info} source={catalog.sources.find(source => source.id === info.source_id)} spellCardEdition={spellCards} comboReference={comboReference} close={() => {setComboReference(false);setInfo(undefined)}} />}
    {sources && <DataSources game={game} catalog={catalog} sourceIds={[entity.source_id, entity.name_ja_source_id, ...(entity.condition_source_ids ?? []), ...(entity.p2?.extra_skills.map(extra => extra.source_id) ?? []), ...(entity.p5s?.combo_skills.map(extra => extra.source_id) ?? [])]} onClose={() => setSources(false)} />}
  </motion.article>
}
