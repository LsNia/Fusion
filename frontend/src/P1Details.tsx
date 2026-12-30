import { useLayoutEffect, useRef, useState, type CSSProperties } from 'react'
import { Info } from 'lucide-react'
import type { AffinityResponse, EditionMetadata, Entity } from './api'
import { ElementIcon } from './ui'
import { useI18n, type MessageKey } from './i18n'

// These are the exact fifteen source encodings, not a P5 affinity projection.
const coefficients: Partial<Record<AffinityResponse, number>> = {
  weak_300:300, weak_200:200, weak_175:175, weak_150:150, weak_125:125, neutral_100:100,
  resist_75:75, resist_50:50, resist_25:25, repel_50:50, repel_100:100, repel_200:200, drain_50:50, drain_100:100,
}
function responseKey(value: AffinityResponse): MessageKey {
  if (value.startsWith('weak_')) return 'affinity.weak'
  if (value.startsWith('resist_')) return 'affinity.resist'
  if (value.startsWith('repel_')) return 'affinity.repel'
  if (value.startsWith('drain_')) return 'affinity.drain'
  return value === 'null' ? 'affinity.null' : 'affinity.neutral'
}

export function P1Affinities({ entity, metadata }: { entity: Entity; metadata: EditionMetadata }) {
  const { t, element, locale } = useI18n()
  const [expanded, setExpanded] = useState(false)
  const grids = useRef<(HTMLDListElement | null)[]>([])
  const elementLabel = (key: string) => key === 'curse' ? t('p1.curseSchool') : key === 'earth' ? t('p1.earthSchool') : element(key)
  const groups = [
    { key: 'physical', label: 'p1.physicalAffinities' as const, elements: metadata.affinity_elements.slice(0,14), start:0 },
    { key: 'magical', label: 'p1.magicAffinities' as const, elements: metadata.affinity_elements.slice(14,28), start:14 },
  ]
  function display(kind: AffinityResponse) {
    const response = t(responseKey(kind))
    const value = coefficients[kind]
    const abbreviated = kind.startsWith('resist_') ? t('affinity.resistCompact') : response
    return value === undefined ? { full: response, visible: response }
      : { full:t('p2.affinityCoefficient', { response,value }), visible:t('p2.affinityCoefficientShort', { response:abbreviated,value }) }
  }
  useLayoutEffect(() => {
    let disposed = false
    function measure() {
      if (disposed) return
      groups.forEach((group,i) => {
        const node = grids.current[i], heading = node?.querySelector('dt'), response = node?.querySelector('dd')
        if (!node || !heading || !response) return
        const probe = document.createElement('div')
        probe.lang = locale
        probe.setAttribute('aria-hidden','true')
        Object.assign(probe.style,{position:'fixed',visibility:'hidden',pointerEvents:'none',left:'0',top:'0',
          display:'grid',gridTemplateColumns:'min-content',width:'min-content',minWidth:'0',maxWidth:'none',margin:'0',padding:'0',border:'0'})
        const add = (sample: Element, labels: string[]) => {
          const style = getComputedStyle(sample)
          for (const text of labels) {
            const span = document.createElement('span')
            span.textContent = text
            Object.assign(span.style,{whiteSpace:'normal',overflowWrap:'normal',wordBreak:'normal',hyphens:'none',
              fontFamily:style.fontFamily,fontSize:style.fontSize,fontStyle:style.fontStyle,fontWeight:style.fontWeight,
              fontStretch:style.fontStretch,letterSpacing:style.letterSpacing,wordSpacing:style.wordSpacing,
              textTransform:style.textTransform,fontKerning:style.fontKerning,margin:'0',padding:'0',border:'0'})
            probe.appendChild(span)
          }
        }
        add(heading,group.elements.map(elementLabel))
        add(response,[...new Set(Object.values(metadata.affinity_codes))].map(kind => display(kind).visible))
        document.body.appendChild(probe)
        const width = Math.ceil(probe.getBoundingClientRect().width + 6)
        probe.remove()
        node.style.setProperty('--affinity-min',width+'px')
      })
    }
    measure()
    void document.fonts.ready.then(measure)
    document.fonts.addEventListener('loadingdone',measure)
    return () => { disposed = true; document.fonts.removeEventListener('loadingdone',measure) }
  },[metadata,locale,t,element])
  return <section className="affinities p1-affinities">
    <div className="section-heading">
      <h2>{t('catalog.affinities')}</h2>
      <button className="text-button" aria-expanded={expanded} onClick={() => setExpanded(!expanded)}><Info size={15} />{t('catalog.legend')}</button>
    </div>
    {groups.map((group,i) => <div data-affinity-group={group.key} key={group.key}>
      <h3 className="affinity-group-title">{t(group.label)}</h3>
      <dl ref={node => { grids.current[i] = node }} style={{ '--affinity-columns':group.elements.length,'--affinity-compact':5 } as CSSProperties}>
        {group.elements.map((key,j) => {
          const kind = metadata.affinity_codes[entity.elems[group.start+j]]
          const labels = display(kind)
          return <div key={key} className={'match match-'+entity.elems[group.start+j]} data-element={key} data-response={kind}>
            <dt><ElementIcon element={key} size={22} />{elementLabel(key)}</dt>
            <dd title={labels.full}><span aria-hidden="true">{labels.visible}</span><span className="sr-only">{labels.full}</span></dd>
          </div>
        })}
      </dl>
    </div>)}
    {expanded && <p className="muted mt-3">{t('p2.affinityLegend')}</p>}
  </section>
}

const gradeKeys = { x:'p2.partyWorst',w:'p2.partyBad',s:'p2.partyGood',n:'p2.partyBest' } as const
export function P1DetailFields({ entity }: { entity: Entity }) {
  const { t, locale, school } = useI18n()
  const data = entity.p1
  if (!data) return null
  return <section className="p1-details" aria-label={t('p2.details')}>
    <div className="section-heading"><h2>{t('p2.details')}</h2></div>
    <dl className="p1-combat-stats">
      <div><dt>{t('p2.baseSp')}</dt><dd>{data.base_sp}</dd></div>
      <div><dt>{t('p2.magicAttack')}</dt><dd>{data.magic_attack}</dd></div>
      <div><dt>{t('p2.magicDefense')}</dt><dd>{data.magic_defense}</dd></div>
      <div><dt>{t('p2.rankGrowth')}</dt><dd>{data.rank_growth}</dd></div>
      {data.subtype && <div><dt>{t('p2.subtype')}</dt><dd>{data.subtype === 'curse' ? t('p1.curseSchool') : data.subtype === 'earth' ? t('p1.earthSchool') : school(data.subtype)}</dd></div>}
      {data.return_item && <div><dt>{t('p1.returnItem')}</dt><dd>{data.return_item}</dd></div>}
      {data.inheritance_mask && <div><dt>{t('p1.inheritanceMask')}</dt><dd>{data.inheritance_mask}</dd></div>}
    </dl>
    {data.inheritance_mask && <p className="muted">{t('p1.inheritanceMaskHint')}</p>}
    <div className="section-heading"><h2>{t('p2.partyCompatibility')}</h2></div>
    <dl className="p1-party-affinity">
      {Object.entries(data.party_affinity).map(([name,grade]) => <div key={name} data-party-grade={grade}>
        <dt>{name}</dt><dd>{t(gradeKeys[grade])}</dd>
      </div>)}
    </dl>
    {locale !== 'en' && <p className="muted">{t('common.sourceFallback')}</p>}
  </section>
}
