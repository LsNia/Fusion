import { msg, serverMessage, type Locale } from './i18n/messages'

export type Game = { id: string; title: string; series: string; available: boolean }
export const editionAssumptions = (game: string) => game === 'p5' || game === 'p5r'
  ? 'common.editionAssumptions' as const : undefined
export const editionScope = (game: string) => game === 'p3-fes'
  ? 'common.fesJourneyScope' as const : game === 'p3p' ? 'common.portableScope' as const
  : game === 'p2-is' ? 'common.p2IsScope' as const : game === 'p2-ep' ? 'common.p2EpScope' as const
  : game === 'p1-ps1' ? 'common.p1Ps1Scope' as const : game === 'p1-psp' ? 'common.p1PspScope' as const
  : game === 'p5s' ? 'common.p5sScope' as const : game === 'smt3' ? 'common.smt3Scope' as const : game === 'smt4' ? 'smt4.scopeIV' as const : game === 'smt4a' ? 'smt4.scopeA' as const : game === 'smt5' ? 'smt5.scope' as const : game==='smt5v'?'smt5v.scope' as const: undefined
export type P2PartyGrade = 'x' | 'w' | '-' | 's' | 'n'
export type P2ExtraSkill = { name: string; kind: 'mutation' | 'rumor' | 'fusion_spell'; source_id: string }
export type P2Details = {
  base_sp: number; physical_attack: number; physical_defense: number; magic_attack: number; magic_defense: number
  rank_growth: string; rank_exp: string; traits: string[]; party_affinity: Record<string, P2PartyGrade>
  return_item: string | null; subtype: string | null; extra_skills: P2ExtraSkill[]
  unknown_power: 'atk' | 'rec' | 'def' | 'sup' | 'rev' | 'spe' | null
}
export type P1Details = {
  base_sp: number; magic_attack: number; magic_defense: number; rank_growth: string
  party_affinity: Record<string, Exclude<P2PartyGrade, '-'>>
  return_item: string | null; subtype: string; inheritance_mask: string | null
}
export type StrikersDetails = { combo_skills: { name: string; source_id: string }[] }
export type Entity = {
  name: string
  name_ja?: string
  name_ja_source_id?: string
  arcana: string
  level: number
  stats: number[]
  elems: string[]
  skills: Record<string, number>
  inherits: string
  trait: string
  area: string
  floor?: string
  bonus_traits?: string[]
  condition: string
  dlc: boolean
  special: boolean
  treasure: boolean
  p2?: P2Details
  p1?: P1Details
  p5s?: StrikersDetails
  smt3?: { hp: number; mp: number }
  smt4?: { hp: number; mp: number; unlock_category?: string|null; alignment?: string; resist_values?: number[]; resist_flags?: number[]; ailments?: {value:number;flag:number}[]; evolution?: {result:string;level:number}|null }
  smt4a?: { hp: number; mp: number; potentials?: Record<string,number>; ailments?: Record<string,string>; resist_modifiers?: Record<string,number>|null }
  smt5?: { hp: number; mp: number; potentials?: Record<string,number>; ailments?: Record<string,string|null>; unlock_category?: string|null; magatsuhi?: (string|{kind:string;skill:string;requirements?:unknown})[]; essence?:unknown }
  smt5v?: { hp: number; mp: number; potentials?: Record<string,number>; ailments?: Record<string,string|null>; unlock_category?: string|null; magatsuhi?: {kind:string;skill:string;requirements?:unknown}[]; innate?:string|null; essence?:unknown }
  condition_source_ids?: string[]
  source_id: string
}
export type Skill = {
  name: string
  element: string
  effect: string
  cost: string
  source_id: string
  unique?: string
  transferable?: boolean
  smt4?: { rank?: number; native_only?: boolean; demon_inheritable?: boolean; flynn_inheritable?: boolean; mutation_allowed?: boolean }
  smt4a?: { rank?: number; native_only?: boolean; power?: number; min_hits?: number; max_hits?: number; accuracy?: number; critical?: number; smirk_effect?: unknown[] }
  smt5?: {rank?:number;native_only?:boolean;magatsuhi?:boolean;nahobino_only?:boolean}
  smt5v?: {rank?:number;native_only?:boolean;innate?:boolean;magatsuhi?:boolean;nahobino_only?:boolean}
}
export type Source = {
  id: string; url: string; status: string; imported: string; notes: string; conflicts: string
}
export type AffinityResponse = 'neutral' | 'weak' | 'resist' | 'null' | 'repel' | 'drain' | 'neutral_50'
  | 'weak_200' | 'weak_150' | 'neutral_100' | 'resist_75' | 'resist_50' | 'resist_25' | 'repel_50' | 'repel_100' | 'drain_100'
  | 'weak_300' | 'weak_175' | 'weak_125' | 'repel_200' | 'drain_50'
export function isWeakAffinity(response: AffinityResponse) {
  return ['weak', 'weak_200', 'weak_150', 'weak_300', 'weak_175', 'weak_125'].includes(response)
}
export function isResistantAffinity(response: AffinityResponse) {
  return ['resist', 'null', 'repel', 'drain', 'resist_75', 'resist_50', 'resist_25', 'repel_50', 'repel_100', 'drain_100', 'repel_200', 'drain_50'].includes(response)
}
type EditionFeatures = {
  traits: boolean; treasures: boolean; skill_cards: boolean; heart_items: boolean; theurgy: boolean
  fusion_forecast?: boolean; accidents?: boolean; randomized_inheritance?: boolean; fusion_spells?: boolean; weapon_fusion?: boolean
  tarot_summoning?: boolean; mutations?: boolean; negotiation?: boolean; return_items?: boolean; rumors?: boolean
  spell_card_fusion?: boolean; inheritance?: boolean; gems?: boolean
  strikers_fusion?: boolean; persona_points?: boolean; accumulated_power?: boolean; combos?: boolean
}
export type CatalogMetadata = {
  default_persona: string
  affinity_elements: string[]
  affinity_codes: Record<string, AffinityResponse>
  skill_elements: string[]
  features: EditionFeatures
  source_only: string[]
  max_ingredients?: number
  smt3_advanced?: 'stateful_v1'
  smt4_advanced?: 'stateful_v1'
  smt4a_advanced?: 'stateful_v1'
  smt5_advanced?: 'stateful_v1'
  smt5v_advanced?: 'stateful_v1'
  inheritance_scope: 'ordinary_native_donor' | 'native_rank_only' | 'native_level_only'
  mechanics?: 'tarot_summoning' | 'spell_card_fusion' | 'strikers_fusion' | 'stateful_demon_fusion'
  spell_cards_per_fusion?: number
  strikers_max_ingredients?: number
  stat_elements?: string[]
  learned_skill_basis?: 'rank' | 'level'
  platform_coverage?: { basis: 'title_reference'; crosschecked: string[]; port_specific_complete: false }
    | { basis: 'shared_core_with_port_overlay'; platform: 'ps1' | 'psp'; port_specific_complete: false }
  source_id: string
}
export type Catalog = { entities: Entity[]; skills: Skill[]; sources: Source[]; metadata?: CatalogMetadata }
export type EditionMetadata = Omit<CatalogMetadata, 'inheritance_scope' | 'source_id'> & {
  inheritance_scope: 'ordinary_native_donor' | 'p5_native_donor' | 'native_rank_only' | 'native_level_only'
  source_id?: string
}

