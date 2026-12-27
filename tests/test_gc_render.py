import copy,json,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from render_gc import validate,eligible
from gc_judge import sha
from fast_judge import Rejected

class TestQualification(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=json.loads((ROOT/"docs/gc-results.json").read_text())
        # Build an immutable unit-test source fixture from the published pilot.
        # A newly merged generic entry must not make old renderer fixtures fail.
        source=[{"pr":r["pr"],"author":r["author"],"path":r["path"],"merge_sha":r["merge_sha"],"rtl_sha256":r["rtl_sha256"],"cells":r["generic_cells"],"exact_proof":True,"negative_control":True,"vectors":75540} for r in cls.data["records"] if r["pr"] is not None]
        cls.raw=json.dumps({"records":source}).encode();cls.data["generic_board_sha256"]=sha(cls.raw)
    def test_all_existing_sources(self):
        b,rows=validate(copy.deepcopy(self.data),self.raw)
        self.assertEqual(b["nand2_equivalent"],"6180.000000")
        self.assertEqual(len(rows),len(json.loads(self.raw)["records"]))
        self.assertEqual(sum(eligible(r) for r in rows),self.data["qualified_external_count"])
    def test_bad_flags_and_missing_pr_fail_closed(self):
        for mutation in ("missing","false_pass","wrong_source","wrong_area","wrong_period"):
            x=copy.deepcopy(self.data)
            if mutation=="missing": x["records"].pop()
            elif mutation=="false_pass":
                bad=x["records"][1]
                bad["timing"]["timing_pass"]=not bad["timing"]["timing_pass"]
            elif mutation=="wrong_source": x["records"][1]["rtl_sha256"]="0"*64
            elif mutation=="wrong_area": x["records"][1]["nand2_equivalent"]="1"
            else: x["timing_contract"]["period_ns"]="100"
            with self.assertRaises(Rejected): validate(x,self.raw)
if __name__=="__main__":unittest.main()
