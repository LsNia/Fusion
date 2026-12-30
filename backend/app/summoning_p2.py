"""Persona 2 acquisition requirements, not a Persona fusion engine.

Innocent Sin and Eternal Punishment each use their own verified title-level
base catalog. The two PS1/PSP releases have port differences, and the title
catalog does not certify every per-port value or unlock.

Sources for the common card mechanic:
* IS publisher manual https://p2is.ghostlight.uk.com/manuals/P2IS-UK-Manual.pdf#page=24
* EP original PS1 manual, Summoning and Tarot Card sections.
* IS PS/PSP guide https://kouryakutsushin.com/persona2/persona-summon.htm
* EP PS/PSP guide https://w.atwiki.jp/persona2batsu/pages/89.html and /158.html
* Original EP PS1 Yushiro FAQ 11280; PSP EP Sayucchi guide.
Exact positive Tarot counts and conditions are stored with edition-specific
source IDs, never inferred from level. Blank Free Tarot can be painted by the
Demon Artist one-for-one into the required Arcana, except Fool. The plan
only accounts for explicitly reported card holdings and a required Material
Card. It is not a game-state/level eligibility check; the sources disagree
on the exact party-level reference. Stock space, character compatibility,
story, mutation unlocks, negotiation and RNG are not simulated. Story gifts,
enhanced forms, mutation candidates and unresolved methods are shown as
source-backed information, never converted into fake zero-card recipes.
"""
from copy import deepcopy
from typing import Literal, TypedDict


class TarotMethod(TypedDict):
    kind: Literal['tarot']
    arcana: str
    count: int
    material_card: str | None
    condition: str | None
    source_id: str


class StoryMethod(TypedDict):
    kind: Literal['story']
    condition: str
    source_id: str


class UnknownMethod(TypedDict):
    kind: Literal['unknown']
    condition: str
    source_id: str


MutationMethod = TypedDict('MutationMethod', {
    'kind': Literal['mutation'], 'from': str, 'condition': str | None, 'source_id': str,
})
SummoningMethod = TarotMethod | StoryMethod | MutationMethod | UnknownMethod


class SummoningRequirements(TypedDict):
    target: str
    methods: list[SummoningMethod]


class SummoningPlan(SummoningRequirements):
    arcana: str | None
    required_tarot: int | None
    direct_tarot_used: int | None
    free_tarot_used: int | None
    missing_tarot: int | None
    material_required: str | None
    material_present: bool | None
    status: Literal['card_requirements_met','missing_cards','not_applicable','unverified']
    basis: Literal['card_requirements_only']


_MAJOR_ARCANA=frozenset((
    'Fool','Magician','Priestess','Empress','Emperor','Hierophant','Lovers',
    'Chariot','Strength','Hermit','Fortune','Justice','Hanged','Death',
    'Temperance','Devil','Tower','Star','Moon','Sun','Judgement','World',
))
_METHOD_KEYS={
    'tarot':{'kind','arcana','count','material_card','condition','source_id'},
    'story':{'kind','condition','source_id'},
    'mutation':{'kind','from','condition','source_id'},
    'unknown':{'kind','condition','source_id'},
}


def _text(value):
    return isinstance(value,str) and bool(value.strip())


def _optional_text(value):
    return value is None or _text(value)


