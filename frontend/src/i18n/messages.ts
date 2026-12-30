import { en, type MessageKey, type Messages } from './en'
import { ru } from './ru'
import { ja } from './ja'
import { ko } from './ko'

export type { MessageKey } from './en'
export const locales = ['en', 'ru', 'ja', 'ko'] as const
export type Locale = typeof locales[number]
export const languageNames: Record<Locale, string> = { en: 'English', ru: 'Русский', ja: '日本語', ko: '한국어' }
export const guestLocaleKey = 'velvet-locale'
const dictionaries: Record<Locale, Messages> = { en, ru, ja, ko }

export type Values = Record<string, string | number | MessageRef>
export type MessageRef = { key: MessageKey; values?: Values; following?: MessageRef[] }
export const msg = (key: MessageKey, values?: Values, following?: MessageRef[]): MessageRef => ({ key, values, following })

export function isLocale(value: unknown): value is Locale {
  return typeof value === 'string' && (locales as readonly string[]).includes(value)
}
function supportedBrowserLanguage(value: unknown): Locale | undefined {
  if (typeof value !== 'string') return undefined
  try {
    // Canonicalize a valid language tag (e.g. RU-ru, ja-JP or ko-KR).
    // Malformed tags and languages we do not support are ignored.
    const primary = Intl.getCanonicalLocales(value)[0]?.split('-')[0].toLowerCase()
    return isLocale(primary) ? primary : undefined
  } catch { return undefined }
}
function browserLocale(): Locale {
  try {
    const languages = navigator.languages
    if (Array.isArray(languages)) {
      for (const language of languages) {
        const supported = supportedBrowserLanguage(language)
        if (supported) return supported
      }
    }
  } catch { /* A denied browser property must not prevent the fallback. */ }
  try { return supportedBrowserLanguage(navigator.language) ?? 'en' } catch { return 'en' }
}
export function readGuestLocale(): Locale {
  try {
    const saved = localStorage.getItem(guestLocaleKey)
    if (isLocale(saved)) return saved
  } catch { /* Infer a language even if persistent storage is unavailable. */ }
  // Inference is not an explicit preference. Never save it automatically.
  return browserLocale()
}
export function persistGuestLocale(locale: Locale) {
  try { localStorage.setItem(guestLocaleKey, locale) } catch { /* Runtime choice still works. */ }
}

export function translate(locale: Locale, value: MessageKey | MessageRef, values?: Values): string {
  const ref = typeof value === 'string' ? msg(value, values) : value
  const template = dictionaries[locale][ref.key]
  const rendered = template.replace(/\{([a-zA-Z0-9_]+)\}/g, (original, name: string) => {
    const value = ref.values?.[name]
    return value === undefined ? original : typeof value === 'object' ? translate(locale, value) : String(value)
  })
  return ref.following?.length ? [rendered, ...ref.following.map(item => translate(locale, item))].join(' ') : rendered
}

const knownErrors = new Map(Object.entries(en).filter(([key]) => key.startsWith('error.') && key !== 'error.serverDetail')
  .map(([key, value]) => [value, key as MessageKey]))
export function serverMessage(detail: string): MessageRef {
  const key = knownErrors.get(detail as (typeof en)[MessageKey])
  return key ? msg(key) : msg('error.serverUnavailable')
}