export const isPersonaFive = (game: string) => game === 'p5' || game === 'p5r'
export const isTarotEdition = (game: string) => game === 'p2-is' || game === 'p2-ep'
export const isSpellCardEdition = (game: string) => game === 'p1-ps1' || game === 'p1-psp'
export const isStrikersEdition = (game: string) => game === 'p5s'
export const isSmt4Edition = (game: string) => game === 'smt4' || game === 'smt4a'
export const isSmt5Edition=(game:string)=>game==='smt5'||game==='smt5v'
type FusionCapabilities = { pagedRecipes: boolean; currentTripleLevels: boolean; maxIngredients: number }
const exactFusionCapabilities = {
  p5:  { pagedRecipes: false, currentTripleLevels: false, maxIngredients: 6 },
  p5r: { pagedRecipes: false, currentTripleLevels: false, maxIngredients: 6 },
  p3r: { pagedRecipes: false, currentTripleLevels: false, maxIngredients: 6 },
  p3:  { pagedRecipes: true, currentTripleLevels: true, maxIngredients: 6 },
  'p3-fes': { pagedRecipes: true, currentTripleLevels: true, maxIngredients: 6 },
  p3p: { pagedRecipes: true, currentTripleLevels: true, maxIngredients: 6 },
  p4g: { pagedRecipes: true, currentTripleLevels: true, maxIngredients: 12 },
  p4:  { pagedRecipes: true, currentTripleLevels: true, maxIngredients: 12 },
  smt3: { pagedRecipes: false, currentTripleLevels: false, maxIngredients: 2 },
} satisfies Record<string, FusionCapabilities>
// These transport capabilities are independent, even when two editions share
// the same HTTP shape. Mechanics and data remain edition-specific server-side.
export function fusionCapabilities(game: string): FusionCapabilities | undefined {
  return Object.prototype.hasOwnProperty.call(exactFusionCapabilities, game)
    ? exactFusionCapabilities[game as keyof typeof exactFusionCapabilities] : undefined
}
const p5AffinityElements = ['Phys', 'Gun', 'Fire', 'Ice', 'Elec', 'Wind', 'Psy', 'Nuke', 'Bless', 'Curse']
const p5AffinityCodes: Record<string, AffinityResponse> = {
  '-': 'neutral', wk: 'weak', rs: 'resist', nu: 'null', rp: 'repel', ab: 'drain',
}
const knownAffinityResponses = new Set(Object.values(p5AffinityCodes))
const featureKeys = ['traits', 'treasures', 'skill_cards', 'heart_items', 'theurgy'] as const
const goldenFeatureKeys = [...featureKeys, 'fusion_forecast', 'accidents'] as const
const originalP4FeatureKeys = [...goldenFeatureKeys, 'randomized_inheritance'] as const
const originalP3FeatureKeys = [...originalP4FeatureKeys, 'fusion_spells'] as const
const originalP3AffinityElements = ['slash', 'strike', 'pierce', 'fire', 'ice', 'electric', 'wind', 'light', 'dark', 'almighty']
const originalP3SkillElements = [...originalP3AffinityElements, 'ailment', 'healing', 'support', 'passive', 'special']
const originalP3SourceOnly = ['heart_items', 'accidents', 'randomized_inheritance', 'fusion_spells']
const fesPortableFeatureKeys = [...originalP3FeatureKeys, 'weapon_fusion'] as const
const fesSourceOnly = [...originalP3SourceOnly, 'weapon_fusion']
type LegacyP3Profile = {
  featureKeys: readonly (keyof EditionFeatures)[]
  sourceOnly: readonly string[]
  sourceId?: string
}
// The shared transport and array layout do not imply shared rules. Each new
// edition has its own source identity and precisely declared unmodeled scope.
const legacyP3Profiles: Record<'p3' | 'p3-fes' | 'p3p', LegacyP3Profile> = {
  p3: { featureKeys: originalP3FeatureKeys, sourceOnly: originalP3SourceOnly },
  'p3-fes': { featureKeys: fesPortableFeatureKeys, sourceOnly: fesSourceOnly, sourceId: 'p3-fes-metadata' },
  p3p: { featureKeys: fesPortableFeatureKeys, sourceOnly: [...fesSourceOnly, 'skill_cards'], sourceId: 'p3p-metadata' },
}
const exactList = (actual: readonly string[], expected: readonly string[]) =>
  actual.length === expected.length && actual.every((value, i) => value === expected[i])
const uniqueStrings = (values: unknown): values is string[] =>
  Array.isArray(values) && values.every(value => typeof value === 'string' && !!value) && new Set(values).size === values.length

