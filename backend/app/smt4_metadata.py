"""Exact source-bound original SMT IV profile (not SMT IV Apocalypse)."""
from hashlib import sha256
import json

EXPECTED_METADATA = {
    "default_persona":"Pixie",
    "affinity_elements":["phys","gun","fire","ice","electric","force","expel","death"],
    "affinity_codes":{"-":"neutral","wk":"weak","rs":"resist","nu":"null","rp":"repel","ab":"drain"},
    "skill_elements":["phys","gun","fire","ice","electric","force","expel","death","almighty","healing","ailment","support","special","passive"],
    "features":{"traits":False,"treasures":False,"skill_cards":False,"heart_items":False,"theurgy":False},
    "source_only":[],"inheritance_scope":"native_level_only","source_id":"smt4-metadata",
    "max_ingredients":4,"smt4_advanced":"stateful_v1",
}
RULE_DIGEST="055a6f1b2cff261df6377f3f4704defac85d10fbe2e8c131de315434af508aa8"
ENTITY_DIGEST="0d6f1fab95445c8e06c8618c43a77783991e1c1bef92fb4b618b5e93be68f710"
SKILL_DIGEST="6b33d18b165733f523f9cebd54223159445859c4edc589faa8ca4ffd05f439dc"
SPECIAL_DIGEST="cbecb0dd590771751e3b26235367042548b7875d82b10f2491037524f2dd8285"

def _digest(value):
    return sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest()

def validate_smt4_metadata(metadata, *, entity_names=None, source_ids=None):
    if (metadata != EXPECTED_METADATA or
        entity_names is not None and "Pixie" not in entity_names or
        source_ids is not None and "smt4-metadata" not in source_ids):
        raise ValueError("Invalid SMT IV metadata")
    return metadata

def validate_smt4_runtime_rules(rules):
    if not isinstance(rules,dict) or _digest(rules)!=RULE_DIGEST:
        raise ValueError("Invalid or unreviewed original SMT IV rules")

def validate_smt4_adapter_content(entities,skills,specials,rules):
    validate_smt4_runtime_rules(rules)
    if (_digest(sorted(entities,key=lambda x:x["name"]))!=ENTITY_DIGEST or
        _digest(sorted(skills,key=lambda x:x["name"]))!=SKILL_DIGEST or
        _digest(sorted(({"result":r["result"],"ingredients":r["ingredients"]}for r in specials),key=lambda x:x["result"]))!=SPECIAL_DIGEST):
        raise ValueError("Invalid or unreviewed original SMT IV catalogue")

def validate_smt4_content(data,skill_names):
    if set(data)!={"edition","entities","skills","sources","specials","rules"} or data["edition"]!="smt4":
        raise ValueError("Invalid original SMT IV snapshot fields")
    validate_smt4_adapter_content(data["entities"],data["skills"],data["specials"],{
        k:v for k,v in data["rules"].items() if k!="source_id"})
    source_ids={r["id"]for r in data["sources"]}
    if skill_names!={r["name"]for r in data["skills"]}:
        raise ValueError("Invalid SMT IV skill names")
    validate_smt4_metadata(data["rules"]["metadata"],entity_names={r["name"]for r in data["entities"]},source_ids=source_ids)
    def refs(value):
        if isinstance(value,dict):
            for key,child in value.items():
                if key in {"source_id","name_ja_source_id"} and isinstance(child,str):
                    if child not in source_ids: raise ValueError("Missing SMT IV source reference")
                elif key in {"source_ids","condition_source_ids"} and isinstance(child,list):
                    if not set(child)<=source_ids: raise ValueError("Missing SMT IV sources")
                else: refs(child)
        elif isinstance(value,list):
            for child in value: refs(child)
    for k in ("entities","skills","specials","rules"): refs(data[k])
