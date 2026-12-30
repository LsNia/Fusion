import { Children, isValidElement, createContext, useContext, useEffect, useId, useRef, type ReactNode } from 'react'
import { Activity, Album, Aperture, Archive, ArrowUpRight, Asterisk, Atom, BookOpen, Brain, ChevronDown, CircleDot, Clock3, Crosshair, Crown, Droplets, Flame, Grid3X3, Hammer, Heart, Layers, MoonStar, Mountain, Navigation, Newspaper, Orbit, Route, Shield, Skull, Snowflake, Sparkles, Sun, Sword, Swords, TvMinimal, Wind, X, Zap } from 'lucide-react'
import type { Entity, Entry, Mark, RecipePage } from './api'
import { useI18n } from './i18n'
import { Smt3Select, type ChoiceOption } from './Smt3Select'

export function Dialog({ title, children, onClose, panel = false }: {
  title: string; children: ReactNode; onClose: () => void; panel?: boolean
}) {
  const { t } = useI18n()
  const ref = useRef<HTMLDialogElement>(null)
  const id = useId()
  useEffect(() => {
    const node = ref.current!
    node.showModal()
    return () => node.close()
  }, [])
  return <dialog ref={ref} aria-labelledby={id} onCancel={onClose} className={panel ? 'drawer' : ''}
    onClick={event => { if (event.target === event.currentTarget) onClose() }}>
    <section className="dialog-content">
      <div className="flex items-center justify-between gap-4 mb-5">
        <h2 id={id} className="display">{title}</h2>
        <button className="square" aria-label={t('common.closeDialog')} onClick={onClose}><X /></button>
      </div>
      {children}
    </section>
  </dialog>
}

export function Choice({ value, label, onChange, children, icon }: {
  label: string; value: string; onChange: (value: string) => void; children: ReactNode; icon?: ReactNode
}) {
  const game=useContext(EditionArtContext)
  if(game==='smt3'||game==='smt4'||game==='smt4a'||game==='smt5'||game==='smt5v') {
    const options:ChoiceOption[] = Children.toArray(children).flatMap(node=>{
      if(!isValidElement<{value?:string;children?:ReactNode;disabled?:boolean}>(node)||node.type!=='option')return []
      const title=Children.toArray(node.props.children).map(String).join('')
      return [{value:node.props.value??title,title,disabled:node.props.disabled}]
    })
    return <Smt3Select label={label} value={value} onChange={onChange} options={options} icon={icon}/>
  }
  return <label className="choice">
    {icon}
    <select value={value} aria-label={label} onChange={event => onChange(event.target.value)}>{children}</select>
    <ChevronDown size={16} aria-hidden="true" />
  </label>
}

export function PersonaChoice({ entities, name, onChange, label, empty = false }: {
  entities: Entity[]; name: string; onChange: (name: string) => void; label?: string; empty?: boolean
}) {
  const { t, personaLabel, arcana } = useI18n()
  const game=useContext(EditionArtContext)
  if(game==='smt3'||game==='smt4'||game==='smt4a'||game==='smt5'||game==='smt5v') {
    const options:ChoiceOption[]=entities.map(entity=>({value:entity.name,title:personaLabel(entity),detail:arcana(entity.arcana),level:t('common.level',{level:entity.level}),search:(entity.name_ja??'')+' '+entity.arcana}))
    if(empty)options.unshift({value:'',title:t('common.selectPersona')})
    return <Smt3Select label={label??t('common.persona')} value={name} onChange={onChange} options={options} searchable showLabel/>
  }
  return <Choice value={name} onChange={onChange} label={label ?? t('common.persona')}>
    {empty && <option value="">{t('common.selectPersona')}</option>}
    {entities.map(entity => <option key={entity.name} value={entity.name}>{t('common.personaOption', { name: personaLabel(entity), level: entity.level })}</option>)}
  </Choice>
}

const EditionArtContext = createContext('p5r')
export function EditionArt({ game, children }: { game: string; children: ReactNode }) {
  return <EditionArtContext.Provider value={game}>{children}</EditionArtContext.Provider>
}