const p2AffinityElements = ['slash', 'gun', 'strike', 'thrust', 'attack', 'fire', 'water', 'wind', 'earth', 'ice', 'electric', 'nuclear', 'light', 'dark', 'almighty', 'nerve', 'mind']
const p2SkillElements = [...p2AffinityElements, 'almighty_special', 'healing', 'support', 'ailment', 'special']
const p2AffinityCodes: Record<string, AffinityResponse> = {
  x: 'weak_200', w: 'weak_150', '-': 'neutral_100', T: 'resist_75', s: 'resist_50', S: 'resist_25',
  n: 'null', R: 'repel_50', r: 'repel_100', d: 'drain_100',
}
const p2Features: EditionFeatures = {
  traits: false, treasures: false, skill_cards: false, heart_items: false, theurgy: false,
  tarot_summoning: true, mutations: false, negotiation: false, fusion_spells: false, return_items: false, rumors: false,
}
const p2SourceOnly = ['skill_cards', 'fusion_spells', 'mutations', 'negotiation', 'return_items', 'rumors', 'port_specific_rules']
const p2StatElements = ['strength', 'vitality', 'dexterity', 'agility', 'luck']
const p2MajorArcana = ['Magician','Priestess','Empress','Emperor','Hierophant','Lovers','Chariot','Strength','Hermit','Fortune','Justice','Hanged','Death','Temperance','Devil','Tower','Star','Moon','Sun','Judgement','World','Fool']
const p2Profile = {
  'p2-is': { defaultPersona: 'Vulcanus', entries: 152, skills: 193, minor: ['Wand','Cup','Sword','Coin'], party: ['Tatsuya','Eikichi','Lisa','Maya','Yukino','Jun'] },
  'p2-ep': { defaultPersona: 'Maia', entries: 163, skills: 208, minor: ['Rod','Cup','Sword','Pentacle'], party: ['Maya','Ulala','Katsuya','Baofu','Nanjo','Elly','Tatsuya'] },
}
const p2ExtraKeys = ['base_sp','physical_attack','physical_defense','magic_attack','magic_defense','rank_growth','rank_exp','traits','party_affinity','return_item','subtype','extra_skills','unknown_power']
const nonnegative = (value: unknown) => typeof value === 'number' && Number.isSafeInteger(value) && value >= 0
const isStringList = (value: unknown): value is string[] => Array.isArray(value) && value.every(item => typeof item === 'string')
const nullableString = (value: unknown) => value === null || typeof value === 'string'
function resolveTarotMetadata(game: 'p2-is' | 'p2-ep', catalog: Catalog): EditionMetadata | undefined {
  const spec = catalog.metadata
  const profile = p2Profile[game]
  const sources = new Set(catalog.sources.map(source => source.id))
  const skills = new Set(catalog.skills.map(skill => skill.name))
  const arcanas = [...p2MajorArcana, ...profile.minor]
  const coverage = spec?.platform_coverage
  if (!spec || spec.mechanics !== 'tarot_summoning' || spec.inheritance_scope !== 'native_rank_only' ||
      spec.learned_skill_basis !== 'rank' || spec.max_ingredients !== 0 ||
      spec.default_persona !== profile.defaultPersona || !catalog.entities.some(entity => entity.name === spec.default_persona) ||
      spec.source_id !== game + '-metadata' || !sources.has(spec.source_id) ||
      !uniqueStrings(spec.stat_elements) || !exactList(spec.stat_elements, p2StatElements) ||
      !uniqueStrings(spec.affinity_elements) || !exactList(spec.affinity_elements, p2AffinityElements) ||
      !uniqueStrings(spec.skill_elements) || !exactList(spec.skill_elements, p2SkillElements) ||
      !spec.affinity_codes || Object.keys(spec.affinity_codes).length !== Object.keys(p2AffinityCodes).length ||
      Object.entries(p2AffinityCodes).some(([code, value]) => spec.affinity_codes[code] !== value) ||
      !spec.features || Object.keys(spec.features).length !== Object.keys(p2Features).length ||
      Object.entries(p2Features).some(([key, value]) => spec.features[key as keyof EditionFeatures] !== value) ||
      !uniqueStrings(spec.source_only) || !exactList(spec.source_only, p2SourceOnly) ||
      !coverage || coverage.basis !== 'title_reference' || coverage.port_specific_complete !== false ||
      !uniqueStrings(coverage.crosschecked) || !exactList(coverage.crosschecked, ['ps1','psp']) ||
      catalog.entities.length !== profile.entries || new Set(catalog.entities.map(entity => entity.name)).size !== profile.entries ||
      catalog.skills.length !== profile.skills || skills.size !== profile.skills ||
      catalog.skills.some(skill => !p2SkillElements.includes(skill.element)) ||
      arcanas.some(arcana => !catalog.entities.some(entity => entity.arcana === arcana))) return undefined
  for (const entity of catalog.entities) {
    const data = entity.p2
    if (!arcanas.includes(entity.arcana) || entity.special !== false || entity.treasure !== false ||
        !Array.isArray(entity.stats) || entity.stats.length !== 5 || !entity.stats.every(nonnegative) ||
        !Array.isArray(entity.elems) || entity.elems.length !== p2AffinityElements.length ||
        entity.elems.some(code => !Object.prototype.hasOwnProperty.call(p2AffinityCodes, code)) ||
        !entity.skills || Object.entries(entity.skills).some(([skill, rank]) => !skills.has(skill) || !Number.isInteger(rank) || rank < 1 || rank > 8) ||
        !data || Object.keys(data).length !== p2ExtraKeys.length || p2ExtraKeys.some(key => !Object.prototype.hasOwnProperty.call(data, key)) ||
        ![data.base_sp,data.physical_attack,data.physical_defense,data.magic_attack,data.magic_defense].every(nonnegative) ||
        typeof data.rank_growth !== 'string' || typeof data.rank_exp !== 'string' || !isStringList(data.traits) ||
        !data.party_affinity || Object.keys(data.party_affinity).length !== profile.party.length ||
        profile.party.some(name => !['x','w','-','s','n'].includes(data.party_affinity[name])) ||
        !nullableString(data.return_item) || !nullableString(data.subtype) ||
        data.subtype !== null && !p2SkillElements.includes(data.subtype) ||
        !Array.isArray(data.extra_skills) || data.extra_skills.some(extra => !extra || !skills.has(extra.name) ||
          !['mutation','rumor','fusion_spell'].includes(extra.kind) || !sources.has(extra.source_id)) ||
        (game === 'p2-is' ? data.unknown_power !== null : data.unknown_power !== null &&
          !['atk','rec','def','sup','rev','spe'].includes(data.unknown_power))) return undefined
  }
  return spec
}

