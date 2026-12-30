import { useEffect, useState } from 'react'
import { isSpellCardEdition, isStrikersEdition, isTarotEdition, type Entry } from './api'

const fusionPages = ['compendium', 'fusion', 'tree', 'build', 'collection'] as const
const summonPages = ['compendium', 'summon', 'collection'] as const
const spellPages = ['compendium', 'card-fusion', 'collection'] as const
const strikersPages = ['compendium', 'fusion', 'collection'] as const
export const pages = [...fusionPages, 'summon', 'card-fusion'] as const
const nocturnePages = ['compendium', 'fusion', 'tree', 'collection'] as const
export const pagesForEdition = (game: string, smt3Advanced=false) => game === 'smt3' && !smt3Advanced ? nocturnePages : isStrikersEdition(game) ? strikersPages : isSpellCardEdition(game) ? spellPages : isTarotEdition(game) ? summonPages : fusionPages
export type Page = (typeof pages)[number]
export type Route = { game: string; page: Page; name: string; record?: string }

function readLocation(): Route {
  const [, game, page, name, record] = location.hash.split('/')
  try {
    return {
      game: game && /^[a-z0-9-]+$/.test(game) ? game : 'p5r',
      page: pages.find(p => p === page) ?? 'compendium',
      name: decodeURIComponent(name || ''),
      record,
    }
  } catch {
    return { game: 'p5r', page: 'compendium', name: '' }
  }
}

export function isCurrentRoute(route: Route) {
  const here = readLocation()
  return here.game === route.game && here.page === route.page && here.name === route.name && here.record === route.record
}

export function navigate(page: Page, name = '', game = readLocation().game, record?: string | number) {
  const hash = ['#', game, page, encodeURIComponent(name), record].join('/').replace(/\/+$/, '')
  if (location.hash !== hash) location.hash = hash
  window.scrollTo({ top: 0 })
}

export function openRecord(entry: Entry) {
  const page = entry.kind === 'goal' && isStrikersEdition(entry.game) ? 'fusion'
    : entry.kind === 'goal' && isSpellCardEdition(entry.game) ? 'card-fusion'
    : entry.kind === 'goal' && isTarotEdition(entry.game) ? 'summon'
    : entry.kind === 'build' ? 'build' : ['goal', 'plan'].includes(entry.kind) ? 'tree' : 'compendium' 
  navigate(page, entry.entity, entry.game, entry.kind === 'plan' || entry.kind === 'build' ? entry.id : undefined)
}

export function useRoute() {
  const [route, setRoute] = useState(readLocation)
  useEffect(() => {
    const update = () => setRoute(readLocation())
    window.addEventListener('hashchange', update)
    return () => window.removeEventListener('hashchange', update)
  }, [])
  return route
}
