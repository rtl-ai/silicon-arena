import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import update_leaderboard as board


class BoardTests(unittest.TestCase):
    def setUp(self):
        self.data = board.load(board.ROOT / "docs/leaderboard.json")
        self.record = copy.deepcopy(next(r for r in self.data["records"] if r["pr"] == 18))
        self.pr = {"number": 99, "merged_at": "2026-12-02T02:00:00Z", "base": {"ref": "main"},
                   "head": {"sha": "a"*40}, "merge_commit_sha": "b"*40,
                   "user": {"login": "external", "type": "User"}}
        self.files = [{"filename": "submissions/external-test/dot8.sv", "status": "added", "sha": "c"*40}]

    def test_seed(self):
        self.assertIn(self.record, board.validate_board(self.data, check_git=False))
        self.assertEqual(self.record["cells"], 1953)

    def test_ties_and_order(self):
        second = dict(self.record, pr=99, path="submissions/other/dot8.sv")
        third = dict(self.record, pr=100, path="submissions/third/dot8.sv", cells=2000)
        self.assertEqual([rank for rank, _ in board.ranked([third, second, self.record])], [1, 1, 3])

    def test_only_merged_exact_submission(self):
        self.assertEqual(board.eligible(self.pr, self.files, set())["pr"], 99)
        self.assertIsNone(board.eligible(dict(self.pr, merged_at=None), self.files, set()))
        self.assertIsNone(board.eligible(dict(self.pr, user={"login":"rtl-ai","type":"User"}), self.files, set()))
        self.assertIsNone(board.eligible(dict(self.pr, user={"login":"helper[bot]","type":"Bot"}), self.files, set()))
        self.assertIsNone(board.eligible(self.pr, self.files, {99}))
        self.assertIsNone(board.eligible(self.pr, self.files + [{"filename":"tools/judge.py","status":"added"}], set()))
        self.assertIsNone(board.eligible(self.pr, [dict(self.files[0], status="modified")], set()))

    def test_invalid_evidence(self):
        with self.assertRaises(ValueError):
            board.ordered([self.record, self.record])
        for change in ({"exact_proof":False}, {"negative_control":False}, {"vectors":1},
                       {"vectors_sha256":"0"*64}, {"cells":True}, {"author":"rtl-ai"},
                       {"path":"../dot8.sv"}, {"model":"guessed agent"}):
            with self.assertRaises(ValueError):
                board.validate(dict(self.record, **change))

    def test_all_gates_required(self):
        rtl = self.record["rtl_sha256"]
        proof = {"status":"proved", "baseline":4069, "generic_cells":1953,
                 "candidate_sha256":rtl, "reference_sha256":board.REF, "yosys_version":"Yosys 0.33 (test)"}
        ref = {"status":"pass","vectors":75540,"vectors_sha256":board.VEC,"rtl_sha256":board.REF}
        bad = {"status":"rejected"}
        cand = dict(ref, rtl_sha256=rtl)
        self.assertEqual(board.gates(proof,ref,bad,cand,rtl),1953)
        for args in ((dict(proof,status="timeout"),ref,bad,cand),
                     (dict(proof,baseline=1),ref,bad,cand),
                     (proof,ref,dict(bad,status="pass"),cand),
                     (proof,ref,bad,dict(cand,vectors=1)),
                     (proof,ref,bad,dict(cand,rtl_sha256="0"*64)),
                     (proof,ref,bad,dict(cand,vectors_sha256="0"*64))):
            with self.assertRaises(ValueError):
                board.gates(*args,rtl)


if __name__ == "__main__":
    unittest.main()