const p1AffinityElements = ['one_hand_sword','two_hand_sword','spear','axe','whip','thrown','arrow','fist','handgun','machine_gun','shotgun','rifle','technique','rush',
  'fire','ice','wind','earth','electric','nuclear','blast','gravity','expel','miracle','death','curse','nerve','almighty']
const p1SkillElements = [...p1AffinityElements,'occult','bless','prayer','special','normal']
const p1AffinityCodes: Record<string, AffinityResponse> = {
  X:'weak_300', x:'weak_200', W:'weak_175', w:'weak_150', V:'weak_125', '-':'neutral_100',
  T:'resist_75', s:'resist_50', S:'resist_25', n:'null', R:'repel_50', r:'repel_100', Q:'repel_200', D:'drain_50', d:'drain_100',
}
const p1Features: EditionFeatures = {
  traits:false, treasures:false, skill_cards:false, heart_items:false, theurgy:false, spell_card_fusion:true,
  negotiation:false, inheritance:false, accidents:false, gems:false, return_items:false,
}
const p1SourceOnly = ['negotiation','inheritance','accidents','gems','return_items','port_specific_rules']
const p1Party = ['Naoya','Maki','Mark','Nanjo','Brown','Elly','Ayase','Yukino','Reiji']
const p1ExtraKeys = ['base_sp','magic_attack','magic_defense','rank_growth','party_affinity','return_item','subtype','inheritance_mask']
function resolveSpellMetadata(game: 'p1-ps1' | 'p1-psp', catalog: Catalog): EditionMetadata | undefined {
  const spec = catalog.metadata
  const psp = game === 'p1-psp'
  const coverage = spec?.platform_coverage
  const sources = new Set(catalog.sources.map(source => source.id))
  const skills = new Set(catalog.skills.map(skill => skill.name))
  if (!spec || spec.mechanics !== 'spell_card_fusion' || spec.inheritance_scope !== 'native_rank_only' ||
      spec.learned_skill_basis !== 'rank' || spec.max_ingredients !== 0 || spec.spell_cards_per_fusion !== 2 ||
      spec.default_persona !== 'Seimen Kongou' || !catalog.entities.some(entity => entity.name === spec.default_persona) ||
      spec.source_id !== game + '-metadata' || !sources.has(spec.source_id) ||
      !uniqueStrings(spec.stat_elements) || !exactList(spec.stat_elements, p2StatElements) ||
      !uniqueStrings(spec.affinity_elements) || !exactList(spec.affinity_elements, p1AffinityElements) ||
      !uniqueStrings(spec.skill_elements) || !exactList(spec.skill_elements, p1SkillElements) ||
      !spec.affinity_codes || Object.keys(spec.affinity_codes).length !== Object.keys(p1AffinityCodes).length ||
      Object.entries(p1AffinityCodes).some(([code, value]) => spec.affinity_codes[code] !== value) ||
      !spec.features || Object.keys(spec.features).length !== Object.keys(p1Features).length ||
      Object.entries(p1Features).some(([key, value]) => spec.features[key as keyof EditionFeatures] !== value) ||
      !uniqueStrings(spec.source_only) || !exactList(spec.source_only, p1SourceOnly) ||
      !coverage || coverage.basis !== 'shared_core_with_port_overlay' ||
      coverage.platform !== (psp ? 'psp' : 'ps1') || coverage.port_specific_complete !== false ||
      catalog.entities.length !== 100 || new Set(catalog.entities.map(entity => entity.name)).size !== 100 ||
      catalog.skills.length !== (psp ? 205 : 203) || skills.size !== catalog.skills.length ||
      catalog.skills.some(skill => !p1SkillElements.includes(skill.element)) ||
      p2MajorArcana.some(arcana => !catalog.entities.some(entity => entity.arcana === arcana))) return undefined
  let nativeLinks = 0
  for (const entity of catalog.entities) {
    const data = entity.p1
    if (!p2MajorArcana.includes(entity.arcana) || entity.special !== false || entity.treasure !== false ||
        !Array.isArray(entity.stats) || entity.stats.length !== 5 || !entity.stats.every(nonnegative) ||
        !Array.isArray(entity.elems) || entity.elems.length !== p1AffinityElements.length ||
        entity.elems.some(code => !Object.prototype.hasOwnProperty.call(p1AffinityCodes, code)) ||
        !entity.skills || Object.entries(entity.skills).some(([skill, rank]) => !skills.has(skill) || ![1,3,4,5,7,8].includes(rank)) ||
        !data || Object.keys(data).length !== p1ExtraKeys.length || p1ExtraKeys.some(key => !Object.prototype.hasOwnProperty.call(data, key)) ||
        ![data.base_sp,data.magic_attack,data.magic_defense].every(nonnegative) || typeof data.rank_growth !== 'string' ||
        !data.party_affinity || Object.keys(data.party_affinity).length !== p1Party.length ||
        p1Party.some(name => !['x','w','s','n'].includes(data.party_affinity[name])) ||
        !nullableString(data.return_item) || typeof data.subtype !== 'string' ||
        data.subtype !== '' && !p1SkillElements.includes(data.subtype) ||
        data.inheritance_mask !== null && (typeof data.inheritance_mask !== 'string' || !/^[ox-]{9}$/.test(data.inheritance_mask))) return undefined
    nativeLinks += Object.keys(entity.skills).length
  }
  return nativeLinks === (psp ? 526 : 519) ? spec : undefined
}

