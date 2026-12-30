"""Offline P1 profile and reference integrity; no database or network."""
import copy
import unittest
from pathlib import Path
if __package__:
    from .import_p1 import inputs,build,serialize,PROFILES,PSP_UTILITY,RANKS,ACCIDENTS,CODES
else:
    from import_p1 import inputs,build,serialize,PROFILES,PSP_UTILITY,RANKS,ACCIDENTS,CODES
DIR=Path(__file__).resolve().parent

class Persona1ImportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw={e:inputs(e) for e in PROFILES}
        cls.snap={e:build(cls.raw[e],e) for e in PROFILES}
    def test_exact_offline_bytes_and_counts(self):
        for e,p in PROFILES.items():
            with self.subTest(e=e):
                s=self.snap[e]
                self.assertEqual((DIR/(e+".json")).read_bytes(),serialize(s))
                self.assertEqual(s["edition"],e)
                self.assertEqual((len(s["entities"]),len(s["skills"]),sum(len(x["skills"]) for x in s["entities"])),(100,p["skills"],p["links"]))
                self.assertEqual(s["specials"],[])
                self.assertEqual((len(s["rules"]["spell_cards"]),len(s["rules"]["totems"])),(142,40))
                self.assertEqual(sum(r["ingredients"] is not None for r in s["rules"]["totems"]),11)
                self.assertEqual(sum(r["status"]=="Conflicting" for r in s["sources"]),5)
    def test_port_specific_overlay(self):
        original,psp=({r["name"]:r for r in self.snap[e]["entities"]} for e in PROFILES)
        self.assertEqual((original["Ogun"]["stats"][0],psp["Ogun"]["stats"][0]),(13,18))
        self.assertEqual((original["Succubus"]["p1"]["base_sp"],psp["Succubus"]["p1"]["base_sp"]),(27,37))
        self.assertEqual((original["Yamaoka"]["p1"]["base_sp"],psp["Yamaoka"]["p1"]["base_sp"]),(20,30))
        self.assertEqual(set(original),set(psp))
        for n in original:
            a,b=original[n],psp[n]
            self.assertEqual(a["elems"],b["elems"])
            self.assertEqual({k:v for k,v in b["skills"].items() if k not in a["skills"]},dict([PSP_UTILITY[n]]) if n in PSP_UTILITY else {})
            self.assertEqual({k:v for k,v in a["skills"].items() if k not in b["skills"]},{})
        for d in (original,psp):self.assertEqual({k:d["Verdandi"]["skills"][k] for k in ("Media","Recarm")},{"Media":1,"Recarm":3})
    def test_own_reference_rows_and_ranks(self):
        for e,p in PROFILES.items():
            s=self.snap[e];ref=self.raw[e]["reference"]
            self.assertEqual((len(ref["roster"]),len(ref["enemies"]),len(ref["totems"])),(100,152,40))
            for entity in s["entities"]:
                r=ref["roster"][entity["name"]]
                self.assertEqual((entity["name_ja"],entity["stats"],entity["level"],entity["arcana"]),(r["ja"],r["stats"],r["level"],r["arcana"]))
                self.assertEqual([entity["p1"][k] for k in ("base_sp","magic_attack","magic_defense")],[r[k] for k in ("base_sp","magic_attack","magic_defense")])
                expected={rank for rank,jp in zip(RANKS,r["rank_labels"]) if jp!="−"}
                if e=="p1-psp" and entity["name"]=="Urd":expected.add(4)
                self.assertEqual(set(entity["skills"].values()),expected,(e,entity["name"]))
                self.assertEqual(len(entity["elems"]),28)
                self.assertTrue(set(entity["elems"])<=CODES.keys())
            for card in s["rules"]["spell_cards"]:
                r=ref["enemies"][card["name"]]
                self.assertEqual((card["name_ja"],card["order"],card["level"]),(r["ja"],r["order"],r["level"]))
            by={x["name"]:x for x in s["entities"]}
            self.assertEqual({n for n in by if by[n]["arcana"]=="Fool"},ACCIDENTS)
            self.assertTrue(all(not v["transferable"] and not v["unique"] for v in s["skills"]))
    def test_fixed_totem_sources_and_chart(self):
        for e,s in self.snap.items():
            r=s["rules"];chart=r["card_fusion"]["chart"]
            self.assertEqual(sum(map(len,chart.values())),342)
            for x,others in chart.items():
                self.assertNotIn(x,others)
                for y,a in others.items():self.assertEqual(chart[y][x],a)
            t={v["result"]:v for v in r["totems"]}
            self.assertEqual(set(t["Garuda"]["ingredients"]),{"Rakshasa","Yaksa"})
            self.assertEqual(set(t["Ildanach"]["ingredients"]),{"Cath Palug","Crom Cruach"})
            self.assertIsNone(t["Succubus"]["ingredients"])
            self.assertEqual(r["card_fusion"]["ordinary_threshold"],"intersection_inclusive_strict")
            self.assertTrue(r["card_fusion"]["saturate"])
            self.assertEqual(r["card_fusion"]["generic_totems"],"verified_ordinary_arcana")
            self.assertEqual(len(r["metadata"]["affinity_elements"]),28)
            self.assertEqual(r["metadata"]["platform_coverage"]["platform"],PROFILES[e]["platform"])
    def test_foreign_profile_and_bad_reference_reject(self):
        self.assertRaises(ValueError,build,self.raw["p1-ps1"],"p1-psp")
        self.assertRaises(ValueError,build,self.raw["p1-psp"],"p1-ps1")
        corrupt=copy.deepcopy(self.raw["p1-ps1"]);corrupt["reference"]["roster"]["Ogun"]["stats"][0]=99
        self.assertRaises(ValueError,build,corrupt,"p1-ps1")
        corrupt=copy.deepcopy(self.raw["p1-psp"]);corrupt["reference"]["totems"]["Garuda"]["ingredients"]=["Slime","Yaksa"]
        self.assertRaises(ValueError,build,corrupt,"p1-psp")
if __name__=="__main__":unittest.main()
