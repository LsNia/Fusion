"""Offline original Persona 3 data integrity; not a game hardware test."""
import hashlib
import json
from collections import Counter
from copy import deepcopy
from unittest import TestCase
from . import import_p3 as p3


class OriginalP3ImportTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = p3.inputs()
        cls.s = p3.build(cls.raw)
        cls.entities = {e["name"]: e for e in cls.s["entities"]}
        cls.skills = {s["name"]: s for s in cls.s["skills"]}
        cls.sources = {s["id"]: s for s in cls.s["sources"]}

    def test_exact_offline_snapshot(self):
        self.assertEqual(p3.TARGET.read_text("utf8"), json.dumps(self.s, ensure_ascii=False, indent=2)+"\n")
        self.assertEqual(hashlib.sha256(p3.TARGET.read_bytes()).hexdigest(),"7a5fd2434de2dbc1f8669c8e11df321d00233a5ec06656d64f6402cfcb77bdfc")
        self.assertEqual((len(self.entities),len(self.skills),sum(len(e["skills"]) for e in self.entities.values()),len(self.s["specials"])),(145,247,867,18))
        self.assertEqual(len(self.sources),105)
        self.assertEqual(sum(r["status"]=="Conflicting" for r in self.sources.values()),97)
        self.assertEqual(sum(bool(e["condition"]) for e in self.entities.values()),27)

    def test_edition_specific_metadata(self):
        meta=self.s["rules"]["metadata"]
        self.assertEqual(meta["default_persona"],"Orpheus")
        self.assertEqual(meta["affinity_elements"],list(p3.AFFINITIES))
        self.assertEqual(meta["skill_elements"],list(p3.SCHOOLS))
        self.assertEqual(meta["source_only"],["heart_items","accidents","randomized_inheritance","fusion_spells"])
        self.assertEqual(meta["max_ingredients"],6)
        self.assertFalse(any(meta["features"].values()))
        self.assertEqual(meta["affinity_codes"],p3.AFFINITY_CODES)
        self.assertTrue(all(not e["dlc"] and not e["treasure"] and not e["trait"] and not e["bonus_traits"] and e["arcana"] in p3.ARCANA for e in self.entities.values()))
        self.assertNotIn("Orpheus Telos",self.entities)
        self.assertNotIn("Helel",self.entities)
        self.assertNotIn("Aeon",self.s["rules"]["arcana"])
        self.assertEqual(self.s["rules"]["treasure"],{})

    def test_every_roster_value_stays_original(self):
        ref=self.raw["p3_reference"]["roster"]
        for n,e in self.entities.items():
            raw=self.raw["van-demon-data"][n];j=ref[n]
            self.assertEqual(e["name_ja"],j["name_ja"])
            self.assertEqual((e["arcana"],e["level"]),(j["arcana"],j["level"]))
            self.assertEqual(e["stats"],raw["stats"])
            self.assertEqual(e["elems"],[p3.AFFINITY[x] for x in raw["resists"]])
            self.assertEqual(e["skills"],{k:0 if v<1 else v for k,v in raw["skills"].items() if v!=3883})
            self.assertEqual(sorted(e["skills"].values()),sorted(j["learned_ja"].values()))
        self.assertEqual(self.entities["Orpheus"]["skills"],{"Bash":0,"Agi":2,"Tarunda":6})
        self.assertEqual(self.entities["Orpheus"]["stats"],[2]*5)
        self.assertEqual(self.entities["Orpheus"]["elems"],["-","-","-","-","-","wk","-","-","wk","-"])
        self.assertEqual(self.entities["Kali"]["stats"],[38,27,30,31,28])
        self.assertEqual(self.entities["Kali"]["elems"],["nu","-","-","-","-","-","wk","-","-","-"])
        self.assertEqual(self.entities["Horus"]["inherits"],"light")

    def test_ordinary_native_skill_boundary(self):
        sentinel=Counter(k for e in self.raw["van-demon-data"].values() for k,v in e["skills"].items() if v==3883)
        self.assertEqual((len(sentinel),sum(sentinel.values())),(18,36))
        self.assertFalse(set(sentinel)&self.skills.keys())
        self.assertEqual({k for e in self.entities.values() for k in e["skills"]},set(self.skills))
        self.assertEqual(self.skills["Trafuri"]["cost"],"25 SP")
        self.assertEqual(self.skills["Trafuri"]["element"],"special")
        self.assertFalse(self.skills["Trafuri"]["transferable"])
        self.assertFalse(self.skills["Trafuri"]["unique"])
        self.assertEqual({n:e["skills"]["Trafuri"] for n,e in self.entities.items() if "Trafuri" in e["skills"]},{"Pixie":8,"Sati":25,"Orobas":31,"Black Frost":37})
        self.assertEqual({n for n,s in self.skills.items() if not s["transferable"]},{"Trafuri"})
        self.assertEqual(self.skills["Megido"]["cost"],"45 SP")
        self.assertEqual(self.skills["Morning Star"]["cost"],"80 SP")
        self.assertEqual(self.skills["Bash"]["cost"],"10% HP")
        self.assertTrue(self.skills["Black Viper"]["transferable"])
        self.assertEqual(len(p3.COST_CONTROLS),45)

    def test_exact_chart_and_source_policy(self):
        r=self.s["rules"]
        self.assertEqual(r["arcana_order"],list(p3.ARCANA))
        self.assertEqual(sum(map(len,r["arcana"].values())),357)
        self.assertEqual(sum(map(len,r["triangle"].values())),441)
        self.assertEqual(r["unverified_boundaries"],["mixed_triangle_top_operand"])
        self.assertEqual(r["triangle"]["Tower"]["Sun"],"Moon")
        self.assertEqual(r["triangle"]["Sun"]["Tower"],"Moon")
        self.assertEqual(self.raw["p3_reference"]["chart_conflicts"],[["triangle","Sun","Tower","Sun","Moon"]])
        self.assertEqual(len(r["inheritance"]),13)
        self.assertNotIn("dark",r["inheritance"]["recovery"])
        self.assertIn("dark",r["inheritance"]["lidark"])
        self.assertIn("support",r["inheritance"]["lidark"])
        self.assertIn("wind",r["inheritance"]["ailment"])
        self.assertNotIn("light",r["inheritance"]["ailment"])
        self.assertTrue(all("special" not in m and "passive" in m for m in r["inheritance"].values()))
        self.assertTrue(all(len(v)==15 for v in self.raw["inheritance-types"]["ratios"]))

    def test_fixed_sets_are_independently_exact(self):
        specials={x["result"]:x["ingredients"] for x in self.s["specials"]}
        ref=self.raw["p3_reference"]["specials"]
        self.assertEqual(set(specials),set(ref))
        self.assertEqual(Counter(map(len,specials.values())),{2:2,3:1,4:8,5:4,6:3})
        self.assertEqual({k:frozenset(v) for k,v in specials.items()},{k:frozenset(v["ingredients"]) for k,v in ref.items()})
        self.assertEqual(set(specials["Beelzebub"]),{"Lilim","Vetala","Incubus","Succubus","Lilith","Abaddon"})
        self.assertEqual(set(specials["Black Frost"]),{"Jack Frost","Pyro Jack","King Frost","Queen Mab"})
        self.assertEqual(set(specials["Messiah"]),{"Orpheus","Thanatos"})
        self.assertEqual(len(self.raw["p3_reference_recipes"]["recipes"]),200)

    def test_provenance_fields_resolve(self):
        for e in self.entities.values():
            self.assertTrue({e["source_id"],e["name_ja_source_id"],*e["condition_source_ids"]}<=self.sources.keys())
        self.assertTrue(all(x["source_id"] in self.sources for x in self.s["skills"]+self.s["specials"]))
        self.assertEqual(self.sources["p3-rules"]["status"],"Conflicting")
        self.assertEqual(self.sources["p3-inheritance"]["status"],"Conflicting")
        self.assertIn("FES",self.sources[self.entities["Kali"]["source_id"]]["conflicts"])

    def test_refuse_mutated_edition_source_and_masks(self):
        raw=deepcopy(self.raw); raw["van-fusion-chart"]["table"][0][1]="Moon"
        with self.assertRaises(ValueError):p3.build(raw)
        raw=deepcopy(self.raw); raw["inheritance-types"]["ratios"][9].pop(6)
        with self.assertRaises(ValueError):p3.build(raw)
        raw=deepcopy(self.raw); raw["van-special-recipes"]["Beelzebub"][0]="Pixie"
        with self.assertRaises(ValueError):p3.build(raw)
        raw=deepcopy(self.raw); raw["van-demon-data"]["Orpheus"]["skills"]["Cadenza"]=3
        with self.assertRaises(ValueError):p3.build(raw)

    def test_p3_capacity_reference_preserves_native_scope(self):
        e=json.loads((p3.DIR/"skill_inheritance_reference.json").read_text("utf8"))
        p=e["editions"]["p3"]
        self.assertEqual(p["selection"],"randomized")
        self.assertEqual(p["v1_count_policy"],"distinct_eligible_known")
        self.assertEqual(p["thresholds"],[[0,0],[1,1],[6,2],[9,3],[12,4],[24,5],[32,6]])
        self.assertEqual(e["snapshot_audit"]["p3"]["snapshot_sha256"],hashlib.sha256(p3.TARGET.read_bytes()).hexdigest())
        refs=[r for r in e["arithmetic_fixtures"] if r["edition"]=="p3"]
        self.assertEqual(len(refs),6)
        for f in refs:
            count=f["distinct_eligible_known"]
            cap=max(v for lo,v in p["thresholds"] if count>=lo)
            self.assertEqual(min(cap,8-f["result_innate"],count),f["expected_capacity"])
