import json, sys, tempfile, unittest
from decimal import Decimal
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import gc_judge as g

class TestGE(unittest.TestCase):
    def test_functions_and_precedence(self):
        for a in (0,1):
            for b in (0,1):
                for s in (0,1):
                    v={"A":a,"B":b,"S":s}
                    self.assertEqual(g.boolean_function("(A&!S) | (B&S)",v), b if s else a)
                    self.assertEqual(g.boolean_function("!A | !B",v),1-(a&b))
                    self.assertEqual(g.boolean_function("A|B&S",v),a|(b&s))
        for bad in ("A + B","A B","A & (B","foo","A; B"):
            with self.assertRaises(g.Rejected):
                g.boolean_function(bad,{"A":0,"B":1})

    def test_library_hash_and_reference(self):
        with self.assertRaises(g.Rejected): g.parse_library(b"fake")
        body='''library ("example") {
    cell ("sky130_fd_sc_hd__nand2_1") {
        area : 3.7536000000;
        pin ("A") {
            direction : "input";
        }
        pin ("B") {
            direction : "input";
        }
        pin ("Y") {
            direction : "output";
            function : "(!A) | (!B)";
        }
    }
    cell ("sky130_fd_sc_hd__lpflow_inputiso1p_1") {
        area : 1.0000000000;
    }
}
'''
        lib,filtered=g.parse_library(body.encode(),verify=False)
        self.assertEqual(set(lib),{g.NAND})
        self.assertEqual(lib[g.NAND]["area"],Decimal("3.7536"))
        self.assertEqual(lib[g.NAND]["truth"],(1,1,1,0))
        self.assertNotIn(b"lpflow",filtered)
        self.assertEqual(lib[g.NAND]["polynomial"],(((),1),(("A","B"),-1)))
        with self.assertRaises(g.Rejected):
            g.parse_library(body.replace("3.7536000000","3.5").encode(),verify=False)

    def test_vectors(self):
        count,hash_,masks=g.vector_masks()
        self.assertEqual(count,75540)
        self.assertEqual(len(masks),160)
        self.assertEqual(hash_,"10fdd1936a39fbfc1006889a8162b5be347cee37caa02ef5c6c587706f7d3b6a")

    def test_unknown_cells_and_duplicate_driver(self):
        m={"ports":{"a":{"direction":"input","bits":list(range(2,66))},"b":{"direction":"input","bits":list(range(66,130))},"result":{"direction":"output","bits":[130]*32}},
           "cells":{"gate":{"type":"$_AND_","connections":{"A":[2],"B":[66],"Y":[130]}}}}
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"mapped.json"
            p.write_text(json.dumps({"modules":{"dot8":m}}))
            self.assertEqual(g.load_netlist(p,g.generic_models())[3]["$_AND_"],1)
            m["cells"]["dup"]=dict(m["cells"]["gate"])
            p.write_text(json.dumps({"modules":{"dot8":m}}))
            with self.assertRaises(g.Rejected): g.load_netlist(p,g.generic_models())
            del m["cells"]["dup"]
            m["cells"]["gate"]["type"]="unknown"
            p.write_text(json.dumps({"modules":{"dot8":m}}))
            with self.assertRaises(g.Rejected): g.load_netlist(p,g.generic_models())

    def test_mapped_area_is_not_logic_count(self):
        self.assertEqual(Decimal("11.2608")/g.NAND_AREA,Decimal(3))
        self.assertNotEqual(Decimal("23.7738")/g.NAND_AREA,Decimal(1))

if __name__=="__main__": unittest.main()
