"""Pinned private SMT IV Apocalypse source-profile validation, separate from IV."""
import hashlib
import json

EXPECTED_METADATA = {'default_persona':'Pixie','affinity_elements':['phys','gun','fire','ice','electric','force','light','dark'],'affinity_codes':{'-':'neutral','wk':'weak','rs':'resist','nu':'null','rp':'repel','ab':'drain'},'skill_elements':['phys','gun','fire','ice','electric','force','light','dark','almighty','healing','ailment','support','special','passive'],'features':{'traits':False,'treasures':False,'skill_cards':False,'heart_items':False,'theurgy':False},'source_only':[],'inheritance_scope':'native_level_only','source_id':'smt4a-metadata','max_ingredients':4,'smt4a_advanced':'stateful_v1'}
RULE_DIGEST='06367d7d2df8485616597b474924e6929735b1786facee4de2e37d8007085041'
ENTITY_DIGEST='253dc462a4a89a77129467f6056f5ceca05651149cabb4847562c8d7bd70b6fa'
SKILL_DIGEST='2ee55f7cc68caad8358f7672e2bb68a7e92d4852fdb0d41b8be04dcf11605ba4'
SPECIAL_DIGEST='7a9578501ce238259f02587b398e78827c2070748e0e239ef8752ed6a67a426a'

def _digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()

def validate_smt4a_metadata(metadata, *, entity_names=None, source_ids=None):
    if metadata != EXPECTED_METADATA or entity_names is not None and 'Pixie' not in entity_names or source_ids is not None and 'smt4a-metadata' not in source_ids:
        raise ValueError('Invalid Apocalypse edition metadata')
    return metadata

def validate_smt4a_runtime_rules(rules):
    if not isinstance(rules,dict) or _digest(rules)!=RULE_DIGEST:
        raise ValueError('Invalid or unreviewed Apocalypse rules')

def validate_smt4a_adapter_content(entities,skills,specials,rules):
    validate_smt4a_runtime_rules(rules)
    if (_digest(sorted(entities,key=lambda x:x['name']))!=ENTITY_DIGEST or _digest(sorted(skills,key=lambda x:x['name']))!=SKILL_DIGEST or _digest(sorted([{'result':r['result'],'ingredients':r['ingredients']} for r in specials],key=lambda x:x['result']))!=SPECIAL_DIGEST):
        raise ValueError('Invalid or unreviewed Apocalypse roster, skills or specials')

def validate_smt4a_content(data, skill_names):
    if set(data)!={'edition','entities','skills','sources','specials','rules'} or data['edition']!='smt4a':
        raise ValueError('Invalid Apocalypse snapshot shape')
    validate_smt4a_adapter_content(data['entities'],data['skills'],data['specials'],{k:v for k,v in data['rules'].items() if k!='source_id'})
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
    if set(skill_names)!={x['name'] for x in data['skills']}:raise ValueError('Unreviewed Apocalypse skill labels')
