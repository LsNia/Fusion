import { useDeferredValue, useEffect, useMemo, useRef, useState } from 'react'
import { ArrowRight, BookOpen, Search, Target } from 'lucide-react'
import {
  api, ApiError, message, normalize, recipePageSize, type Catalog, type SpellCard, type SpellCardCatalog,
  type SpellFusionRequest, type SpellFusionResult, type SpellRecipe, type SpellRecipePage,
} from './api'
import type { PageData } from './Compendium'
import { Choice, Dialog, Issue, PersonaChoice, Portrait, RecipePager } from './ui'
import { DataSources } from './Provenance'
import { navigate } from './navigation'
import { useI18n, type MessageRef } from './i18n'

type Holdings = { cards: string[]; totems: string[] }
type LoadState<T> = { key: string; kind: 'loading' } | { key: string; kind: 'result'; value: T } |
  { key: string; kind: 'error'; error: MessageRef }
const nonempty = (value: unknown): value is string => typeof value === 'string' && !!value.trim()
const optionalText = (value: unknown): value is string | null => value === null || nonempty(value)
const strings = (value: unknown): value is string[] => Array.isArray(value) && value.every(nonempty)
const integer = (value: unknown, min = 0, max = Number.MAX_SAFE_INTEGER): value is number =>
  typeof value === 'number' && Number.isInteger(value) && value >= min && value <= max
const samePair = (a: string[], b: string[]) => a.length === 2 && b.length === 2 &&
  JSON.stringify([...a].sort()) === JSON.stringify([...b].sort())

function validDeck(deck: SpellCardCatalog, catalog: Catalog) {
  if (!deck || !Array.isArray(deck.cards) || deck.cards.length !== 142 || !Array.isArray(deck.totems) || deck.totems.length !== 40 ||
      deck.totems.filter(totem => totem?.ingredients !== null).length !== 11 || new Set(deck.totems.map(totem => totem?.item)).size !== 40) return false
  const sources = new Set(catalog.sources.map(source => source.id))
  const names = new Set(deck.cards.map(card => card?.name))
  const personas = new Set(catalog.entities.map(entity => entity.name))
  if (names.size !== deck.cards.length) return false
  return deck.cards.every(card => card && nonempty(card.name) && optionalText(card.name_ja) && nonempty(card.order) &&
    integer(card.level, 1, 99) && strings(card.transfers) && strings(card.areas) && sources.has(card.source_id)) &&
    deck.totems.every(totem => totem && personas.has(totem.result) && nonempty(totem.item) && sources.has(totem.source_id) &&
      (totem.ingredients === null || strings(totem.ingredients) && totem.ingredients.length === 2 && totem.ingredients.every(card => names.has(card))))
}
function validResult(result: SpellFusionResult, deck: SpellCardCatalog, catalog: Catalog, request?: SpellFusionRequest) {
  if (!result || !['found', 'not_applicable', 'unverified'].includes(result.status) || result.basis !== 'base_spell_cards' ||
      !strings(result.cards) || result.cards.length !== 2 || result.cards.some(name => !deck.cards.some(card => card.name === name)) ||
      !optionalText(result.totem) || !optionalText(result.condition) ||
      result.totem !== null && !deck.totems.some(totem => totem.item === result.totem) ||
      result.source_id !== null && !catalog.sources.some(source => source.id === result.source_id) ||
      request && (!samePair(result.cards, request.cards) || result.totem !== (request.totem ?? null))) return false
  if (result.status !== 'found') return result.result === null
  return nonempty(result.result) && catalog.entities.some(entity => entity.name === result.result) && nonempty(result.source_id) &&
    (result.totem === null || deck.totems.some(totem => totem.item === result.totem && totem.result === result.result &&
      (totem.ingredients === null || samePair(totem.ingredients, result.cards))))
}
function validPage(page: SpellRecipePage, deck: SpellCardCatalog, catalog: Catalog, target: string, offset: number) {
  return !!page && page.basis === 'base_spell_cards' && Array.isArray(page.recipes) &&
    integer(page.total) && page.offset === offset && integer(page.limit, 1, 200) && page.recipes.length <= page.limit &&
    (offset >= page.total ? page.recipes.length === 0 : page.recipes.length > 0 && offset + page.recipes.length <= page.total) &&
    page.next_offset === (offset + page.recipes.length < page.total ? offset + page.recipes.length : null) &&
    page.recipes.every(recipe => validResult(recipe, deck, catalog) && recipe.status === 'found' && recipe.result === target)
}
const missingRequirements = (recipe: Pick<SpellFusionResult, 'cards' | 'totem'>, inventory: Holdings) =>
  [...recipe.cards.filter(card => !inventory.cards.includes(card)),
    ...(recipe.totem && !inventory.totems.includes(recipe.totem) ? [recipe.totem] : [])]