const p5sAffinityElements = ['phys','gun','fire','ice','electric','wind','psy','nuclear','bless','curse']
const p5sSkillElements = [...p5sAffinityElements,'almighty','ailment','healing','support','passive']
const p5sAffinityCodes: Record<string,AffinityResponse> = {
  w:'weak_125','-':'neutral_100',s:'resist_50',n:'null',r:'repel_100',d:'drain_100',
}
const p5sFeatures: EditionFeatures = {
  traits:false, treasures:false, skill_cards:false, heart_items:false, theurgy:false, strikers_fusion:true,
  inheritance:false, accidents:false, persona_points:false, accumulated_power:false, combos:false,
}
const p5sSourceOnly = ['skill_cards','combos','inheritance','accidents','persona_points','accumulated_power','party','enemy_only','jail_acquisition','unlock_conditions']
const p5sStatElements = ['strength','magic','endurance','agility','luck']
function resolveStrikersMetadata(catalog: Catalog): EditionMetadata | undefined {
  const spec=catalog.metadata
  const sources=new Set(catalog.sources.map(source=>source.id))
  const skills=new Set(catalog.skills.map(skill=>skill.name))
  const arcanas=p2MajorArcana.filter(arcana=>arcana!=='World')
  if(!spec||spec.mechanics!=='strikers_fusion'||spec.inheritance_scope!=='native_level_only'||
      spec.learned_skill_basis!=='level'||spec.max_ingredients!==0||spec.strikers_max_ingredients!==5||
      spec.default_persona!=='Arsene'||!catalog.entities.some(entity=>entity.name==='Arsene')||
      spec.source_id!=='p5s-metadata'||!sources.has(spec.source_id)||
      !uniqueStrings(spec.stat_elements)||!exactList(spec.stat_elements,p5sStatElements)||
      !uniqueStrings(spec.affinity_elements)||!exactList(spec.affinity_elements,p5sAffinityElements)||
      !uniqueStrings(spec.skill_elements)||!exactList(spec.skill_elements,p5sSkillElements)||
      !spec.affinity_codes||Object.keys(spec.affinity_codes).length!==Object.keys(p5sAffinityCodes).length||
      Object.entries(p5sAffinityCodes).some(([code,value])=>spec.affinity_codes[code]!==value)||
      !spec.features||Object.keys(spec.features).length!==Object.keys(p5sFeatures).length||
      Object.entries(p5sFeatures).some(([key,value])=>spec.features[key as keyof EditionFeatures]!==value)||
      !uniqueStrings(spec.source_only)||!exactList(spec.source_only,p5sSourceOnly)||
      catalog.entities.length!==67||new Set(catalog.entities.map(entity=>entity.name)).size!==67||
      catalog.skills.length!==215||skills.size!==215||
      catalog.skills.some(skill=>!p5sSkillElements.includes(skill.element)||skill.transferable!==false||!!skill.unique)||
      arcanas.some(arcana=>!catalog.entities.some(entity=>entity.arcana===arcana)))return undefined
  let nativeLinks=0
  const nativeNames=new Set<string>()
  for(const entity of catalog.entities){
    const data=entity.p5s
    if(!arcanas.includes(entity.arcana)||entity.treasure!==false||entity.dlc!==false||!!entity.inherits||!!entity.trait||
        !Array.isArray(entity.stats)||entity.stats.length!==5||!entity.stats.every(nonnegative)||
        !Array.isArray(entity.elems)||entity.elems.length!==10||
        entity.elems.some(code=>!Object.prototype.hasOwnProperty.call(p5sAffinityCodes,code))||
        !entity.skills||Object.entries(entity.skills).some(([skill,level])=>!skills.has(skill)||!Number.isInteger(level)||level<0||level>99)||
        !data||Object.keys(data).length!==1||!Array.isArray(data.combo_skills)||
        data.combo_skills.some(extra=>!extra||!skills.has(extra.name)||!sources.has(extra.source_id)))return undefined
    nativeLinks+=Object.keys(entity.skills).length
    Object.keys(entity.skills).forEach(name=>nativeNames.add(name))
  }
  return nativeLinks===360&&nativeNames.size===214?spec:undefined
}

