"""Offline Strikers source facts and conservative recipe coverage, no DB/network."""
import copy
import unittest
from collections import Counter
if __package__:
    from .import_strikers import inputs,build,serialize,DIR,CODES
else:
    from import_strikers import inputs,build,serialize,DIR,CODES

class StrikersImportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw=inputs();cls.data=build(cls.raw)
        cls.entities={v["name"]:v for v in cls.data["entities"]}
        cls.skills={v["name"]:v for v in cls.data["skills"]}
        cls.recipes=cls.data["rules"]["strikers_recipes"]
    def rows(self,target):return {frozenset((i["name"],i["min_level"]) for i in r["ingredients"]) for r in self.recipes[target]}
    def test_exact_offline_bytes_and_counts(self):
        self.assertEqual((DIR/"p5s.json").read_bytes(),serialize(self.data))
        self.assertEqual(self.data["edition"],"p5s");self.assertEqual(self.data["specials"],[])
        self.assertEqual((len(self.entities),len(self.skills),sum(len(e["skills"]) for e in self.entities.values())),(67,215,360))
        self.assertEqual((len(self.recipes),sum(map(len,self.recipes.values())),len(self.data["rules"]["strikers_acquisitions"])),(67,352,42))
        self.assertEqual(Counter(len(r["ingredients"]) for rr in self.recipes.values() for r in rr),Counter({2:279,3:69,4:3,5:1}))
        self.assertEqual(Counter(r["status"] for r in self.data["sources"]),Counter({"Conflicting":8,"Partial":7,"Verified":3}))
    def test_own_core_sources(self):
        ref=self.raw["reference"]
        for n,e in self.entities.items():
            r=ref["roster"][n];s=ref["reference_stats"][n]
            self.assertEqual((e["name_ja"],e["level"],e["arcana"]),(r["ja"],r["level"],r["arcana"]))
            self.assertEqual("".join(e["elems"]),s["affinity"])
            self.assertTrue(set(e["elems"])<=CODES.keys())
            if n=="Cu Chulainn":self.assertEqual(e["stats"],[40,32,40,40,32]);self.assertEqual(s["stats"],[40,32,40,32,32])
            else:self.assertEqual(e["stats"],s["stats"])
            self.assertFalse(e["special"]);self.assertFalse(e["dlc"]);self.assertFalse(e["treasure"])
            self.assertEqual(e["inherits"],"")
        self.assertEqual(self.entities["King Frost"]["elems"],list("--wd----n-"))
        self.assertEqual(len(self.raw["demon-data"])-len(self.entities),8)
        self.assertEqual(len(self.raw["party-data"]),9)
        self.assertTrue(set(self.raw["party-data"]).isdisjoint(self.entities))
    def test_learned_and_combo_separate(self):
        for n,skills in self.raw["reference"]["reference_native"].items():
            self.assertTrue(all(self.entities[n]["skills"].get(sk)==lv for sk,lv in skills.items()))
        self.assertEqual(self.entities["Arsene"]["skills"]["Riot Gun"],95)
        self.assertEqual(self.entities["Arsene"]["skills"]["Eiha"],0)
        self.assertNotIn("Maralagidyne",self.entities["Mara"]["skills"])
        self.assertIn("Maralagidyne",{x["name"] for x in self.entities["Mara"]["p5s"]["combo_skills"]})
        self.assertEqual(self.skills["Maralagidyne"]["cost"],"Combo only")
        self.assertEqual((self.skills["Agi"]["cost"],self.skills["Cleave"]["cost"]),("8 SP","10% HP"))
        self.assertTrue(all(not v["transferable"] and not v["unique"] for v in self.skills.values()))
    def test_explicit_target_choice_and_minimums(self):
        self.assertIn(frozenset({("Setanta",26),("Principality",27)}),self.rows("Kaiwan"))
        self.assertIn(frozenset({("Setanta",31),("Principality",27)}),self.rows("Mitra"))
        self.assertIn(frozenset({("Slime",12),("Succubus",11)}),self.rows("High Pixie"))
        self.assertIn(frozenset({("Slime",35),("Succubus",33)}),self.rows("Unicorn"))
        self.assertEqual(self.rows("King Frost"),{frozenset({("Jack Frost",40),("Jack-o'-Lantern",40)})})
        self.assertEqual(self.rows("Lucifer"),{frozenset({("Black Frost",67),("Mara",72),("Metatron",80),("Alice",75),("Yoshitsune",78)})})
        self.assertIn("New Game Plus",self.entities["Lucifer"]["condition"])
        self.assertIn("post-game",self.entities["Metatron"]["condition"])
        self.assertIn("Powerful Shadow Request",self.entities["Seth"]["condition"])
        self.assertEqual(len(self.rows("Forneus")),16)
        self.assertIn(frozenset({("Bicorn",51),("Succubus",54)}),self.rows("Forneus"))
        self.assertNotIn(frozenset({("Bicorn",52),("Succubus",54)}),self.rows("Forneus"))
        self.assertIn(frozenset({("Mitra",33),("Succubus",28)}),self.rows("Neko Shogun"))
        self.assertNotIn(frozenset({("Mitra",23),("Succubus",28)}),self.rows("Neko Shogun"))
        self.assertIn(frozenset({("Jack-o'-Lantern",24),("Mothman",28)}),self.rows("Shiisaa"))
        self.assertIn(frozenset({("Black Frost",67),("Bugs",53)}),self.rows("High Pixie"))
        self.assertIn(frozenset({("Black Frost",67),("Bugs",53)}),self.rows("Legion"))
        self.assertTrue(all(len(x)<5 for x in self.rows("Mithras")))
    def test_no_invented_acquisition_or_formula(self):
        a=self.data["rules"]["strikers_acquisitions"]
        self.assertNotIn("Archangel",a);self.assertNotIn("Lucifer",a)
        self.assertEqual(a["Arsene"]["area"],"Initial Persona");self.assertEqual(a["Pixie"]["area"],"Shibuya Jail")
        self.assertEqual(set(self.data["rules"]),{"source_id","metadata","strikers_recipes","strikers_acquisitions"})
        self.assertFalse(self.data["rules"]["metadata"]["features"]["inheritance"])
        self.assertEqual(self.data["rules"]["metadata"]["strikers_max_ingredients"],5)
    def test_corrupt_source_rejects(self):
        raw=copy.deepcopy(self.raw);raw["reference"]["roster"]["Pixie"]["level"]=3
        self.assertRaises(ValueError,build,raw)
        raw=copy.deepcopy(self.raw);raw["adjudication"]["rows"][0]["ingredients"]=[["Lucifer",90],["Pixie",2]]
        self.assertRaises(ValueError,build,raw)
        raw=copy.deepcopy(self.raw);raw["reference"]["gamewith_recipes"]["Lucifer"][0].append(["Pixie",2])
        self.assertRaises(ValueError,build,raw)
if __name__=="__main__":unittest.main()
