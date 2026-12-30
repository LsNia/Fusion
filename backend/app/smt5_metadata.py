"""Pinned private SMT V (2021) source-profile validation, separate from IV."""
import hashlib
import json

EXPECTED_METADATA = {'default_persona': 'Pixie', 'affinity_elements': ['phys', 'fire', 'ice', 'electric', 'force', 'light', 'dark'], 'affinity_codes': {'-': 'neutral', 'wk': 'weak', 'rs': 'resist', 'nu': 'null', 'rp': 'repel', 'ab': 'drain'}, 'skill_elements': ['phys', 'fire', 'ice', 'electric', 'force', 'light', 'dark', 'almighty', 'healing', 'ailment', 'support', 'special', 'passive'], 'features': {'traits': False, 'treasures': False, 'skill_cards': False, 'heart_items': False, 'theurgy': False}, 'source_only': [], 'inheritance_scope': 'native_level_only', 'source_id': 'smt5-metadata', 'max_ingredients': 4, 'smt5_advanced': 'stateful_v1'}
RULE_DIGEST='eefba4a420dbc53eb0e939e0d5123a2b0a417270a1e01a6d703ff71e5f3aeb78'
ENTITY_DIGEST='0f9f427a7b96660443693e0d2f28e9a9c12ce360366ccac450077c48e01aaccc'
SKILL_DIGEST='a516ea2323c5c9756c3adf53b2e1be30362232109a0b014f863a092cd1c0dee7'
SPECIAL_DIGEST='ae66f0d5b51647878c34d5c93afca6b205c7284bae87a372337f487a4691fef5'


def _digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()

def validate_smt5_metadata(metadata, *, entity_names=None, source_ids=None):
    if metadata != EXPECTED_METADATA or entity_names is not None and 'Pixie' not in entity_names or source_ids is not None and 'smt5-metadata' not in source_ids:
        raise ValueError('Invalid original SMT V edition metadata')
    return metadata

def validate_smt5_runtime_rules(rules):
    if not isinstance(rules,dict) or _digest(rules)!=RULE_DIGEST:
        raise ValueError('Invalid or unreviewed original SMT V rules')

def validate_smt5_adapter_content(entities,skills,specials,rules):
    validate_smt5_runtime_rules(rules)
    if (_digest(sorted(entities,key=lambda x:x['name']))!=ENTITY_DIGEST or _digest(sorted(skills,key=lambda x:x['name']))!=SKILL_DIGEST or _digest(sorted([{'result':r['result'],'ingredients':r['ingredients']} for r in specials],key=lambda x:x['result']))!=SPECIAL_DIGEST):
        raise ValueError('Invalid or unreviewed original SMT V roster, skills or specials')

def validate_smt5_content(data, skill_names):
    if set(data)!={'edition','entities','skills','sources','specials','rules'} or data['edition']!='smt5':
        raise ValueError('Invalid original SMT V snapshot shape')
    validate_smt5_adapter_content(data['entities'],data['skills'],data['specials'],{k:v for k,v in data['rules'].items() if k!='source_id'})
    refs={s['id'] for s in data['sources']}
    def walk(v):
        if isinstance(v,dict):
            for k,x in v.items():
                if k in ('source_id','name_ja_source_id') and isinstance(x,str) and x not in refs:raise ValueError('Missing source')
                if k in ('condition_source_ids','source_ids') and (not isinstance(x,list) or not set(x)<=refs):raise ValueError('Missing source list')
                if k!='sources': walk(x)
        elif isinstance(v,list):
            for x in v: walk(x)
    walk(data)
    if set(skill_names)!={x['name'] for x in data['skills']}:raise ValueError('Unreviewed original SMT V skill labels')
