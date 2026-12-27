import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "software"))
from arena_a0 import dot_program, run, CLEAR, STATUS


class A0SDKTests(unittest.TestCase):
    def test_bad_input(self):
        for a,b in (([],[]),([1],[1,2]),([128],[0]),([True],[1])):
            with self.assertRaises(ValueError):
                run(dot_program(a,b), lambda op,data: self.fail("unexpected I/O"))

    def test_no_fallback(self):
        calls = []
        def broken(op,data):
            calls.append(op)
            return 0
        with self.assertRaises(RuntimeError):
            run(dot_program([1],[2]), broken)
        self.assertEqual(calls,[CLEAR,STATUS])