export function Portrait({ entity, large = false }: { entity: Entity; large?: boolean }) {
  const game = useContext(EditionArtContext)
  const { arcana } = useI18n()
  // P5 uses layered paper cuts; Royal uses its own geometric crown seal.
  // Both are original neutral marks, like all the other edition treatments.
  if (game === 'p5') return <span aria-hidden="true" className={'portrait p5-paper-mark' + (large ? ' big' : '')}>
    <Layers strokeWidth={1.5} /><span>{large ? arcana(entity.arcana) : entity.arcana.slice(0, 1)}</span>
  </span>
  if (game === 'p5r') return <span aria-hidden="true" className={'portrait p5r-royal-mark' + (large ? ' big' : '')}>
    <Crown strokeWidth={1.5} /><span>{large ? arcana(entity.arcana) : entity.arcana.slice(0, 1)}</span>
  </span>
  // Strikers uses a neutral road-atlas compass.
  if (game === 'p5s') return <span aria-hidden="true" className={'portrait strikers-atlas-mark' + (large ? ' big' : '')}>
    <Navigation strokeWidth={1.5} /><span>{large ? arcana(entity.arcana) : entity.arcana.slice(0, 1)}</span>
  </span>
  // P1 has independent original motifs: stepped malachite frames on PS1 and
  // a violet paper album on PSP. Never reuse modern character sprites.
  if (game === 'p1-ps1') return <span aria-hidden="true" className={'portrait ps1-grid-mark' + (large ? ' big' : '')}>
    <Grid3X3 strokeWidth={1.4} /><span>{large ? arcana(entity.arcana) : entity.arcana.slice(0, 1)}</span>
  </span>
  if (game === 'p1-psp') return <span aria-hidden="true" className={'portrait psp-album-mark' + (large ? ' big' : '')}>
    <Album strokeWidth={1.4} /><span>{large ? arcana(entity.arcana) : entity.arcana.slice(0, 1)}</span>
  </span>
  // The title-level P2 reference editions use independent neutral archive marks.
  if (game === 'p2-is') return <span aria-hidden="true" className={'portrait is-news-mark' + (large ? ' big' : '')}>
    <Newspaper strokeWidth={1.4} /><span>{large ? arcana(entity.arcana) : entity.arcana.slice(0, 1)}</span>
  </span>
  if (game === 'p2-ep') return <span aria-hidden="true" className={'portrait ep-archive-mark' + (large ? ' big' : '')}>
    <Archive strokeWidth={1.4} /><span>{large ? arcana(entity.arcana) : entity.arcana.slice(0, 1)}</span>
  </span>
  // FES Journey uses a double-spine book; Portable uses an abstract route map.
  if (game === 'p3-fes') return <span aria-hidden="true" className={'portrait fes-book-mark' + (large ? ' big' : '')}>
    <BookOpen strokeWidth={1.4} /><span>{large ? arcana(entity.arcana) : entity.arcana.slice(0, 1)}</span>
  </span>
  if (game === 'p3p') return <span aria-hidden="true" className={'portrait portable-map-mark' + (large ? ' big' : '')}>
    <Route strokeWidth={1.5} /><span>{large ? arcana(entity.arcana) : entity.arcana.slice(0, 1)}</span>
  </span>
  // The original PS2 Persona 3 has its own clock-dial motif, not Reload's wave art.
  if (game === 'p3') return <span aria-hidden="true" className={'portrait p3-dial-mark' + (large ? ' big' : '')}>
    <Clock3 strokeWidth={1.4} /><span>{large ? arcana(entity.arcana) : entity.arcana.slice(0, 1)}</span>
  </span>
  // Reload uses abstract, original Arcana marks instead of Royal portrait art.
  if (game === 'p3r') return <span aria-hidden="true" className={'portrait reload-mark' + (large ? ' big' : '')}>
    <Orbit strokeWidth={1.4} /><span>{large ? arcana(entity.arcana) : entity.arcana.slice(0, 1)}</span>
  </span>
  // Golden uses its own neutral film-frame symbol, never the P5 character sprites.
  if (game === 'p4g') return <span aria-hidden="true" className={'portrait golden-mark' + (large ? ' big' : '')}>
    <Aperture strokeWidth={1.5} /><span>{large ? arcana(entity.arcana) : entity.arcana.slice(0, 1)}</span>
  </span>
  // The original PS2 version uses a neutral analog-screen frame, not Golden's film or Royal sprites.
  if (game === 'p4') return <span aria-hidden="true" className={'portrait p4-screen-mark' + (large ? ' big' : '')}>
    <TvMinimal strokeWidth={1.5} /><span>{large ? arcana(entity.arcana) : entity.arcana.slice(0, 1)}</span>
  </span>
  if (game === 'smt3') return <span aria-hidden="true" className={'portrait neutral-mark nocturne-mark' + (large ? ' big' : '')}><Orbit strokeWidth={1.4}/><span>{large ? arcana(entity.arcana) : entity.arcana.slice(0,1)}</span></span>
  if (game === 'smt4') return <span aria-hidden="true" className={'portrait neutral-mark smt4-sigil-mark'+(large?' big':'')}><Shield strokeWidth={1.4}/><span>{large?arcana(entity.arcana):entity.arcana.slice(0,1)}</span></span>
  if (game === 'smt4a') return <span aria-hidden="true" className={'portrait neutral-mark smt4a-sigil-mark'+(large?' big':'')}><Crosshair strokeWidth={1.4}/><span>{large?arcana(entity.arcana):entity.arcana.slice(0,1)}</span></span>
  if (game === 'smt5') return <span aria-hidden="true" className={'portrait neutral-mark smt5-sigil-mark'+(large?' big':'')}><Orbit strokeWidth={1.4}/><span>{large?arcana(entity.arcana):entity.arcana.slice(0,1)}</span></span>
  if (game === 'smt5v') return <span aria-hidden="true" className={'portrait neutral-mark smt5v-sigil-mark'+(large?' big':'')}><Aperture strokeWidth={1.4}/><span>{large?arcana(entity.arcana):entity.arcana.slice(0,1)}</span></span>
  // Safe neutral fallback for an edition without its own visual profile.
  return <span aria-hidden="true" className={'portrait neutral-mark' + (large ? ' big' : '')}>
    <CircleDot strokeWidth={1.5} /><span>{large ? arcana(entity.arcana) : entity.arcana.slice(0, 1)}</span>
  </span>
}