function CardInventory({ deck, inventory, onApply, onClose }: {
  deck: SpellCardCatalog; inventory: Holdings; onApply: (next: Holdings) => void; onClose: () => void
}) {
  const { t, personaLabel } = useI18n()
  const [pickedCards, setPickedCards] = useState(new Set(inventory.cards))
  const [pickedTotems, setPickedTotems] = useState(new Set(inventory.totems))
  const [query, setQuery] = useState('')
  const search = normalize(useDeferredValue(query))
  const label = (card: SpellCard) => personaLabel({ name: card.name, name_ja: card.name_ja ?? undefined })
  const items = [...new Set(deck.totems.map(totem => totem.item))].sort()
  return <Dialog title={t('p1.availableCards')} onClose={onClose}>
    <p>{t('p1.inventoryHint')}</p>
    <label className="search mt-3"><Search size={17} />
      <input type="search" value={query} onChange={event => setQuery(event.target.value)} aria-label={t('p1.findCards')} placeholder={t('p1.findCards')} />
    </label>
    <h3 className="subhead mt-4">{t('p1.demonCards')}</h3>
    <div className="build-route-inventory">
      {deck.cards.filter(card => normalize(label(card) + ' ' + card.order).includes(search)).map(card =>
        <label key={card.name}>
          <input type="checkbox" checked={pickedCards.has(card.name)} onChange={event => {
            const next = new Set(pickedCards)
            if (event.target.checked) next.add(card.name); else next.delete(card.name)
            setPickedCards(next)
          }} />
          <span>{label(card)}</span><small>{card.order} · {t('common.level', { level: card.level })}</small>
        </label>)}
    </div>
    <h3 className="subhead mt-4">{t('p1.totems')}</h3>
    <div className="build-route-inventory spell-item-inventory">
      {items.filter(item => normalize(item).includes(search)).map(item =>
        <label key={item}><input type="checkbox" checked={pickedTotems.has(item)} onChange={event => {
          const next = new Set(pickedTotems)
          if (event.target.checked) next.add(item); else next.delete(item)
          setPickedTotems(next)
        }} />{item}</label>)}
    </div>
    <div className="build-route-actions">
      <button className="button" onClick={() => { setPickedCards(new Set()); setPickedTotems(new Set()) }}>{t('common.clear')}</button>
      <button className="button primary" onClick={() => onApply({ cards: [...pickedCards], totems: [...pickedTotems] })}>
        {t('tree.useSelection', { count: pickedCards.size + pickedTotems.size })}
      </button>
    </div>
  </Dialog>
}

