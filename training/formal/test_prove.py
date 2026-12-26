"""Small offline checks for the arithmetic and evidence reader. No solver."""

import tempfile
import unittest
from pathlib import Path

from prove import MUTATIONS, RTL, prepare, replay, signed


def mock_wave(prior, reset, clear, enable, x, y, expected, observed):
    fields = zip((prior, reset, clear, enable, x, y, expected, observed),
                 (32, 1, 1, 1, 8, 8, 32, 32))
    bits = "".join(format(value % (1 << width), f"0{width}b")
                   for value, width in fields)
    return {"signal": [{"name": "trace", "wave": "4==",
                        "data": ["", "0" * 115, bits]}]}


class Checks(unittest.TestCase):
    def test_byte_expansion(self):
        for x in range(-128, 128):
            for y in range(-128, 128):
                low = sum((x << j) for j in range(7) if y & (1 << j))
                expanded = low - ((x << 7) if y < 0 else 0)
                self.assertEqual(signed(expanded, 16), x * y)

    def test_fault_effects(self):
        # Synthetic parser fixtures, separate from the SAT-generated evidence.
        cases = {
            "add": (4, 0, 0, 1, 3, 4, 16, 11),
            "unsigned": (1, 0, 0, 1, -128, 1, -127, 65409),
            "priority": (-5, 0, 1, 1, 1, 2, 0, -3),
            "drop_clear": (19, 0, 1, 0, 7, 9, 0, 19),
            "floor": (-2147483648, 0, 0, 1, 1, -1, 2147483647, -2147483648),
            "hold": (-1, 0, 0, 0, -128, -128, -1, 16383),
            "clip": (2147483647, 0, 0, 1, 1, 1, -2147483648, 2147483647),
        }
        self.assertEqual(set(cases), set(MUTATIONS))
        for name, values in cases.items():
            self.assertEqual(tuple(replay(name, mock_wave(*values)).values()), values)

    def test_fixture_integrity(self):
        with tempfile.TemporaryDirectory() as name:
            work = Path(name)
            rtl = RTL.read_bytes()
            with self.assertRaisesRegex(ValueError, "hash mismatch"):
                prepare(work, rtl + b" ")
            self.assertEqual(list(work.iterdir()), [])
            prepare(work, rtl)
            script = (work / "verify.ys").read_bytes().decode("ascii")
            self.assertEqual(script.count("-verify"), 2)
            self.assertEqual(script.count("-falsify"), len(MUTATIONS))
            for name in MUTATIONS:
                self.assertNotEqual((work / (name + ".sv")).read_bytes(), rtl)
                self.assertIn(f"-dump_json {name}.json", script)

    def test_bad_evidence(self):
        wave = mock_wave(4, 0, 0, 1, 3, 4, 16, 11)
        with self.assertRaises(ValueError):
            replay("hold", wave)
        with self.assertRaises(ValueError):
            replay("add", mock_wave(4, 0, 0, 1, 3, 4, 16, 16))
        wave["signal"][0]["data"][-1] = "x" * 115
        with self.assertRaises(ValueError):
            replay("add", wave)
        with self.assertRaises(ValueError):
            replay("add", {"signal": []})


if __name__ == "__main__":
    unittest.main()