class _Persona2Summoning:
    """Common verified card arithmetic, separate title data and identifiers."""
    edition: str
    label: str
    entity_count: int
    default_persona: str
    minor_arcana: frozenset[str]

    def __init__(self,entities:list[dict],skills:list[dict],specials:list[dict],rules:dict):
        self.by_name={row['name']:row for row in entities}
        meta=rules.get('metadata')
        if (set(rules) not in ({'metadata','summoning'},{'metadata','summoning','source_id'})
                or not isinstance(meta,dict) or specials!=[]
                or meta.get('mechanics')!='tarot_summoning'
                or meta.get('learned_skill_basis')!='rank'
                or meta.get('inheritance_scope')!='native_rank_only'
                or type(meta.get('max_ingredients'))is not int or meta['max_ingredients']!=0
                or meta.get('source_id')!=self.edition+'-metadata'
                or meta.get('default_persona')!=self.default_persona
                or self.default_persona not in self.by_name
                or len(entities)!=self.entity_count or len(self.by_name)!=self.entity_count
                or {row['arcana']for row in entities}!=_MAJOR_ARCANA|self.minor_arcana
                or any(row.get('special')is not False or row.get('treasure')is not False
                       for row in entities)):
            raise ValueError(f'{self.label} requires its own tarot summoning data.')
        raw=rules.get('summoning')
        if not isinstance(raw,dict) or raw.keys()!=self.by_name.keys():
            raise ValueError(f'Invalid {self.label} summoning requirements.')
        verified_materials=set()
        methods={}
        for target,rows in raw.items():
            if not isinstance(rows,list) or not rows:
                raise ValueError(f'Invalid {self.label} summoning requirements.')
            seen=set()
            tarot_seen=False
            for method in rows:
                if not isinstance(method,dict):
                    raise ValueError(f'Invalid {self.label} summoning method.')
                kind=method.get('kind')
                if (not isinstance(kind,str) or kind not in _METHOD_KEYS
                        or method.keys()!=_METHOD_KEYS[kind]
                        or not _text(method.get('source_id'))):
                    raise ValueError(f'Invalid {self.label} summoning method.')
                if kind=='tarot':
                    material=method['material_card']; count=method['count']
                    if (tarot_seen or method['arcana']!=self.by_name[target]['arcana']
                            or method['arcana'] not in _MAJOR_ARCANA
                            or type(count)is not int or not 1<=count<=999
                            or not _optional_text(material) or not _optional_text(method['condition'])):
                        raise ValueError(f'Invalid {self.label} Tarot requirements.')
                    tarot_seen=True
                    if material is not None:verified_materials.add(material)
                elif kind=='mutation':
                    if (not _text(method['from']) or method['from']==target
                            or method['from'] not in self.by_name
                            or not _optional_text(method['condition'])):
                        raise ValueError(f'Invalid {self.label} mutation source.')
                elif not _text(method['condition']):
                    raise ValueError(f'Invalid {self.label} acquisition condition.')
                # All fields are scalar validated above; reject identical rows.
                fingerprint=tuple(sorted(method.items()))
                if fingerprint in seen:
                    raise ValueError(f'Duplicate {self.label} acquisition method.')
                seen.add(fingerprint)
            methods[target]=deepcopy(rows)
        self._methods=methods
        self.material_cards=frozenset(verified_materials)

    def requirements(self,target:str)->SummoningRequirements:
        if not isinstance(target,str) or target not in self.by_name:
            raise ValueError('Unknown Persona in this edition.')
        # Keep snapshot immutable even if a caller mutates a prior response.
        return {'target':target,'methods':deepcopy(self._methods[target])}

    def plan(self,target:str,tarot_count:int,free_count:int,material_cards:set[str])->SummoningPlan:
        """Account for cards only; never assert that a Persona is summonable."""
        req=self.requirements(target)
        if (type(tarot_count)is not int or not 0<=tarot_count<=999
                or type(free_count)is not int or not 0<=free_count<=999
                or not isinstance(material_cards,(set,frozenset))
                or not material_cards<=self.material_cards):
            raise ValueError('Invalid request data.')
        method=next((m for m in req['methods'] if m['kind']=='tarot'),None)
        if method is None:
            # Unknown source quantity can never be treated as 0. A known
            # story gift or mutation candidate has no modeled card arithmetic.
            status='unverified' if any(m['kind']=='unknown'for m in req['methods'])else 'not_applicable'
            return {**req,'arcana':None,'required_tarot':None,'direct_tarot_used':None,
                    'free_tarot_used':None,'missing_tarot':None,'material_required':None,
                    'material_present':None,'status':status,'basis':'card_requirements_only'}
        cost=method['count']
        direct=min(cost,tarot_count)
        free=0 if method['arcana']=='Fool'else min(free_count,cost-direct)
        missing=cost-direct-free
        material=method['material_card']
        present=None if material is None else material in material_cards
        status='missing_cards' if missing or present is False else 'card_requirements_met'
        return {**req,'arcana':method['arcana'],'required_tarot':cost,'direct_tarot_used':direct,
                'free_tarot_used':free,'missing_tarot':missing,'material_required':material,
                'material_present':present,'status':status,'basis':'card_requirements_only'}


class InnocentSinSummoning(_Persona2Summoning):
    """Persona 2: Innocent Sin title-level catalog acquisition."""
    edition='p2-is'
    label='Persona 2 Innocent Sin'
    entity_count=152
    default_persona='Vulcanus'
    minor_arcana=frozenset(('Wand','Cup','Sword','Coin'))


class EternalPunishmentSummoning(_Persona2Summoning):
    """Persona 2: Eternal Punishment title-level catalog acquisition."""
    edition='p2-ep'
    label='Persona 2 Eternal Punishment'
    entity_count=163
    default_persona='Maia'
    minor_arcana=frozenset(('Rod','Cup','Sword','Pentacle'))