export function SpellCardFusion({ game, catalog, selected, lookup, toggle }: PageData) {
  const { t, locale, personaLabel } = useI18n()
  const [deckState, setDeckState] = useState<LoadState<SpellCardCatalog>>()
  const [pageState, setPageState] = useState<LoadState<SpellRecipePage>>()
  const [resultState, setResultState] = useState<LoadState<SpellFusionResult>>()
  const [deckRetry, setDeckRetry] = useState(0)
  const [pageRetry, setPageRetry] = useState(0)
  const [paging, setPaging] = useState({ target: selected.name, offset: 0 })
  const [cards, setCards] = useState<[string, string]>(['', ''])
  const [totem, setTotem] = useState('')
  const [query, setQuery] = useState('')
  const [onlyHeld, setOnlyHeld] = useState(false)
  const [inventory, setInventory] = useState<Holdings>({ cards: [], totems: [] })
  const [inventoryOpen, setInventoryOpen] = useState(false)
  const [sourceIds, setSourceIds] = useState<string[]>()
  const activeFuse = useRef<AbortController | undefined>(undefined)
  const path = '/games/' + game.id
  const deck = deckState?.kind === 'result' ? deckState.value : undefined
  const offset = paging.target === selected.name ? paging.offset : 0
  const pageKey = JSON.stringify([game.id, selected.name, offset])
  const requestedPage = pageState?.key === pageKey ? pageState : undefined
  const page = requestedPage?.kind === 'result' ? requestedPage.value : undefined
  const resultKey = JSON.stringify([game.id, cards, totem])
  const currentResult = resultState?.key === resultKey ? resultState : undefined
  const result = currentResult?.kind === 'result' ? currentResult.value : undefined
  const busy = currentResult?.kind === 'loading'
  const byName = useMemo(() => new Map(deck?.cards.map(card => [card.name, card]) ?? []), [deck])
  const personas = useMemo(() => new Map(catalog.entities.map(entity => [entity.name, entity])), [catalog])
  const label = (name: string) => {
    const card = byName.get(name)
    return personaLabel({ name, name_ja: card?.name_ja ?? undefined })
  }
  const cardOption = (card: SpellCard) => t('p1.cardOption', {
    name: label(card.name), order: card.order, level: t('common.level', { level: card.level }),
  })
  const knownTotems = deck?.totems ?? []
  const referenceTotems = deck?.totems.filter(item => item.result === selected.name) ?? []
  const search = normalize(useDeferredValue(query))
  const recipes = page?.recipes.filter(recipe =>
    (!onlyHeld || missingRequirements(recipe, inventory).length === 0) &&
    normalize([...recipe.cards, ...recipe.cards.map(label), recipe.totem ?? ''].join(' ')).includes(search))

  function clearResult() {
    activeFuse.current?.abort()
    activeFuse.current = undefined
    setResultState(undefined)
  }
  function updatePair(pair: [string, string], item = '') {
    clearResult()
    setCards(pair)
    setTotem(item)
  }
  useEffect(() => {
    const controller = new AbortController()
    setDeckState({ key: game.id, kind: 'loading' })
    api<SpellCardCatalog>(path + '/spell-cards', 'GET', undefined, undefined, controller.signal).then(data => {
      if (controller.signal.aborted) return
      if (!validDeck(data, catalog)) throw new ApiError(502, 'Invalid Spell Card data.')
      setDeckState({ key: game.id, kind: 'result', value: data })
    }).catch(error => {
      if (!controller.signal.aborted) setDeckState({ key: game.id, kind: 'error', error: message(error) })
    })
    return () => controller.abort()
  }, [game.id, path, catalog, deckRetry])
  useEffect(() => {
    if (!deck) return
    const controller = new AbortController()
    setPageState({ key: pageKey, kind: 'loading' })
    api<SpellRecipePage>(path + '/spell-recipes?target=' + encodeURIComponent(selected.name) +
      '&offset=' + offset + '&limit=' + recipePageSize, 'GET', undefined, undefined, controller.signal).then(data => {
        if (controller.signal.aborted) return
        if (!validPage(data, deck, catalog, selected.name, offset)) throw new ApiError(502, 'Invalid Spell Card data.')
        setPageState({ key: pageKey, kind: 'result', value: data })
      }).catch(error => {
        if (!controller.signal.aborted) setPageState({ key: pageKey, kind: 'error', error: message(error) })
      })
    return () => controller.abort()
  }, [path, pageKey, selected.name, offset, deck, catalog, pageRetry])
  useEffect(() => () => activeFuse.current?.abort(), [])

  async function fuse() {
    if (!deck || cards.some(name => !byName.has(name))) return
    activeFuse.current?.abort()
    const controller = new AbortController()
    activeFuse.current = controller
    const request: SpellFusionRequest = { cards: [...cards] as [string, string], ...(totem ? { totem } : {}) }
    setResultState({ key: resultKey, kind: 'loading' })
    try {
      const data = await api<SpellFusionResult>(path + '/spell-fuse', 'POST', request, undefined, controller.signal)
      if (activeFuse.current !== controller || controller.signal.aborted) return
      if (!validResult(data, deck, catalog, request)) throw new ApiError(502, 'Invalid Spell Card data.')
      setResultState({ key: resultKey, kind: 'result', value: data })
    } catch (error) {
      if (activeFuse.current === controller && !controller.signal.aborted) setResultState({ key: resultKey, kind: 'error', error: message(error) })
    } finally { if (activeFuse.current === controller) activeFuse.current = undefined }
  }
  function chooseRecipe(recipe: SpellRecipe) {
    updatePair([...recipe.cards] as [string, string], recipe.totem ?? '')
  }
  function missingText(recipe: Pick<SpellFusionResult, 'cards' | 'totem'>) {
    const missing = missingRequirements(recipe, inventory)
    return missing.length ? t('p1.missingRequirements', { names: missing.map(name => byName.has(name) ? label(name) : name).join(', ') })
      : t('p1.reportedHoldingsMet')
  }

  return <section className="tool-page spell-fusion" aria-label={t('p1.cardFusionTitle')}>
    <div className="tool-head">
      <h1 className="display">{t('p1.cardFusionTitle')}</h1>
      <p className="muted">{t('p1.cardOnlyHint')}</p>
    </div>
    {deckState?.kind === 'error'
      ? <Issue>{t(deckState.error)} <button className="text-button" onClick={() => setDeckRetry(n => n + 1)}>{t('common.retry')}</button></Issue>
      : !deck ? <p role="status">{t('p1.loadingCards')}</p> : <>
        <button className="button" onClick={() => setInventoryOpen(true)}>{t('p1.availableCount', { count: inventory.cards.length + inventory.totems.length })}</button>
        <p className="muted">{t('p1.inventoryHint')}</p>
        <div className="work-columns">
          <section>
            <h2 className="subhead">{t('p1.directTitle')}</h2>
            <form className="form" onSubmit={event => { event.preventDefault(); void fuse() }}>
              {cards.map((name, i) => <div key={i}>
                <Choice value={name} label={t('p1.cardNumber', { number: i + 1 })} onChange={value => {
                  const next = [...cards] as [string, string]; next[i] = value; updatePair(next, totem)
                }}>
                  <option value="">{t('p1.selectCard')}</option>
                  {deck.cards.map(card => <option key={card.name} value={card.name}>{cardOption(card)}</option>)}
                </Choice>
                {byName.has(name) && <details className="spell-card-info">
                  <summary>{t('p1.cardDetails')}</summary>
                  <p>{cardOption(byName.get(name)!)}</p>
                  {!!byName.get(name)!.areas.length && <p>{t('p1.cardAreas')}: {byName.get(name)!.areas.join(', ')}</p>}
                  {!!byName.get(name)!.transfers.length && <p>{t('p1.cardTransfers')}: {byName.get(name)!.transfers.join(', ')}</p>}
                  <button type="button" className="text-button" onClick={() => setSourceIds([byName.get(name)!.source_id])}><BookOpen size={15} />{t('catalog.dataSources')}</button>
                </details>}
              </div>)}
              <Choice value={totem} label={t('p1.optionalTotem')} onChange={value => { clearResult(); setTotem(value) }}>
                <option value="">{t('p1.noTotem')}</option>
                {[...new Set(knownTotems.map(item => item.item))].map(item => <option key={item} value={item}>{item}</option>)}
              </Choice>
              <p className="muted">{t('p1.totemHint')}</p>
              <button className="button primary" disabled={busy || cards.some(name => !byName.has(name))}>
                {t(busy ? 'fusion.calculating' : 'p1.fuseCards')} <ArrowRight size={17} />
              </button>
              {busy && <button className="button" type="button" onClick={clearResult}>{t('common.cancel')}</button>}
            </form>
            {cards.every(name => byName.has(name)) && byName.get(cards[0])?.order !== byName.get(cards[1])?.order &&
              <p className="muted mt-3">{missingText({ cards, totem: totem || null })}</p>}
            {currentResult?.kind === 'error' && <Issue>{t(currentResult.error)} <button className="text-button" onClick={() => void fuse()}>{t('common.retry')}</button></Issue>}
            {result && <section className="spell-result" data-spell-status={result.status} aria-label={t('p1.cardFusionResult')}>
              <h3 role="status">{t(result.status === 'found' ? 'p1.foundResult' : result.status === 'unverified' ? 'p1.unverifiedResult' : 'p1.notApplicableResult')}</h3>
              {result.result && <button className="identity" onClick={() => navigate('compendium', result.result!, game.id)}>
                <Portrait entity={personas.get(result.result)!} /><strong>{personaLabel(personas.get(result.result)!)}</strong>
              </button>}
              {result.condition && <p className="summon-raw">{result.condition}</p>}
              {result.status === 'found' && <p>{missingText(result)}</p>}
              <p className="muted">{t('p1.cardOnlyHint')}</p>
              {result.source_id && <button className="text-button" onClick={() => setSourceIds([result.source_id!])}><BookOpen size={15} />{t('catalog.dataSources')}</button>}
            </section>}
          </section>
          <section>
            <h2 className="subhead">{t('p1.recipesForTarget')}</h2>
            <PersonaChoice entities={catalog.entities} name={selected.name} onChange={name => navigate('card-fusion', name, game.id)} label={t('fusion.recipeTarget')} />
            <button className="button mt-3" aria-pressed={!!lookup('goal', selected.name)} onClick={() => toggle('goal', selected.name)}>
              <Target size={17} />{t(lookup('goal', selected.name) ? 'tree.removeGoal' : 'tree.setGoal')}
            </button>
            {referenceTotems.map((item, i) => <div className="spell-totem-note" key={i}>
              <p><strong>{t('p1.totemItem', { name: item.item })}</strong></p>
              {item.ingredients ? <p>{item.ingredients.map(label).join(' + ')}</p> : <p>{t('p1.totemUnknownCombination')}</p>}
              <button className="text-button" onClick={() => setSourceIds([item.source_id])}><BookOpen size={15} />{t('catalog.dataSources')}</button>
            </div>)}
            {requestedPage?.kind === 'error'
              ? <Issue>{t(requestedPage.error)} <button className="text-button" onClick={() => setPageRetry(n => n + 1)}>{t('common.retry')}</button></Issue>
              : !page ? <p role="status">{t('fusion.findingRecipes')}</p> : page.total === 0 ? <p className="muted">{t('p1.noVerifiedPairs')}</p> : <>
                <label className="search mt-3"><Search size={17} /><input type="search" value={query} onChange={event => setQuery(event.target.value)}
                  aria-label={t('fusion.filterRecipes')} placeholder={t('fusion.filterPlaceholder')} /></label>
                <label className="check-label"><input type="checkbox" checked={onlyHeld} onChange={event => setOnlyHeld(event.target.checked)} />{t('p1.filterHeldPage')}</label>
                <RecipePager page={page} onChange={next => setPaging({ target: selected.name, offset: next })} />
                <div className="recipe-list spell-recipes">
                  {recipes?.map((recipe, i) => <button type="button" key={i} className="spell-recipe" data-spell-recipe
                    onClick={() => chooseRecipe(recipe)}>
                    <strong>{recipe.cards.map(label).join(' + ')}</strong>
                    {recipe.totem && <small>{t('p1.totemItem', { name: recipe.totem })}</small>}
                    {recipe.condition && <small>{recipe.condition}</small>}
                    <small>{missingText(recipe)}</small>
                  </button>)}
                  {!recipes?.length && <p className="muted">{t('p1.noMatchingPage')}</p>}
                </div>
                <p className="muted">{t('p1.useRecipeHint')}</p>
              </>}
            {locale !== 'en' && <p className="muted">{t('common.sourceFallback')}</p>}
          </section>
        </div>
        {inventoryOpen && <CardInventory deck={deck} inventory={inventory} onClose={() => setInventoryOpen(false)}
          onApply={value => { setInventory(value); setInventoryOpen(false) }} />}
        {sourceIds && <DataSources game={game} catalog={catalog} sourceIds={sourceIds} onClose={() => setSourceIds(undefined)} />}
      </>}
  </section>
}
