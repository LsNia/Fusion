"""Validation for the bounded SMT III Maniax/Chronicle shared-core profile."""
import hashlib
import json

EXPECTED_METADATA = {'default_persona': 'Pixie', 'affinity_elements': ['phys', 'fire', 'ice', 'electric', 'force', 'expel', 'death', 'mind', 'nerve', 'curse'], 'affinity_codes': {'-': 'neutral', 'wk': 'weak', 'rs': 'resist', 'nu': 'null', 'rp': 'repel', 'ab': 'drain'}, 'skill_elements': ['phys', 'fire', 'ice', 'electric', 'force', 'expel', 'death', 'mind', 'nerve', 'curse', 'almighty', 'healing', 'support', 'special', 'passive', 'negotiation'], 'features': {'traits': False, 'treasures': False, 'skill_cards': False, 'heart_items': False, 'theurgy': False}, 'source_only': [], 'inheritance_scope': 'native_level_only', 'source_id': 'smt3-metadata', 'max_ingredients': 2}
BASE_RULE_DIGEST = "6b7c3d37770bda79dcce1894c2ea8c5632012e8c700dc9988a49149023f9fda1"
RULE_DIGEST = "86e5c0e76f456000a8036ce3bf785952534b1fa828071c2503ec76b2ae08fc86"
ENTITY_DIGEST = "f501035306eb64114f0591ea3aa9402260a5565c67a4f1241873edb2d59254a9"
SKILL_DIGEST = "fe1ec9107800a3f5162bf42dad6d62fc1d485bd36c6b055835dbdf51c994eca0"
SPECIAL_DIGEST = "529676e282f689ae1db32cb8766d62374c0fe0fa4b42a1a15d24968ccb928dd2"

def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()

def validate_smt3_metadata(metadata, *, entity_names=None, source_ids=None):
    if metadata not in (EXPECTED_METADATA, {**EXPECTED_METADATA, "smt3_advanced": "stateful_v1"}) or entity_names is not None and "Pixie" not in entity_names or source_ids is not None and "smt3-metadata" not in source_ids:
        raise ValueError("Invalid SMT III metadata")
    return metadata

def validate_smt3_runtime_rules(rules):
    if not isinstance(rules, dict) or _digest(rules) not in (BASE_RULE_DIGEST, RULE_DIGEST):
        raise ValueError("Invalid or unreviewed SMT III rules")

def validate_smt3_adapter_content(entities, skills, specials, rules):
    validate_smt3_runtime_rules(rules)
    if (_digest(sorted(entities, key=lambda x:x["name"])) != ENTITY_DIGEST
        or _digest(sorted(skills, key=lambda x:x["name"])) != SKILL_DIGEST
        or _digest(sorted([{"result":r["result"], "ingredients":r["ingredients"]} for r in specials], key=lambda x:x["result"])) != SPECIAL_DIGEST):
        raise ValueError("Invalid or unreviewed SMT III roster, skills or specials")

def validate_smt3_content(data, skill_names):
    if set(data) != {"edition", "entities", "skills", "sources", "specials", "rules"}:
        raise ValueError("Invalid SMT III snapshot fields")
    validate_smt3_adapter_content(data["entities"], data["skills"], data["specials"], {k:v for k,v in data["rules"].items() if k != "source_id"})
    source_ids = {row["id"] for row in data["sources"]}
    def check_refs(value):
        if isinstance(value, dict):
            for key, child in value.items():
                if key == "source_id" and isinstance(child,str) and child not in source_ids:
                    raise ValueError("Missing SMT III advanced source")
                if key in {"source_ids", "sources"} and isinstance(child,list) and all(isinstance(x,str) for x in child):
                    if not set(child) <= source_ids:
                        raise ValueError("Missing SMT III advanced source")
                else:
                    check_refs(child)
        elif isinstance(value,list):
            for child in value: check_refs(child)
    for name in ("conditional","evolution_mitama","inheritance_advanced"):
        if name in data["rules"]: check_refs(data["rules"][name])