const symbols = [Swords, Crosshair, Flame, Snowflake, Zap, Wind, Orbit, Atom, Sun, Skull]
const longElements: Record<string, number> = {
  phys: 0, physical: 0, gun: 1, fire: 2, ice: 3, elec: 4, electric: 4, wind: 5, psy: 6,
  psychic: 6, psychokinesis: 6, nuke: 7, nuclear: 7, bless: 8, curse: 9,
}

export function ElementIcon({ element, size = 18 }: { element: string; size?: number }) {
  const kind = element.toLowerCase()
  const index = longElements[kind]
  const Icon = symbols[index] ?? ({
    slash: Sword, strike: Hammer, pierce: ArrowUpRight, light: Sun, dark: Skull, almighty: CircleDot,
    healing: Heart, heal: Heart, recovery: Heart, passive: Shield, support: Sparkles, ailment: MoonStar, special: Asterisk, innate: Sparkles, magatsuhi: Sun,
    thrust: ArrowUpRight, attack: Swords, water: Droplets, earth: Mountain, nerve: Activity, mind: Brain, almighty_special: Sparkles,
    one_hand_sword: Sword, two_hand_sword: Swords, spear: ArrowUpRight, axe: Hammer, whip: Wind, thrown: ArrowUpRight, arrow: ArrowUpRight,
    fist: Hammer, handgun: Crosshair, machine_gun: Crosshair, shotgun: Crosshair, rifle: Crosshair, technique: Sparkles, rush: Swords,
    blast: Flame, gravity: Orbit, expel: Sun, miracle: Sparkles, death: Skull, occult: MoonStar, prayer: Heart, normal: CircleDot,
  }[kind] ?? CircleDot)
  return <Icon className={'element e-' + (index ?? kind)} aria-hidden="true" strokeWidth={2.25} size={size} />
}

export function RecipePager({ page, onChange, busy = false }: { page: Pick<RecipePage, 'total' | 'offset' | 'limit' | 'next_offset'> & { recipes: readonly unknown[] }; onChange: (offset: number) => void; busy?: boolean }) {
  const { t } = useI18n()
  if (!page.total) return null
  return <div className="recipe-page-controls">
    <p role="status" className="muted">{t('fusion.recipePageRange', {
      first: page.recipes.length ? page.offset + 1 : 0, last: page.recipes.length ? page.offset + page.recipes.length : 0, total: page.total,
    })}</p>
    <nav aria-label={t('fusion.recipePages')} className="recipe-page-actions">
      <button type="button" className="button" disabled={busy || page.offset === 0}
        onClick={() => onChange(Math.max(0, page.offset - page.limit))}>{t('fusion.previousPage')}</button>
      <button type="button" className="button" disabled={busy || page.next_offset === null}
        onClick={() => { if (page.next_offset !== null) onChange(page.next_offset) }}>{t('fusion.nextPage')}</button>
    </nav>
  </div>
}

export function Marks(records: Entry[]) {
  const index = new Map(records.map(entry => [entry.kind + '/' + entry.entity, entry]))
  return (kind: Mark, name: string) => index.get(kind + '/' + name)
}
export type Lookup = ReturnType<typeof Marks>

export function Issue({ children }: { children: ReactNode }) {
  return children ? <p className="error" role="alert">{children}</p> : null
}
