import type { Entity, P2ExtraSkill, P2PartyGrade } from './api'
import { useI18n, type MessageKey } from './i18n'

const gradeKeys: Record<P2PartyGrade, MessageKey> = {
  x: 'p2.partyWorst', w: 'p2.partyBad', '-': 'p2.partyOrdinary', s: 'p2.partyGood', n: 'p2.partyBest',
}
const extraKeys: Record<P2ExtraSkill['kind'], MessageKey> = {
  mutation: 'p2.extraMutation', rumor: 'p2.extraRumor', fusion_spell: 'p2.extraFusionSpell',
}

export function P2DetailFields({ entity }: { entity: Entity }) {
  const { t, locale, school } = useI18n()
  const data = entity.p2
  if (!data) return null
  return <section className="p2-details" aria-label={t('p2.details')}>
    <div className="section-heading"><h2>{t('p2.details')}</h2></div>
    <dl className="p2-combat-stats">
      <div><dt>{t('p2.baseSp')}</dt><dd>{data.base_sp}</dd></div>
      <div><dt>{t('p2.physicalAttack')}</dt><dd>{data.physical_attack}</dd></div>
      <div><dt>{t('p2.physicalDefense')}</dt><dd>{data.physical_defense}</dd></div>
      <div><dt>{t('p2.magicAttack')}</dt><dd>{data.magic_attack}</dd></div>
      <div><dt>{t('p2.magicDefense')}</dt><dd>{data.magic_defense}</dd></div>
      <div><dt>{t('p2.rankGrowth')}</dt><dd>{data.rank_growth}</dd></div>
      <div><dt>{t('p2.rankExp')}</dt><dd>{data.rank_exp}</dd></div>
      {data.subtype && <div><dt>{t('p2.subtype')}</dt><dd>{school(data.subtype)}</dd></div>}
      {!!data.traits.length && <div><dt>{t('p2.sourceTraits')}</dt><dd>{data.traits.join(', ')}</dd></div>}
      {data.return_item && <div><dt>{t('p2.returnItem')}</dt><dd>{data.return_item}</dd></div>}
    </dl>
    <div className="section-heading"><h2>{t('p2.partyCompatibility')}</h2></div>
    <dl className="p2-party-affinity">
      {Object.entries(data.party_affinity).map(([name, grade]) => <div key={name} data-party-grade={grade}>
        <dt>{name}</dt><dd>{t(gradeKeys[grade])}</dd>
      </div>)}
    </dl>
    {(data.extra_skills.length > 0 || data.unknown_power) && <>
      <div className="section-heading"><h2>{t('p2.extraSkills')}</h2></div>
      <p className="muted">{t('p2.extraScopeHint')}</p>
      <ul className="p2-extras">
        {data.extra_skills.map((extra, i) => <li key={i} data-extra-kind={extra.kind}>
          <strong>{extra.name}</strong><span>{t(extraKeys[extra.kind])}</span>
        </li>)}
        {data.unknown_power && <li><strong>{t('p2.unknownPower')}</strong><span>{data.unknown_power}</span></li>}
      </ul>
    </>}
    {locale !== 'en' && <p className="muted">{t('common.sourceFallback')}</p>}
  </section>
}
