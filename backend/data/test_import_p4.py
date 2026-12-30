"""Offline original PS2 Persona 4 import integrity, no registry/DB changes."""
import json
from collections import Counter
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from . import import_p4 as p4


class OriginalP4ImportTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = p4.inputs()
        cls.snapshot = p4.build(cls.raw)
        cls.entities = {e["name"]: e for e in cls.snapshot["entities"]}
        cls.skills = {s["name"]: s for s in cls.snapshot["skills"]}
        cls.sources = {s["id"]: s for s in cls.snapshot["sources"]}

    def test_exact_offline_bytes_and_counts(self):
        self.assertEqual(p4.TARGET.read_text(encoding="utf-8"), json.dumps(self.snapshot, ensure_ascii=False, indent=2)+"\n")
        self.assertEqual(self.snapshot["edition"], "p4")
        self.assertEqual(len(self.entities), 187)
        self.assertEqual(len(self.skills), 275)
        self.assertEqual(sum(len(p["skills"]) for p in self.entities.values()), 1276)
        self.assertEqual(len(self.snapshot["specials"]), 17)
        self.assertEqual(len(self.sources), 51)
        self.assertEqual(sum(s["status"] == "Conflicting" for s in self.sources.values()), 38)
        self.assertEqual(sum(bool(p["condition"]) for p in self.entities.values()), 22)
        self.assertFalse(any(p["dlc"] for p in self.entities.values()))
        self.assertFalse(any("golden" in name for name in p4.REQUIRED))
        self.assertNotIn("Magatsu-Izanagi", self.entities)
        self.assertNotIn("Kaguya", self.entities)

    def test_exact_original_profile(self):
        meta = self.snapshot["rules"]["metadata"]
        self.assertEqual(meta["default_persona"], "Izanagi")
        self.assertEqual(meta["affinity_elements"], list(p4.AFFINITIES))
        self.assertEqual(meta["skill_elements"], list(p4.SCHOOLS))
        self.assertEqual(meta["affinity_codes"]["s50"], "neutral_50")
        self.assertNotEqual(meta["affinity_codes"]["s50"], meta["affinity_codes"]["rs"])
        self.assertEqual(meta["max_ingredients"], 12)
        self.assertEqual(meta["features"], p4.FEATURES)
        self.assertFalse(meta["features"]["skill_cards"])
        self.assertFalse(meta["features"]["randomized_inheritance"])
        self.assertEqual(meta["source_only"], ["fusion_forecast", "accidents", "randomized_inheritance"])
        self.assertEqual(meta["inheritance_scope"], "ordinary_native_donor")
        self.assertEqual(sum(p["elems"].count("s50") for p in self.entities.values()), 241)
        self.assertEqual(sum(p["elems"][5] == "s50" for p in self.entities.values()), 124)
        self.assertEqual(sum(p["elems"][6] == "s50" for p in self.entities.values()), 117)
        self.assertTrue(all(len(p["elems"]) == 8 and p["elems"][-1] == "-" and all(v != "s50" or i in (5,6) for i,v in enumerate(p["elems"])) for p in self.entities.values()))
        self.assertTrue(all(not p["trait"] and not p["treasure"] and not p["bonus_traits"] for p in self.entities.values()))
        self.assertEqual(self.snapshot["rules"]["treasure"], {})
        self.assertEqual(self.entities["Izanagi"]["stats"], [3,2,2,3,2])
        self.assertEqual(self.entities["Izanagi"]["elems"], ["-", "-", "-", "rs", "wk", "s50", "nu", "-"])
        self.assertEqual(self.entities["Jack Frost"]["elems"], ["-", "wk", "nu", "-", "-", "s50", "s50", "-"])
        self.assertEqual(self.entities["Izanagi"]["name_ja"], "イザナギ")
        self.assertEqual(self.entities["Jack Frost"]["level"], 16)

    def test_edition_specific_learned_corrections_only(self):
        self.assertEqual(self.entities["Fortuna"]["skills"]["Auto-Sukukaja"], 39)
        self.assertEqual(self.entities["Fortuna"]["skills"]["Wind Boost"], 40)
        self.assertEqual(self.entities["Ishtar"]["skills"]["Maziodyne"], 72)
        self.assertEqual(self.raw["demon-data"]["Fortuna"]["skills"]["Auto-Sukukaja"], 40)
        self.assertEqual(self.raw["demon-data"]["Fortuna"]["skills"]["Wind Boost"], 41)
        self.assertEqual(self.raw["demon-data"]["Ishtar"]["skills"]["Maziodyne"], 73)
        observed = {}
        for n, p in self.entities.items():
            original = {k:0 if v < 1 else v for k,v in self.raw["demon-data"][n]["skills"].items()}
            if p["skills"] != original:
                observed[n] = {k:(v,p["skills"][k]) for k,v in original.items() if p["skills"][k]!=v}
            self.assertEqual(p["stats"], self.raw["demon-data"][n]["stats"])
            self.assertEqual(p["elems"], [p4.AFFINITY[x] for x in self.raw["demon-data"][n]["resists"]])
        self.assertEqual(observed, p4.LEARNED_CORRECTIONS)
        for n in p4.LEARNED_CORRECTIONS:
            src = self.sources[self.entities[n]["source_id"]]
            self.assertEqual(src["status"], "Conflicting")
            self.assertIn(p4.CORRECTION_SUPPORT[n], src["notes"])
        self.assertEqual(sum(s["id"].startswith("p4-persona-") and s["status"]=="Conflicting" for s in self.sources.values()), 34)

    def test_chart_correction_and_unverified_marker(self):
        rules = self.snapshot["rules"]
        self.assertEqual(rules["arcana_order"], list(p4.ARCANA))
        self.assertEqual(len(rules["arcana"]), 21)
        self.assertEqual(sum(map(len, rules["arcana"].values())),423)
        self.assertEqual(sum(map(len, rules["triangle"].values())),441)
        self.assertEqual(rules["arcana"], self.raw["p4_reference"]["charts"]["omoteura_arcana"])
        self.assertEqual(rules["arcana"]["Empress"]["Lovers"], "Hanged")
        self.assertEqual(rules["triangle"]["Hermit"]["Hanged"], "Strength")
        self.assertEqual(rules["triangle"]["Hanged"]["Hermit"], "Strength")
        self.assertEqual(self.raw["fusion-chart"]["table"][12][9], "Death")
        self.assertEqual(rules["unverified_triangle"], [["Emperor","Tower"]])
        self.assertEqual(rules["triangle"]["Emperor"]["Tower"], "Chariot")  # evidence only, blocked by adapter
        self.assertEqual(rules["triangle"]["Judgement"]["Magician"], "Sun")
        self.assertEqual(rules["triangle"]["Judgement"]["Star"], "Lovers")
        self.assertNotIn("World",rules["arcana"])
        self.assertNotIn("Aeon",rules["arcana"])
        self.assertNotIn("Jester",rules["triangle"])
        for sid in ("p4-normal-chart","p4-triangle-chart","p4-rules"):
            self.assertEqual(self.sources[sid]["status"],"Conflicting")
        self.assertIn("3200",self.sources["p4-rules"]["conflicts"])
        self.assertIn("6089",self.sources["p4-rules"]["conflicts"])
        self.assertIn("unverified, not impossible", self.sources["p4-rules"]["conflicts"])
        self.assertEqual(set(rules["inheritance"]), set(p4.INHERIT_TYPES))
        self.assertNotIn("fire",rules["inheritance"]["phys"])
        self.assertIn("passive",rules["inheritance"]["phys"])

    def test_world_original_native_only_and_known_fixed_sets(self):
        world = self.entities[p4.WORLD]
        self.assertEqual(world["level"],91)
        self.assertEqual(world["name_ja"],"伊邪那岐大神")
        self.assertEqual(world["elems"],["rs"]*5+["s50","s50","-"])
        self.assertEqual(world["stats"],[80]*5)
        self.assertEqual(world["inherits"],"almighty")  # raw structural label, adapter overrides
        self.assertEqual(self.raw["p4_reference"]["roster_wikidot"][p4.WORLD]["inherits"],"none")
        self.assertEqual(len(world["skills"]),12)
        self.assertEqual(world["skills"]["Wind Amp"],99)
        self.assertIn("July 12",world["condition"])
        self.assertIn("cannot inherit",self.sources[world["source_id"]]["notes"])
        special = {s["result"]:set(s["ingredients"]) for s in self.snapshot["specials"]}
        self.assertEqual(special[p4.WORLD],p4.WORLD_FIXED)
        self.assertEqual(Counter(map(len,special.values())),{2:3,3:1,4:4,5:4,6:4,12:1})
        self.assertFalse(any(p4.WORLD in parts for parts in special.values()))

    def test_original_native_costs_and_rank_zero(self):
        self.assertEqual(sum(s["transferable"] for s in self.skills.values()),261)
        self.assertEqual(sum(bool(s["unique"]) for s in self.skills.values()),11)
        self.assertEqual(self.skills["Unshaken Will"]["unique"],"Asura")
        self.assertFalse(self.skills["Unshaken Will"]["transferable"])
        self.assertEqual(self.skills["Black Viper"]["cost"],"64 SP")
        self.assertEqual(self.skills["Megido"]["cost"],"18 SP")
        self.assertEqual(self.skills["Megidola"]["cost"],"32 SP")
        self.assertEqual(self.skills["Morning Star"]["cost"],"72 SP")
        self.assertIn("√220",self.skills["Black Viper"]["effect"])
        self.assertEqual(self.skills["Hassou Tobi"]["unique"],"Yoshitsune")
        for n in ("Heat Riser","Debilitate","Heaven's Blade"):
            self.assertFalse(self.skills[n]["transferable"])
            self.assertEqual(self.skills[n]["unique"],"")
        self.assertEqual(len(self.raw["p4_reference"]["attack_costs_wikidot"]),117)
        self.assertEqual({name for p in self.entities.values() for name in p["skills"]},self.skills.keys())

    def test_independent_controls_and_owned_provenance(self):
        ref = self.raw["p4_reference_recipes"]
        self.assertEqual(len(ref["examples"]),16)
        self.assertEqual(len(ref["specials"]),17)
        self.assertIn({"Cu Chulainn","Gorgon","Yatsufusa"},[set(e["ingredients"]) for e in ref["examples"] if e["result"]=="Kali"])
        self.assertIn([57,57,54],[e.get("current_levels") for e in ref["examples"] if e["result"]=="Hariti"])
        for row in [*self.entities.values(),*self.skills.values(),*self.snapshot["specials"],self.snapshot["rules"],self.snapshot["rules"]["metadata"]]:
            self.assertIn(row["source_id"],self.sources)
        for p in self.entities.values():
            self.assertIn(p["name_ja_source_id"],self.sources)
            self.assertLessEqual(set(p["condition_source_ids"]),self.sources.keys())
            self.assertEqual(bool(p["condition"]),bool(p["condition_source_ids"]))
        for s in self.sources.values():
            self.assertEqual(s["status"]=="Conflicting",bool(s["conflicts"]))
        self.assertEqual(len({p["name_ja"] for p in self.entities.values()}),187)

    def test_corrupted_charts_and_reference_rejected(self):
        raw=deepcopy(self.raw);raw["fusion-chart"]["table"][0][1]="Fortune"
        with self.assertRaisesRegex(ValueError,"Independent original P4 normal chart mismatch"):p4.build(raw)
        raw=deepcopy(self.raw);raw["fusion-chart"]["table"][12][9]="Strength"
        with self.assertRaisesRegex(ValueError,"Unreviewed original PS2 Omoteura triple chart divergence"):p4.build(raw)
        raw=deepcopy(self.raw);raw["p4_reference_recipes"]["specials"][p4.WORLD].pop()
        with self.assertRaisesRegex(ValueError,"Original P4 independent fixed reference mismatch"):p4.build(raw)

    def test_corrupted_original_skill_and_affinities_rejected(self):
        raw=deepcopy(self.raw);raw["demon-data"]["Izanagi"]["skills"]["Zio"]=3883
        with self.assertRaisesRegex(ValueError,"Invalid original P4 learned skill"):p4.build(raw)
        raw=deepcopy(self.raw);raw["demon-data"]["Izanagi"]["resists"]="S--swSn-"
        with self.assertRaisesRegex(ValueError,"Invalid original P4 base fields"):p4.build(raw)
        raw=deepcopy(self.raw);raw["demon-data"]["Fortuna"]["skills"]["Wind Boost"]=40
        with self.assertRaisesRegex(ValueError,"Unreviewed original P4 level correction"):p4.build(raw)
        raw=deepcopy(self.raw);raw["p4_reference"]["attack_costs_wikidot"]["Megido"]=1015
        with self.assertRaisesRegex(ValueError,"Independent original P4 attack skill cost mismatch"):p4.build(raw)

    def test_tampered_pinned_bytes_rejected_before_parse(self):
        with TemporaryDirectory() as tmp:
            temp=Path(tmp);(temp/"raw").mkdir()
            (temp/"checksums_p4.json").write_bytes((p4.DIR/"checksums_p4.json").read_bytes())
            (temp/"raw"/"comp-config.json").write_text("{}",encoding="utf-8")
            with patch.object(p4,"DIR",temp),patch.object(p4,"RAW",temp/"raw"):
                with self.assertRaisesRegex(ValueError,"Unexpected bytes in comp-config.json"):p4.inputs()