type NamedPersona = { name: string; name_ja?: string }
const schoolKeys: Record<string, string> = {
  phys: 'phys', physical: 'phys', gun: 'gun', fire: 'fire', ice: 'ice', elec: 'electric', electric: 'electric',
  wind: 'wind', psy: 'psy', psychic: 'psy', psychokinesis: 'psy', nuke: 'nuclear', nuclear: 'nuclear',
  bless: 'bless', curse: 'curse', almighty: 'almighty', healing: 'healing', heal: 'healing',
  recovery: 'healing', ailment: 'ailment', passive: 'passive', support: 'support', trait: 'trait', innate:'innate', magatsuhi:'magatsuhi',
  slash: 'slash', strike: 'strike', pierce: 'pierce', light: 'light', dark: 'dark', special: 'special',
  force:'force', negotiation:'negotiation', thrust: 'thrust', attack: 'attack', water: 'water', earth: 'earth', nerve: 'nerve', mind: 'mind', almighty_special: 'almighty_special',
  one_hand_sword:'one_hand_sword', two_hand_sword:'two_hand_sword', spear:'spear', axe:'axe', whip:'whip', thrown:'thrown', arrow:'arrow', fist:'fist', handgun:'handgun', machine_gun:'machine_gun', shotgun:'shotgun', rifle:'rifle', technique:'technique', rush:'rush', blast:'blast', gravity:'gravity', expel:'expel', miracle:'miracle', death:'death', occult:'occult', prayer:'prayer', normal:'normal',
}
const canonicalAffinityLabels: Record<string, string> = {
  phys: 'Phys', physical: 'Phys', slash: 'Slash', strike: 'Strike', pierce: 'Pierce', fire: 'Fire', ice: 'Ice', electric: 'Elec',
  wind: 'Wind', light: 'Light', dark: 'Dark', almighty: 'Almighty', nuclear: 'Nuke', psy: 'Psy', bless: 'Bless',
  force:'Force', thrust: 'Thrust', attack: 'Attack', water: 'Water', earth: 'Earth', nerve: 'Nerve', mind: 'Mind', gun: 'Gun',
  one_hand_sword:'OneHandSword', two_hand_sword:'TwoHandSword', spear:'Spear', axe:'Axe', whip:'Whip', thrown:'Thrown', arrow:'Arrow', fist:'Fist', handgun:'Handgun', machine_gun:'MachineGun', shotgun:'Shotgun', rifle:'Rifle', technique:'Technique', rush:'Rush', blast:'Blast', gravity:'Gravity', expel:'Expel', miracle:'Miracle', death:'Death', curse:'Curse',
}

const nocturneLabels: Partial<Record<MessageKey,MessageKey>> = {
  'catalog.arcana':'smt3.race','catalog.allArcana':'smt3.allRaces',
  'common.persona':'smt3.demon','common.selectPersona':'smt3.selectDemon',
  'common.countPersonas':'smt3.countDemons','catalog.index':'smt3.index','catalog.indexHeading':'smt3.index',
  'catalog.search':'smt3.search','catalog.searchPlaceholder':'smt3.searchPlaceholder',
  'catalog.allPersonas':'smt3.allDemons','catalog.noMatches':'smt3.noMatches','tree.targetPersona':'smt3.targetDemon','fusion.recipeTarget':'smt3.targetDemon',
}
export function localeTools(locale: Locale, game?: string) {
  const t = (value: MessageKey | MessageRef, values?: Values) =>
    translate(locale, (game==='smt4'||game==='smt4a'||game==='smt5'||game==='smt5v')&&value==='source.recordSources'?'smt4.recordSources':game?.startsWith('smt') && typeof value === 'string' ? nocturneLabels[value] ?? value : value, values)
  const term = (prefix: string, value: string) => {
    const key = (prefix + '.' + value) as MessageKey
    return Object.prototype.hasOwnProperty.call(en, key) ? t(key) : value
  }
  const persona = (entity: NamedPersona) => locale === 'ja' && entity.name_ja ? entity.name_ja : entity.name
  const personaLabel = (entity: NamedPersona) => {
    const display = persona(entity)
    return display === entity.name ? display : display + ' (' + entity.name + ')'
  }
  return {
    locale, t, persona, personaLabel,
    arcana: (value: string) => term('arcana', value),
    element: (value: string) => term('element', canonicalAffinityLabels[value] ?? value),
    school: (value: string) => schoolKeys[value.toLowerCase()] ? term('school', schoolKeys[value.toLowerCase()]) : value,
    recipeKind: (value: string) => term('recipe', value),
    recordKind: (value: string) => term('record', value),
    sourceStatus: (value: string) => term('source', value),
  }
}
export type LocaleTools = ReturnType<typeof localeTools>