// Legacy positional data belongs only to P5/P5R. Another edition's same-length
// affinity vector may have entirely different meanings, so metadata is required.
export function resolveEditionMetadata(game: string, catalog: Catalog): EditionMetadata | undefined {
  if (game === 'p2-is' || game === 'p2-ep') return resolveTarotMetadata(game, catalog)
  if (game === 'p1-ps1' || game === 'p1-psp') return resolveSpellMetadata(game, catalog)
  if (game === 'p5s') return resolveStrikersMetadata(catalog)
  if (isSmt5Edition(game)) {
    const spec=catalog.metadata
    const elements=['phys','fire','ice','electric','force','light','dark']
    if(!spec||(game==='smt5'?spec.smt5_advanced:spec.smt5v_advanced)!=='stateful_v1'||spec.source_id!==game+'-metadata'
      ||!catalog.sources.some(r=>r.id===spec.source_id)||!catalog.entities.some(e=>e.name===spec.default_persona)
      ||!uniqueStrings(spec.affinity_elements)||!exactList(spec.affinity_elements,elements)||!uniqueStrings(spec.skill_elements)
      ||Object.entries(p5AffinityCodes).some(([k,v])=>spec.affinity_codes[k]!==v)||featureKeys.some(k=>spec.features[k]!==false)
      ||!uniqueStrings(spec.source_only)||!Number.isInteger(spec.max_ingredients)||(spec.max_ingredients??0)<2||(spec.max_ingredients??0)>12
      ||catalog.entities.length!==(game==='smt5'?229:275)||new Set(catalog.entities.map(e=>e.name)).size!==catalog.entities.length
      ||catalog.entities.some(e=>!Number.isInteger(e.level)||e.level<1||e.level>99||e.stats.length!==5||!e.stats.every(nonnegative)||e.elems.length!==elements.length||!e[game==='smt5'?'smt5':'smt5v']||e.elems.some(c=>!Object.prototype.hasOwnProperty.call(spec.affinity_codes,c)))
      ||catalog.skills.some(r=>!spec.skill_elements.includes(r.element)))return undefined
    return spec
  }
  if (isSmt4Edition(game)) {
    const spec = catalog.metadata
    const max = game==='smt4a'?120:99
    const elements=['phys','gun','fire','ice','electric','force',...(game==='smt4'?['expel','death']:['light','dark'])]
    if (!spec || (game==='smt4'?spec.smt4_advanced:spec.smt4a_advanced)!=='stateful_v1' || spec.source_id!==game+'-metadata' || !catalog.sources.some(r=>r.id===spec.source_id)
        || !catalog.entities.some(e=>e.name===spec.default_persona) || !uniqueStrings(spec.affinity_elements)
        || !exactList(spec.affinity_elements,elements) || !uniqueStrings(spec.skill_elements)
        || Object.entries(p5AffinityCodes).some(([k,v])=>spec.affinity_codes[k]!==v)
        || featureKeys.some(k=>spec.features[k]!==false) || !uniqueStrings(spec.source_only)
        || !Number.isInteger(spec.max_ingredients) || (spec.max_ingredients??0)<2 || (spec.max_ingredients??0)>4
        || new Set(catalog.entities.map(e=>e.name)).size!==catalog.entities.length
        || catalog.entities.some(e=>!Number.isInteger(e.level)||e.level<1||e.level>max||e.stats.length!==5||!e.stats.every(nonnegative)||e.elems.length!==spec.affinity_elements.length||e.elems.some(c=>!Object.prototype.hasOwnProperty.call(spec.affinity_codes,c)))
        || catalog.skills.some(r=>!spec.skill_elements.includes(r.element))) return undefined
    return spec
  }
  if (game === 'smt3') {
    const spec = catalog.metadata
    const elements = ['phys','fire','ice','electric','force','expel','death','mind','nerve','curse']
    if (!spec || spec.default_persona !== 'Pixie' || spec.inheritance_scope !== 'native_level_only' ||
      spec.source_id !== 'smt3-metadata' || spec.max_ingredients !== 2 ||
      (spec.smt3_advanced !== undefined && spec.smt3_advanced !== 'stateful_v1') ||
      !exactList(spec.affinity_elements,elements) || !exactList(spec.skill_elements,[...elements,'almighty','healing','support','special','passive','negotiation']) ||
      Object.keys(spec.affinity_codes).length !== 6 || Object.entries(p5AffinityCodes).some(([k,v])=>spec.affinity_codes[k]!==v) ||
      featureKeys.some(k=>spec.features[k]!==false) || spec.source_only.length!==0 ||
      !catalog.sources.some(r=>r.id===spec.source_id) || catalog.entities.length!==183 ||
      !catalog.entities.some(r=>r.name==='Pixie') || catalog.skills.length!==252 ||
      catalog.skills.some(r=>r.transferable!==false||!spec.skill_elements.includes(r.element)) ||
      catalog.entities.some(r=>!r.smt3||!Number.isInteger(r.smt3.hp)||!Number.isInteger(r.smt3.mp)||r.elems.length!==10||
        r.elems.some(c=>!Object.prototype.hasOwnProperty.call(spec.affinity_codes,c)))) return undefined
    return spec
  }
  const capability = fusionCapabilities(game)
  if (!capability) return undefined
  if (catalog.metadata === undefined && isPersonaFive(game)) {
    return {
      default_persona: catalog.entities.some(entity => entity.name === 'Arsène') ? 'Arsène' : catalog.entities[0].name,
      affinity_elements: p5AffinityElements, affinity_codes: p5AffinityCodes,
      skill_elements: [...new Set(catalog.skills.map(skill => skill.element))],
      features: { traits: game === 'p5r', treasures: true, skill_cards: false, heart_items: false, theurgy: false },
      source_only: [], inheritance_scope: 'p5_native_donor',
    }
  }
  const spec = catalog.metadata
  if (spec?.mechanics === 'tarot_summoning' || spec?.mechanics === 'spell_card_fusion' || spec?.mechanics === 'strikers_fusion') return undefined
  const legacyP3 = Object.prototype.hasOwnProperty.call(legacyP3Profiles, game)
    ? legacyP3Profiles[game as keyof typeof legacyP3Profiles] : undefined
  const originalP4 = game === 'p4'
  const personaFour = originalP4 || game === 'p4g'
  const responses = personaFour ? new Set<AffinityResponse>([...knownAffinityResponses, 'neutral_50']) : knownAffinityResponses
  const requiredFeatures: readonly (keyof EditionFeatures)[] =
    legacyP3?.featureKeys ?? (originalP4 ? originalP4FeatureKeys : personaFour ? goldenFeatureKeys : featureKeys)
  if (!spec || !uniqueStrings(spec.affinity_elements) || !spec.affinity_elements.length ||
      !uniqueStrings(spec.skill_elements) || !spec.skill_elements.length ||
      !spec.affinity_codes || typeof spec.affinity_codes !== 'object' ||
      Object.values(spec.affinity_codes).some(code => !responses.has(code)) ||
      new Set(Object.values(spec.affinity_codes)).size !== responses.size ||
      !spec.features || requiredFeatures.some(key => typeof spec.features[key] !== 'boolean') ||
      capability.maxIngredients > 6 && spec.max_ingredients !== capability.maxIngredients ||
      spec.max_ingredients !== undefined && spec.max_ingredients !== capability.maxIngredients ||
      !uniqueStrings(spec.source_only) || !spec.source_only.every(key =>
        requiredFeatures.includes(key as keyof EditionFeatures) && spec.features[key as keyof EditionFeatures] === false) ||
      originalP4 && (originalP4FeatureKeys.some(key => spec.features[key] !== false) || spec.source_only.length !== 3 ||
        !['fusion_forecast', 'accidents', 'randomized_inheritance'].every(key => spec.source_only.includes(key))) ||
      legacyP3 && (spec.default_persona !== 'Orpheus' || spec.max_ingredients !== 6 ||
        !exactList(spec.affinity_elements, originalP3AffinityElements) || !exactList(spec.skill_elements, originalP3SkillElements) ||
        Object.keys(spec.affinity_codes).length !== Object.keys(p5AffinityCodes).length ||
        Object.entries(p5AffinityCodes).some(([code, value]) => spec.affinity_codes[code] !== value) ||
        Object.keys(spec.features).length !== legacyP3.featureKeys.length ||
        legacyP3.featureKeys.some(key => spec.features[key] !== false) ||
        spec.source_only.length !== legacyP3.sourceOnly.length ||
        !legacyP3.sourceOnly.every(key => spec.source_only.includes(key)) ||
        legacyP3.sourceId !== undefined && spec.source_id !== legacyP3.sourceId) ||
      spec.inheritance_scope !== 'ordinary_native_donor' ||
      !catalog.entities.some(entity => entity.name === spec.default_persona) ||
      !catalog.sources.some(source => source.id === spec.source_id) ||
      catalog.entities.some(entity => entity.elems.length !== spec.affinity_elements.length ||
        entity.elems.some((code, i) => !Object.prototype.hasOwnProperty.call(spec.affinity_codes, code) ||
          spec.affinity_codes[code] === 'neutral_50' && !['light', 'dark'].includes(spec.affinity_elements[i]))) ||
      catalog.skills.some(skill => !spec.skill_elements.includes(skill.element))) return undefined
  return spec
}
export type Recipe = {
  result: string; ingredients: string[]; kind: 'normal' | 'special' | 'treasure'; condition: string
}
// Dense original P3 and P4 normal/triangle indexes are paged; legacy editions keep arrays.
export type RecipePage = {
  recipes: Recipe[]; total: number; offset: number; limit: number; next_offset: number | null; basis: 'base_levels'
}
export type PreferredRecipe = { recipe: Recipe | null; eligible_total: number; basis: 'base_levels' }
export const recipePageSize = 100
export const hasPagedRecipes = (game: string) => fusionCapabilities(game)?.pagedRecipes === true
export const supportsCurrentTripleLevels = (game: string) => fusionCapabilities(game)?.currentTripleLevels === true
export const recipePath = (game: string, target: string, offset = 0) =>
  '/games/' + game + '/recipes?target=' + encodeURIComponent(target) +
    (hasPagedRecipes(game) ? '&offset=' + offset + '&limit=' + recipePageSize : '')

