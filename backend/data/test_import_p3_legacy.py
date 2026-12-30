'''Offline edition-isolated FES Journey and Portable data checks.'''
import hashlib
import json
from collections import Counter
from copy import deepcopy
from unittest import TestCase
from . import import_p3_legacy as legacy

EXPECTED={
    "p3-fes":(169,255,1022,14,"25cfa3fdbec2497a3c68fdf165837a1d3e613d89cfeb695071cb415e9ae75ae9"),
    "p3p":(173,251,1050,15,"738bc115cbcfb84a0714254e0d592f9a3156bd41a2a3d8ceafa2bc3b4c9ab579"),
}

class JourneyPortableImportTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw={e:legacy.inputs(e) for e in EXPECTED}
        cls.snapshots={e:legacy.build(cls.raw[e],e) for e in EXPECTED}
        cls.entities={e:{r["name"]:r for r in x["entities"]} for e,x in cls.snapshots.items()}
        cls.skills={e:{r["name"]:r for r in x["skills"]} for e,x in cls.snapshots.items()}

    def test_exact_offline_bytes(self):
        for e,(rows,skills,links,sources,digest) in EXPECTED.items():
            x=self.snapshots[e];p=legacy.DIR/(e+".json")
            self.assertEqual(p.read_text("utf8"),json.dumps(x,ensure_ascii=False,indent=2)+"\n")
            self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(),digest)
            self.assertEqual(x["edition"],e)
            self.assertEqual((len(x["entities"]),len(x["skills"]),sum(len(v["skills"]) for v in x["entities"]),len(x["specials"]),len(x["sources"])),(rows,skills,links,21,sources))
            self.assertEqual(sum(v["status"]=="Conflicting" for v in x["sources"]),5)

    def test_exact_own_roster_values(self):
        for e in EXPECTED:
            raw=legacy.raw_roster(self.raw[e],e);ref=self.raw[e]["_reference"]["roster"]
            self.assertEqual(raw.keys(),ref.keys())
            for n,p in self.entities[e].items():
                r=raw[n];j=ref[n]
                self.assertEqual((p["name_ja"],p["arcana"],p["level"]),(j["name_ja"],j["arcana"],j["level"]))
                self.assertEqual(p["stats"],r["stats"])
                self.assertEqual(p["elems"],[legacy.AFFINITY[x] for x in r["resists"]])
                self.assertEqual(p["skills"],{k:0 if v<1 else v for k,v in r["skills"].items() if v!=3883})
                if e=="p3p":self.assertEqual(p["inherits"],j["inherits"])
            self.assertEqual(sum(bool(x["condition"]) for x in self.entities[e].values()),34)
            self.assertEqual(self.entities[e]["Orpheus"]["skills"],{"Bash":0,"Agi":2,"Tarunda":6})
            self.assertEqual(self.entities[e]["Vasuki"]["elems"],["-","-","-","-","rs","-","wk","nu","-","-"])
        self.assertEqual(set(self.entities["p3p"])-set(self.entities["p3-fes"]),{"Mokoi","Tam Lin","Neko Shogun","Setanta"})
        self.assertEqual(self.entities["p3p"]["Neko Shogun"]["skills"]["Dodge Wind"],22)

    def test_edition_profile_and_conditions(self):
        for e,x in self.snapshots.items():
            r=x["rules"];m=r["metadata"]
            self.assertEqual(m["source_id"],e+"-metadata")
            self.assertEqual(m["default_persona"],"Orpheus")
            self.assertEqual(m["affinity_elements"],list(legacy.AFFINITIES))
            self.assertEqual(m["skill_elements"],list(legacy.SCHOOLS))
            self.assertEqual(m["affinity_codes"],legacy.AFFINITY_CODES)
            self.assertEqual(m["source_only"],legacy.SOURCE_ONLY+(["skill_cards"] if e=="p3p" else []))
            self.assertEqual(m["max_ingredients"],6)
            self.assertFalse(any(m["features"].values()))
            self.assertEqual(r["treasure"],{})
            self.assertTrue(all(not p["treasure"] and not p["trait"] and not p["dlc"] for p in x["entities"]))
            self.assertEqual("The Journey" in self.entities[e]["Orpheus Telos"]["condition"],e=="p3-fes")

    def test_skill_flags_and_native_only(self):
        for e,x in self.snapshots.items():
            rows=self.skills[e]
            self.assertEqual({n for n,s in rows.items() if not s["transferable"]},legacy.PROFILES[e]["rank0"]|{"Trafuri"})
            donors={v for p in x["entities"] for v in p["skills"]}
            self.assertEqual(donors,set(rows))
            self.assertEqual({s["name"] for s in x["skills"] if s["element"]=="special"},{"Trafuri"})
            self.assertEqual(rows["Trafuri"]["cost"],"25 SP")
            self.assertEqual(rows["Maralagidyne"]["unique"],"Mara")
            self.assertEqual(rows["Samsara"]["cost"],"40 SP")
            self.assertTrue(rows["Samsara"]["transferable"])
            self.assertEqual(rows["Die for Me!"]["transferable"],e=="p3-fes")
            self.assertEqual(rows["Black Viper"]["transferable"],e=="p3-fes")
            sentinel=Counter(k for p in legacy.raw_roster(self.raw[e],e).values() for k,v in p["skills"].items() if v==3883)
            self.assertEqual(sum(sentinel.values()),36 if e=="p3-fes" else 0)
            self.assertFalse(set(sentinel)&donors)

    def test_chart_native_masks_and_explicit_unknowns(self):
        for e,x in self.snapshots.items():
            r=x["rules"];ref=self.raw[e]["_reference"]
            self.assertEqual(r["arcana"],ref["normal_chart"])
            self.assertEqual(sum(map(len,r["arcana"].values())),388)
            self.assertEqual(sum(map(len,r["triangle"].values())),484)
            self.assertEqual(r["unverified_triangle"],[["Emperor","Fool"],["Fool","Justice"],["Fool","Temperance"]])
            self.assertEqual(r["unverified_boundaries"],["mixed_triangle_top_operand"])
            self.assertEqual(r["triangle"]["Fool"]["Emperor"],"Chariot")
            self.assertEqual(r["triangle"]["Hierophant"]["Chariot"],"Sun")
            self.assertEqual(r["triangle"]["Chariot"]["Hierophant"],"Sun")
            self.assertEqual(len(r["inheritance"]),13)
            self.assertNotIn("dark",r["inheritance"]["recovery"])
            self.assertTrue(all("special" not in p and "passive" in p for p in r["inheritance"].values()))
        self.assertEqual(self.snapshots["p3-fes"]["rules"]["arcana"],self.snapshots["p3p"]["rules"]["arcana"])
        self.assertEqual(self.snapshots["p3-fes"]["rules"]["triangle"],self.snapshots["p3p"]["rules"]["triangle"])

    def test_independent_fixed_and_telos_overlap(self):
        for e,x in self.snapshots.items():
            sets={r["result"]:frozenset(r["ingredients"]) for r in x["specials"]}
            self.assertEqual(sets,{k:frozenset(v["ingredients"]) for k,v in self.raw[e]["_reference"]["specials"].items()})
            self.assertEqual(Counter(map(len,sets.values())),{2:2,3:1,4:8,5:5,6:5})
            self.assertEqual(sets["Orpheus Telos"],frozenset(legacy.TELOS))
            self.assertEqual(sets["Beelzebub"],frozenset(("Pazuzu","Baal Zebul","Incubus","Succubus","Lilith","Abaddon")))
            self.assertEqual(x["rules"]["ordinary_specials"],["Orpheus Telos"])
            telos=self.entities[e]["Orpheus Telos"]
            self.assertEqual((telos["level"],telos["stats"],telos["skills"],telos["special"]),(90,[62]*5,{"Victory Cry":97},True))
            self.assertEqual(len(self.raw[e]["_reference_recipes"]["recipes"]),legacy.PROFILES[e]["references"])

    def test_all_provenance_links_resolve(self):
        for e,x in self.snapshots.items():
            ids={r["id"] for r in x["sources"]}
            self.assertTrue(all(s.startswith(e+"-") for s in ids))
            self.assertTrue(all({p["source_id"],p["name_ja_source_id"],*p["condition_source_ids"]}<=ids for p in x["entities"]))
            self.assertTrue(all(r["source_id"] in ids for r in x["skills"]+x["specials"]))
            self.assertTrue(all(bool(r["conflicts"])==(r["status"]=="Conflicting") for r in x["sources"]))

    def test_mutated_or_wrong_edition_sources_refuse(self):
        for e in EXPECTED:
            raw=deepcopy(self.raw[e]);raw["fes-fusion-chart"]["table"][0][1]="Moon"
            with self.assertRaises(ValueError):legacy.build(raw,e)
            raw=deepcopy(self.raw[e]);raw["inheritance-types"]["ratios"][2].pop()
            with self.assertRaises(ValueError):legacy.build(raw,e)
            raw=deepcopy(self.raw[e]);raw["fes-special-recipes"]["Asura"][0]="Pixie"
            with self.assertRaises(ValueError):legacy.build(raw,e)
        with self.assertRaises((ValueError,KeyError)):legacy.build(self.raw["p3-fes"],"p3p")
        with self.assertRaises((ValueError,KeyError)):legacy.build(self.raw["p3p"],"p3-fes")

    def test_verified_capacity_reference(self):
        evidence=json.loads((legacy.DIR/"skill_inheritance_reference.json").read_text("utf8"))
        for e,x in self.snapshots.items():
            v=evidence["editions"][e]
            self.assertEqual(v["selection"],"randomized")
            self.assertEqual(v["v1_count_policy"],"distinct_eligible_known")
            self.assertEqual(v["thresholds"][-1],[32,6] if e=="p3-fes" else [24,5])
            self.assertEqual(evidence["snapshot_audit"][e]["snapshot_sha256"],EXPECTED[e][-1])
            fixtures=[r for r in evidence["arithmetic_fixtures"] if r["edition"]==e]
            self.assertEqual(len(fixtures),8)
            for f in fixtures:
                n=f["distinct_eligible_known"]
                cap=max(vv for lo,vv in v["thresholds"] if n>=lo)
                self.assertEqual(min(cap,8-f["result_innate"],n),f["expected_capacity"])
            self.assertEqual(len([r for r in evidence["source_route_controls"] if r["edition"]==e]),2)
