import { BookOpen, ExternalLink, Info } from 'lucide-react'
import { editionScope, isTarotEdition, type Catalog, type Game, type Source } from './api'
import { Dialog } from './ui'
import { useI18n } from './i18n'

// A status describes a source record, not a count of erroneous game facts.
const hasSourceNotes = (catalog: Catalog) => catalog.sources.some(source => source.status !== 'Verified')

export function SourceDisclosure({ catalog, game, onOpen }: { catalog: Catalog; game: string; onOpen: () => void }) {
  const { t } = useI18n()
  const scope = game==="smt3" && catalog.metadata?.smt3_advanced==="stateful_v1" ? "smt3.advancedScope" : editionScope(game)
  return <aside className="source-disclosure" aria-label={t('catalog.dataSources')}>
    {scope
      ? <p><Info size={16} aria-hidden="true" /><span>{t(scope)} {hasSourceNotes(catalog) && t('source.coverageNotice')}</span></p>
      : hasSourceNotes(catalog) && <p><Info size={16} aria-hidden="true" />{t('source.coverageNotice')}</p>}
    <button className="text-button" onClick={onOpen}><BookOpen size={16} />{t('catalog.dataSources')}</button>
  </aside>
}

// Source references are deliberate navigation only, never automatic requests.
// Reject non-web protocols, malformed URLs and embedded credentials.
function webLink(value: string) {
  try {
    const url = new URL(value)
    return (url.protocol === 'https:' || url.protocol === 'http:') && !url.username && !url.password ? value : undefined
  } catch { return undefined }
}

export function SourceEntry({ source }: { source: Source }) {
  const { sourceStatus } = useI18n()
  const href = webLink(source.url)
  return <section className="source">
    {href ? <a target="_blank" rel="noopener noreferrer" href={href}>{source.id} <ExternalLink size={16} /></a> : <strong>{source.id}</strong>}
    <p>{sourceStatus(source.status)} · {source.imported}</p>
    <p>{source.notes}</p>{source.conflicts && <p>{source.conflicts}</p>}
  </section>
}

export function DataSources({ game, catalog, sourceIds, onClose }: {
  game: Game; catalog: Catalog; sourceIds?: readonly (string | undefined)[]; onClose: () => void
}) {
  const { locale, t } = useI18n()
  const scope = game.id==="smt3" && catalog.metadata?.smt3_advanced==="stateful_v1" ? "smt3.advancedScope" : editionScope(game.id)
  const relevantIds = new Set(sourceIds ?? [])
  const relevant = catalog.sources.filter(source => relevantIds.has(source.id))
  const other = catalog.sources.filter(source => !relevantIds.has(source.id))
  return <Dialog title={t('catalog.dataSources')} onClose={onClose}>
    <p className="muted">{game.title} · {t(isTarotEdition(game.id) ? 'p2.referenceCount' : 'common.countPersonas', { count: catalog.entities.length })}</p>
    {scope && <p className="provenance-detail">{t(scope)}</p>}
    {hasSourceNotes(catalog) && <p className="provenance-detail">{t('source.coverageNotice')}</p>}
    <p className="muted">{t('source.coverageDetail')}</p>
    {locale !== 'en' && <p className="muted">{t('common.sourceFallback')}</p>}
    {!!relevant.length && <h3 className="provenance-group">{t('source.relevant')}</h3>}
    {relevant.map(source => <SourceEntry key={source.id} source={source} />)}
    {!!relevant.length && !!other.length && <h3 className="provenance-group">{t('source.otherSources')}</h3>}
    {other.map(source => <SourceEntry key={source.id} source={source} />)}
  </Dialog>
}
