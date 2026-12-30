'''Offline Persona 2 Tarot title-reference verification; not a game test.'''
import hashlib
import json
from collections import Counter
from copy import deepcopy
from unittest import TestCase
from . import import_p2 as p2

EXPECTED={
    "p2-is":(152,193,872,194,16,"666559ed318aebe5a995decb6ef5c3b1fcf76fdffa61fb89e4a3bfc9280f438d"),
    "p2-ep":(163,208,908,220,17,"47d14daa9caf6b172c9a15d729815ff9375ed0beb27cb287622240474e024d79"),
}
class TarotImportTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw={e:p2.inputs(e) for e in EXPECTED}
        cls.x={e:p2.build(cls.raw[e],e) for e in EXPECTED}
        cls.rows={e:{v["name"]:v for v in x["entities"]} for e,x in cls.x.items()}
        cls.skills={e:{v["name"]:v for v in x["skills"]} for e,x in cls.x.items()}
        cls.methods={e:x["rules"]["summoning"] for e,x in cls.x.items()}

    def test_exact_offline_snapshots(self):
        for e,(nr,ns,nl,ne,nsource,digest) in EXPECTED.items():
            x=self.x[e];f=p2.DIR/(e+".json")
            self.assertEqual(f.read_text("utf8"),json.dumps(x,ensure_ascii=False,indent=2)+"\n")
            self.assertEqual(hashlib.sha256(f.read_bytes()).hexdigest(),digest)
            self.assertEqual(x["edition"],e)
            self.assertEqual((len(x["entities"]),len(x["skills"]),sum(len(v["skills"]) for v in x["entities"]),
                              sum(len(v["p2"]["extra_skills"]) for v in x["entities"]),len(x["sources"])),(nr,ns,nl,ne,nsource))
            self.assertEqual(x["specials"],[])
            self.assertEqual(set(x["rules"]),{"source_id","metadata","summoning"})

    def test_native_rank_schedule_overlay_not_level_up(self):
        for e,rs in self.rows.items():
            raw=self.raw[e]["demon-data"]
            for n,row in rs.items():
                a=raw[n]
                self.assertEqual(row["stats"],a["stats"])
                self.assertEqual(row["elems"],list(a["resists"]))
                self.assertEqual(row["skills"],{k:i+1 for i,k in enumerate(a["skills"][:8]) if k!="-"})
                self.assertEqual([(v["name"],v["kind"]) for v in row["p2"]["extra_skills"]],
                    [(k,("mutation","rumor","fusion_spell","fusion_spell")[i]) for i,k in enumerate(a["skills"][8:]) if k!="-"])
                self.assertTrue(all(1<=n<=8 for n in row["skills"].values()))
                self.assertEqual(type(row["level"]),int)
            self.assertEqual(set(self.skills[e]),{k for row in rs.values() for k in row["skills"]}|{v["name"] for row in rs.values() for v in row["p2"]["extra_skills"]})
            self.assertTrue(all(not s["transferable"] and not s["unique"] for s in self.skills[e].values()))
        self.assertEqual(self.rows["p2-is"]["Pixie"]["skills"]["Media"],8)
        self.assertEqual(self.rows["p2-is"]["Pixie"]["skills"]["Magaru"],7)
        self.assertEqual(self.rows["p2-ep"]["Pixie"]["skills"]["Megido"],8)
        self.assertEqual(self.rows["p2-ep"]["Pixie"]["skills"]["Maha Garu"],6)
        self.assertNotEqual(self.rows["p2-is"]["Pixie"]["stats"],self.rows["p2-ep"]["Pixie"]["stats"])

    def test_exact_metadata_and_details(self):
        for e,x in self.x.items():
            m=x["rules"]["metadata"]
            self.assertEqual(m["mechanics"],"tarot_summoning")
            self.assertEqual(m["learned_skill_basis"],"rank")
            self.assertEqual(m["max_ingredients"],0)
            self.assertEqual(m["stat_elements"],p2.STAT_ELEMENTS)
            self.assertEqual(m["affinity_codes"],p2.AFFINITY_CODES)
            self.assertEqual(m["affinity_elements"],list(p2.AFFINITIES))
            self.assertEqual(m["skill_elements"],list(p2.SCHOOLS))
            self.assertEqual(m["platform_coverage"],{"basis":"title_reference","crosschecked":["ps1","psp"],"port_specific_complete":False})
            self.assertEqual(m["features"],p2.FEATURES)
            self.assertEqual(m["source_only"],p2.SOURCE_ONLY)
            party=self.raw[e]["party-affinities"]
            for n,r in self.rows[e].items():
                a=self.raw[e]["demon-data"][n];q=r["p2"]
                self.assertEqual([q[k] for k in ("base_sp","physical_attack","physical_defense","magic_attack","magic_defense")],a["atks"])
                self.assertEqual(q["party_affinity"],dict(zip(party["party"],a.get("party",party["table"][r["arcana"]]),strict=True)))
                self.assertEqual(q["unknown_power"],a.get("unknown"))
                self.assertFalse(r["special"] or r["treasure"] or r["trait"] or r["dlc"])

    def test_sources_and_references(self):
        for e,x in self.x.items():
            ids={r["id"] for r in x["sources"]}
            self.assertTrue(all(n.startswith(e+"-") for n in ids))
            for r in x["entities"]:
                self.assertTrue({r["source_id"],*r["condition_source_ids"]}<=ids)
                if "name_ja" in r:self.assertIn(r["name_ja_source_id"],ids)
                self.assertTrue(all(v["source_id"] in ids for v in r["p2"]["extra_skills"]))
            self.assertTrue(all(s["source_id"] in ids for s in x["skills"]))
            self.assertTrue(all(m["source_id"] in ids for rows in self.methods[e].values() for m in rows))
            self.assertEqual(len(self.raw[e]["reference"]["roster"]),p2.PROFILES[e]["reference_count"])
            self.assertEqual(sum(r["status"]=="Conflicting" for r in x["sources"]),4 if e=="p2-is" else 6)

    def test_tarot_requirements_no_zero_or_guessed_cost(self):
        for e,x in self.x.items():
            methods=self.methods[e];raw=self.raw[e]["demon-data"]
            counts=Counter(m["kind"] for rows in methods.values() for m in rows)
            self.assertEqual(counts,{"tarot":121,"story":19,"mutation":175} if e=="p2-is" else {"tarot":137,"story":8,"mutation":103,"unknown":2})
            for n,a in raw.items():
                rows=methods[n]
                tarot=[r for r in rows if r["kind"]=="tarot"]
                if "cards" not in a:
                    self.assertFalse(tarot)
                elif e=="p2-ep" and n in p2.UNCERTAIN_EP:
                    self.assertFalse(tarot)
                    self.assertEqual(rows[0]["kind"],"unknown")
                else:
                    self.assertEqual(len(tarot),1)
                    self.assertEqual(tarot[0]["count"],80 if e=="p2-ep" and n=="Pairika" else a["cards"])
                    self.assertGreater(tarot[0]["count"],0)
            def card(n):return next(r for r in methods[n] if r["kind"]=="tarot")
            self.assertEqual(card("Pixie")["count"],8)
            self.assertEqual(card("Iris")["material_card"],"Rainbow Light" if e=="p2-is" else "Rainbow Gleam")
            self.assertEqual(card("Fuuma Kotarou")["count"],4 if e=="p2-is" else 5)
            self.assertTrue(all("count" not in m for ms in methods.values() for m in ms if m["kind"]!="tarot"))

    def test_story_and_mutation_not_fusion(self):
        for n in p2.IS_UPGRADES:
            m=self.methods["p2-is"][n]
            self.assertEqual(m[0]["kind"],"story")
            self.assertIn("not a new Persona summon",m[0]["condition"])
            self.assertEqual(self.rows["p2-is"][n]["level"],self.rows["p2-is"][p2.IS_UPGRADES[n]]["level"])
        for n in ("Apollo","Hades","Venus","Artemis"):
            self.assertIn("story gift",self.methods["p2-is"][n][0]["condition"])
        for n in p2.EP_ANCESTORS:
            m=self.methods["p2-ep"][n][0]
            self.assertEqual(m["kind"],"tarot")
            self.assertIn("ancestral Persona quest",m["condition"])
        self.assertEqual(self.rows["p2-ep"]["Ankou"]["level"],44)
        self.assertEqual(self.raw["p2-ep"]["demon-data"]["Ankou"]["lvl"],25)
        self.assertEqual(self.methods["p2-ep"]["Ankou"][0]["count"],176)
        self.assertEqual(self.methods["p2-ep"]["Pairika"][0]["count"],80)
        for t in p2.EP_MUTATION_FIRST:
            self.assertIn("First obtain via documented transformation",self.methods["p2-ep"][t][0]["condition"])
        self.assertTrue(any(v["from"]=="Pixie" for v in self.methods["p2-is"]["Budai"] if v["kind"]=="mutation"))
        self.assertTrue(any(v["from"]=="Pixie" for v in self.methods["p2-ep"]["Matsuo-sama"] if v["kind"]=="mutation"))

    def test_wrong_game_and_malformed_sources_fail(self):
        for e in EXPECTED:
            a=deepcopy(self.raw[e]);a["comp-config"]["resistElems"].pop()
            with self.assertRaises(ValueError):p2.build(a,e)
            a=deepcopy(self.raw[e]);a["mutations"]["Pixie"].append("Foreign Persona")
            with self.assertRaises(ValueError):p2.build(a,e)
            a=deepcopy(self.raw[e]);a["demon-data"]["Pixie"]["cards"]=0
            with self.assertRaises(ValueError):p2.build(a,e)
        with self.assertRaises(ValueError):p2.build(self.raw["p2-is"],"p2-ep")
        with self.assertRaises(ValueError):p2.build(self.raw["p2-ep"],"p2-is")
