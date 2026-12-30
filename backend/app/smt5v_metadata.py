"""Pinned private SMT V Vengeance source-profile validation, separate from original V."""
import hashlib
import json

EXPECTED_METADATA = {'default_persona':'Pixie','affinity_elements':['phys','fire','ice','electric','force','light','dark'],'affinity_codes':{'-':'neutral','wk':'weak','rs':'resist','nu':'null','rp':'repel','ab':'drain'},'skill_elements':['phys','fire','ice','electric','force','light','dark','almighty','ailment','healing','support','special','passive','innate','magatsuhi'],'features':{'traits':False,'treasures':False,'skill_cards':False,'heart_items':False,'theurgy':False},'source_only':[],'inheritance_scope':'native_level_only','source_id':'smt5v-metadata','max_ingredients':4,'smt5v_advanced':'stateful_v1'}
RULE_DIGEST='10043a76f56e447762398dc9bd30525a67e3dd3c1165f9a73f82f171046f2004'
ENTITY_DIGEST='5cd58ae156b69d6e230028406b99602e70656dc4b3e77082644bc211d2377986'
SKILL_DIGEST='9e5129d5aa412ce6e297e5a00ff57ddf69aa798260a3fe4caadd0a0687d26c2d'
SPECIAL_DIGEST='47fe8e3b86460e79fecb618219916713f5c6ad08886d5ecd23ec53ca24044286'

def _digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()

def validate_smt5v_metadata(metadata, *, entity_names=None, source_ids=None):
    if metadata != EXPECTED_METADATA or entity_names is not None and 'Pixie' not in entity_names or source_ids is not None and 'smt5v-metadata' not in source_ids:
        raise ValueError('Invalid Vengeance edition metadata')
    return metadata

def validate_smt5v_runtime_rules(rules):
    if not isinstance(rules,dict) or _digest(rules)!=RULE_DIGEST:
        raise ValueError('Invalid or unreviewed Vengeance rules')

def validate_smt5v_adapter_content(entities,skills,specials,rules):
    validate_smt5v_runtime_rules(rules)
    if (_digest(sorted(entities,key=lambda x:x['name']))!=ENTITY_DIGEST or _digest(sorted(skills,key=lambda x:x['name']))!=SKILL_DIGEST or _digest(sorted([{'result':r['result'],'ingredients':r['ingredients']} for r in specials],key=lambda x:x['result']))!=SPECIAL_DIGEST):
        raise ValueError('Invalid or unreviewed Vengeance roster, skills or specials')

def validate_smt5v_content(data, skill_names):
    if set(data)!={'edition','entities','skills','sources','specials','rules'} or data['edition']!='smt5v':
        raise ValueError('Invalid Vengeance snapshot shape')
    validate_smt5v_adapter_content(data['entities'],data['skills'],data['specials'],{k:v for k,v in data['rules'].items() if k!='source_id'})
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
    if set(skill_names)!={x['name'] for x in data['skills']}:raise ValueError('Unreviewed Vengeance skill labels')