export function recipePageFrom(game: string, value: Recipe[] | RecipePage, offset = 0): RecipePage | undefined {
  if (!hasPagedRecipes(game)) return Array.isArray(value)
    ? { recipes: value, total: value.length, offset: 0, limit: value.length, next_offset: null, basis: 'base_levels' }
    : undefined
  if (!value || Array.isArray(value) || !Array.isArray(value.recipes) || value.basis !== 'base_levels' ||
      !Number.isInteger(value.total) || value.total < 0 ||
      !Number.isInteger(value.offset) || value.offset !== offset ||
      !Number.isInteger(value.limit) || value.limit < 1 || value.limit > 200 ||
      value.recipes.length > value.limit ||
      (value.offset >= value.total ? value.recipes.length !== 0 :
        value.recipes.length === 0 || value.offset + value.recipes.length > value.total) ||
      value.next_offset !== (value.offset + value.recipes.length < value.total ? value.offset + value.recipes.length : null)) return undefined
  return value
}
export async function fetchRecipePage(game: string, target: string, offset = 0) {
  const raw = await api<Recipe[] | RecipePage>(recipePath(game, target, offset))
  const page = recipePageFrom(game, raw, offset)
  if (!page) throw new ApiError(502, 'Invalid recipe page data.')
  return page
}
export type StrikersIngredient = { name: string; min_level: number }
export type StrikersRecipe = { result: string; ingredients: StrikersIngredient[]; condition: string | null; source_id: string }
export type StrikersRecipes = { target: string; recipes: StrikersRecipe[]; basis: 'verified_fixed_recipes' }
export type StrikersFuseRequest = { ingredients: string[]; current_levels?: (number | null)[]; target?: string }
export type StrikersLevelStatus = 'met' | 'missing' | 'unknown'
export type StrikersCheck = StrikersIngredient & { current_level: number | null; missing_levels: number | null }
export type StrikersMatch = { recipe: StrikersRecipe; level_status: StrikersLevelStatus; checks: StrikersCheck[] }
export type StrikersFuseResult = { status: 'matches' | 'no_verified_recipe'; recipes: StrikersMatch[]; basis: 'verified_fixed_recipes' }
export type StrikersOwned = { name: string; current_level: number | null }
export type StrikersPlanRequest = { target: string; owned: StrikersOwned[]; mode: PlanMode }
export type StrikersPlanNode = {
  id: number; persona: string; origin: 'owned' | 'acquire' | 'fusion'; base_level: number; required_level: number
  current_level: number | null; training_from_base: number; training_levels: number | null
  ingredients: number[]; recipe: StrikersRecipe | null; area: string | null
}
export type StrikersPlan = {
  target: string; mode: PlanMode; status: 'found' | 'already_owned' | 'no_verified_route' | 'incomplete'
  reason: 'progression_restricted' | 'source_limited' | 'search_limit' | null
  nodes: StrikersPlanNode[]; root_id: number | null; missing: number[]; operations: number; basis: 'verified_fixed_recipes'
}
export function validStrikersRecipe(recipe: StrikersRecipe, catalog: Catalog) {
  if (!recipe || !catalog.entities.some(entity => entity.name === recipe.result) ||
      !Array.isArray(recipe.ingredients) || recipe.ingredients.length < 2 || recipe.ingredients.length > 5 ||
      new Set(recipe.ingredients.map(ingredient => ingredient?.name)).size !== recipe.ingredients.length ||
      recipe.condition !== null && typeof recipe.condition !== 'string' ||
      !catalog.sources.some(source => source.id === recipe.source_id)) return false
  return recipe.ingredients.every(ingredient => {
    const entity = catalog.entities.find(item => item.name === ingredient?.name)
    return !!entity && Number.isInteger(ingredient.min_level) && ingredient.min_level >= entity.level && ingredient.min_level <= 99
  })
}
export type SpellCard = {
  name: string; name_ja: string | null; order: string; level: number
  transfers: string[]; areas: string[]; source_id: string
}
export type SpellTotem = { result: string; item: string; ingredients: string[] | null; source_id: string }
export type SpellCardCatalog = { cards: SpellCard[]; totems: SpellTotem[] }
export type SpellFusionRequest = { cards: [string, string]; totem?: string }
export type SpellFusionResult = {
  status: 'found' | 'not_applicable' | 'unverified'; cards: [string, string]; totem: string | null
  result: string | null; condition: string | null; source_id: string | null; basis: 'base_spell_cards'
}
export type SpellRecipe = SpellFusionResult & { status: 'found'; result: string; source_id: string }
export type SpellRecipePage = {
  recipes: SpellRecipe[]; total: number; offset: number; limit: number; next_offset: number | null
  basis: 'base_spell_cards'
}
export type SummoningMethod =
  | { kind: 'tarot'; arcana: string; count: number; material_card: string | null; condition: string | null; source_id: string }
  | { kind: 'story' | 'unknown'; condition: string; source_id: string }
  | { kind: 'mutation'; from: string; condition: string | null; source_id: string }
export type TarotMethod = Extract<SummoningMethod, { kind: 'tarot' }>
export type SummoningRequirements = { target: string; methods: SummoningMethod[] }
export type SummoningGoal = { target: string; tarot_count: number; free_count: number; material_cards: string[] }
export type SummoningPlan = SummoningRequirements & {
  arcana: string | null; required_tarot: number | null; direct_tarot_used: number | null
  free_tarot_used: number | null; missing_tarot: number | null; material_required: string | null
  material_present: boolean | null; status: 'card_requirements_met' | 'missing_cards' | 'not_applicable' | 'unverified'
  basis: 'card_requirements_only'
}
export type PlanMode = 'classic' | 'progression' 
export type BuildRouteReason = 'search_limit' | 'scope_limited' | 'skill_unavailable' | 'no_native_donor' | 'native_capacity' | 'no_route_in_model'
export type BuildRouteUnmetReason = BuildRouteReason | 'not_searched'
export type BuildRouteAssumption = 'species_marks_only' | 'native_training' | 'known_retained_skills_only' | 'documented_unlocks_assumed'
export type BuildRouteLimitation = 'other_acquisition_not_modeled' | 'fusion_bonus_levels_not_modeled' | 'save_conditions_not_verified'
  | 'capacity_lower_bound' | 'unverified_recipes_excluded' | 'randomized_selection_not_simulated' | 'level_variants_not_enumerated'
export type BuildRouteCapacity = {
  basis: 'occupied_known' | 'distinct_non_native_known' | 'distinct_eligible_known'
  input_occupied_count: number
  counted_skills: number
  result_innate_count: number
  conservative: boolean
}
export type BuildRouteNode = {
  id: number
  persona: string
  origin: 'owned' | 'acquire' | 'fusion'
  level: number
  initial_skills: string[]
  skills: string[]
  native: { skill: string; learned_at: number }[]
  transfers: { skill: string; from_id: number }[]
  ingredients: number[]
  recipe: Recipe | null
  capacity: number
  capacity_evidence: BuildRouteCapacity | null
}
export type BuildRouteRequest = { target: string; wanted: string[]; owned: string[]; mode: PlanMode }
export type BuildRouteResult = {
  status: 'found' | 'incomplete' | 'unsupported' | 'not_found'
  reason: BuildRouteReason | null
  target: string
  wanted: string[]
  achieved: string[]
  unmet: { skill: string; reason: BuildRouteUnmetReason }[]
  mode: PlanMode
  final_id: number | null
  nodes: BuildRouteNode[]
  operations: number
  missing: string[]
  selection: 'manual_eligibility' | 'randomized_eligibility'
  basis: 'base_recipes_actual_levels'
  scope: 'ordinary_native_donor'
  assumptions: BuildRouteAssumption[]
  limitations: BuildRouteLimitation[]
  sources: { url: string; label: string }[]
}
export type TreeProps = {
  game: string
  editionTitle: string
  initialMode: PlanMode
  target: Entity
  entities: Entity[]
  owned: string[]
  onSelect: (name: string) => void
  onSave: (owned: string[], mode: PlanMode) => void
  onGoal: () => void
  isGoal: boolean
}
export type Preferences = { theme?: 'game' | 'velvet'; sound?: boolean; volume?: number; game?: string; locale?: Locale }
export type User = { id: string | number; display_name: string; email: string; preferences: Preferences }
export type Mark = 'owned' | 'favorite' | 'pin' | 'goal'
export type SavedKind = 'plan' | 'build'
export type Payload = { skills?: string[]; owned?: string[]; mode?: PlanMode }
export type Entry = {
  id: string | number
  game: string
  kind: Mark | SavedKind
  entity: string
  title: string
  payload: Payload
  pinned: boolean
}
export type Toggle = (kind: Mark, name: string) => void
export type Save = (kind: SavedKind, payload: Payload, title: string) => Promise<void>

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message)
  }
}

function request(path: string, method: string, body?: unknown, expected?: User['id'], signal?: AbortSignal) {
  const headers: Record<string, string> = method === 'GET' ? {} : { 'Content-Type': 'application/json', 'X-Velvet': '1' }
  if (expected !== undefined) headers['X-Velvet-Expected-User'] = String(expected)
  const send = () => fetch('/api' + path, {
    method,
    credentials: 'same-origin',
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
    signal,
  })
  // Cookie-changing requests are ordered across tabs where the browser supports
  // Web Locks. The server-side account precondition remains mandatory for safety.
  return path.startsWith('/auth/') && navigator.locks
    ? navigator.locks.request('velvet-session-cookie', send)
    : send()
}

async function failure(response: Response) {
  const payload = await response.json().catch(() => null)
  const detail = payload && typeof payload === 'object' && typeof payload.detail === 'string' ? payload.detail : undefined
  return new ApiError(response.status, detail ?? 'Could not reach the server. Try again.')
}

// Share rotations only among requests with the same account precondition.
// Never swap the precondition during a retry, even if a different tab changed cookies.
let rotation: { key: string; task: Promise<void> } | undefined
let generation = 0

async function renew(expected?: User['id']) {
  const result = await request('/auth/refresh', 'POST', undefined, expected)
  if (!result.ok) throw await failure(result)
  generation++
}

async function refresh(expected: User['id'] | undefined, previous: number): Promise<void> {
  if (previous !== generation) return
  const key = expected === undefined ? '' : String(expected)
  if (rotation) {
    if (rotation.key === key) return rotation.task
    // A discovery request and a guarded request may overlap. Serialize them,
    // but do not inherit another identity's error or its precondition.
    try { await rotation.task } catch { /* Retry this scope below. */ }
    return refresh(expected, previous)
  }
  const task = renew(expected).finally(() => { rotation = undefined })
  rotation = { key, task }
  return task
}

export async function api<T>(path: string, method = 'GET', body?: unknown, expected?: User['id'], signal?: AbortSignal): Promise<T> {
  const previous = generation
  let response = await request(path, method, body, expected, signal)
  if (response.status === 401 && (path === '/me' || path === '/records' || path.startsWith('/records/'))) {
    await refresh(expected, previous)
    response = await request(path, method, body, expected, signal)
  }
  if (!response.ok) throw await failure(response)
  return response.status === 204 ? undefined as T : response.json()
}

export const message = (error: unknown) =>
  error instanceof ApiError ? serverMessage(error.message) : msg('error.network')

export const normalize = (text: string) =>
  text.trim().normalize('NFD').replace(/\p{M}/gu, '').replace(/[’']/g, '').toLowerCase()

export function byLevel(a: Entity, b: Entity) {
  return a.level - b.level || a.name.localeCompare(b.name, 'en')
}
