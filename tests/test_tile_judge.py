"""Tile-001 judge tests. Standard library only."""
import copy
from fractions import Fraction
import json
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import collect_tile  # noqa: E402
import tile_judge as tj  # noqa: E402


def baseline(name):
    return json.loads((ROOT / "tile/baselines" / (name + ".json")).read_text())


def tile(name, board=None, **change):
    entry = baseline(name)
    for k, v in change.items():
        entry[k] = v
    board = board or tj.load_board(name)
    tj.validate(entry, board)
    return tj.Tile(entry, board)


def tick(plan):
    """A second cycle model, written separately: one clock at a time, with explicit queues.

    It shares only the per-job costs with the judge. Everything about order, slots and
    channel sharing is decided here by looking at the state of the machine each clock.
    """
    t = plan.t
    nb, nr, nc = len(plan.tokens), len(plan.rows), len(plan.cols)
    total = nb * nr * nc
    loads, busy, inputs = [], [], []
    for i in range(total):
        b, rest = divmod(i, nr * nc)
        r, c = divmod(rest, nc)
        bytes_in, cyc, _ = plan.job(b, r, c)
        loads.append(tj.up(bytes_in, t.in_rate))
        busy.append(cyc)
        inputs.append(plan.x_resident and r == 0)
    queue = []                 # requests for the shared or the input channel, in order
    out_queue = []             # requests for a separate output channel
    has_data, asked, done = set(), 0, 0
    array = None               # (job, last clock)
    result_slots = plan.results
    channel = {"in": None, "out": None}
    unit_until = 0
    finished = 0
    draining = []              # clocks at which a result slot comes back
    clock = 0
    while finished < nb * nr or done < total:
        # 1. Things that end now.
        if array and array[1] == clock:
            job = array[0]
            array = None
            done += 1
            if job % nc == nc - 1:
                (queue if t.shared else out_queue).append(("drain", job // nc, clock))
        for name in channel:
            if channel[name] and channel[name][1] == clock:
                kind, what, _ = channel[name][0]
                if kind == "load":
                    has_data.add(what)
                channel[name] = None
        while draining and draining[0] <= clock:
            draining.pop(0)
            result_slots += 1
            finished += 1
        # 2. Ask for loads whose space is free: a job slot, and room for a new batch of inputs.
        while asked < total and asked - done < plan.slots:
            if inputs[asked]:
                batch = asked // (nr * nc)
                if batch - done // (nr * nc) >= plan.batches_held:
                    break
            if loads[asked]:
                queue.append(("load", asked, clock))
            else:
                has_data.add(asked)
            asked += 1
        # 3. Start transfers. Strict order; a load waits out its latency at the head of the queue.
        for name, q in (("in", queue), ("out", out_queue)):
            while q and channel[name] is None:
                kind, what, since = q[0]
                if kind == "load":
                    if clock < since + t.latency:
                        break
                    channel[name] = (q.pop(0), clock + loads[what])
                else:
                    if clock < unit_until:
                        break
                    b, r = divmod(what, nr)
                    size, unit = plan.drain(b, r)
                    n = tj.up(size, t.out_rate)
                    drain = q.pop(0)
                    if n:
                        channel[name] = (drain, clock + n)
                    unit_until = clock + max(n, unit)
                    draining.append(unit_until)
        # 4. Start the next job when it has data, the array is idle and a result slot is free.
        if array is None and done < total and done in has_data:
            if done % nc or result_slots:
                if done % nc == 0:
                    result_slots -= 1
                array = (done, clock + busy[done])
        clock += 1
    return max([clock - 1, unit_until])


def random_tile(rng):
    """Small random machines on a small random board, for comparing the two cycle models."""
    board = copy.deepcopy(tj.load_board("shuttle"))
    board["channel"] = {"in_bytes_per_cycle": [rng.randint(1, 9), rng.randint(1, 3)],
                        "out_bytes_per_cycle": [rng.randint(1, 9), rng.randint(1, 3)],
                        "shared": rng.random() < .6, "latency_cycles": rng.choice([0, 1, 3, 20])}
    if board["channel"]["shared"]:
        board["channel"]["out_bytes_per_cycle"] = board["channel"]["in_bytes_per_cycle"]
    board["job_overhead_cycles"] = rng.randint(0, 3)
    board["weights_live"] = rng.choice(["channel", "channel", "on_chip"])
    for mem in board["memories"].values():
        mem["ports"] = rng.choice([1, 2])
    names = list(board["memories"])
    entry = baseline("shuttle")
    entry.update(tiles=rng.randint(1, 3), rows=rng.randint(1, 5), lanes=rng.choice([8, 16]),
                 dataflow=rng.choice(["output_stationary", "weight_stationary"]),
                 block={"rows": rng.randint(1, 6), "cols": 8 * rng.randint(1, 3), "tokens": rng.randint(1, 4)},
                 requant=rng.randint(1, 4))
    for b in tj.BUFFERS:
        entry[b] = {"memory": rng.choice(names[:4]), "count": rng.randint(1, 12)}
    tj.validate(entry, board)
    return tj.Tile(entry, board)


class CycleModel(unittest.TestCase):
    def test_hand_table(self):
        """16x8 INT8 weights, 64 inputs, one byte in and one byte out per cycle, by hand."""
        board = tj.load_board("shuttle")
        board["channel"]["latency_cycles"] = 0
        board["job_overhead_cycles"] = 0
        board["memories"]["one_input"] = {"words": 1, "bits": 64, "ports": 2, "area_um2": 0}
        one = {"rows": 16, "cols": 8, "tokens": 1}
        # Weights kept, one input and one result held. The next input can arrive while a result
        # leaves on the other pins, but the array waits: 128 + 8, then 64 * (16 + 16).
        t = tile("shuttle", board, block=one, input_buffer={"memory": "one_input", "count": 1})
        self.assertEqual(tj._matmul(t, 16, 8, 64, "int8")["cycles"], 128 + 8 + 64 * 32)
        # Room for the next input and the next result: one input every 16 cycles, plus the way in and out.
        t = tile("shuttle", board, block=one, input_buffer={"memory": "one_input", "count": 2},
                 result_buffer={"memory": "latch_16x32", "count": 2})
        self.assertEqual(tj._matmul(t, 16, 8, 64, "int8")["cycles"], 128 + 8 + 64 * 16 + 16)
        # Weights do not fit: every input brings all 128 weights again, so the pins set the pace.
        t = tile("shuttle", board, block={"rows": 4, "cols": 8, "tokens": 1},
                 weight_buffer={"memory": "latch_16x8", "count": 4})
        self.assertGreaterEqual(tj._matmul(t, 16, 8, 64, "int8")["cycles"], 64 * 128 + 512)
        self.assertLess(tj._matmul(t, 16, 8, 64, "int8")["cycles"], (64 * 128 + 512) * 1.02)

    def test_matches_clock_by_clock_model(self):
        rng = random.Random(1)
        compared = 0
        while compared < 400:
            t = random_tile(rng)
            shape = rng.randint(1, 40), rng.randint(1, 60), rng.randint(1, 12)
            try:
                plan = tj.Plan(t, *shape, "int8")
            except tj.Reject:
                continue
            if len(plan.tokens) * len(plan.rows) * len(plan.cols) > 150:
                continue
            compared += 1
            self.assertEqual(tj.cycles(plan), tick(plan), (t.entry, t.board["channel"], shape))

    def test_jumping_over_repeats_changes_nothing(self):
        rng = random.Random(2)
        compared = jumped = 0
        while compared < 400:
            t = random_tile(rng)
            shape = rng.randint(1, 400), rng.randint(1, 60), rng.randint(1, 60)
            try:
                plan = tj.Plan(t, *shape, "int8")
            except tj.Reject:
                continue
            compared += 1
            self.assertEqual(tj.cycles(plan), tj.cycles(plan, skip=False), (t.entry, t.board["channel"], shape))

    def test_no_design_beats_its_channel_or_its_array(self):
        rng = random.Random(3)
        for _ in range(150):
            t = random_tile(rng)
            M, K, B = rng.randint(1, 60), rng.randint(1, 60), rng.randint(1, 20)
            try:
                one = tj._matmul(t, M, K, B, "int8")
            except tj.Reject:
                continue
            self.assertGreaterEqual(one["cycles"], tj.channel_time(t, one))
            self.assertGreaterEqual(one["cycles"] * t.T * t.R * t.L, M * K * B)
            if t.on_chip:
                self.assertEqual((one["in"], one["out"]), (0, 0))
                continue
            # All weights and inputs arrive at least once, all results leave exactly once.
            self.assertGreaterEqual(one["in"], M * K + K * B)
            self.assertEqual(one["out"], M * B)

    def test_job_counts_match_a_full_listing(self):
        rng = random.Random(4)
        for _ in range(60):
            t = random_tile(rng)
            shape = rng.randint(1, 60), rng.randint(1, 60), rng.randint(1, 20)
            try:
                plan = tj.Plan(t, *shape, "int8")
            except tj.Reject:
                continue
            jobs = [plan.job(b, r, c) for b in range(len(plan.tokens)) for r in range(len(plan.rows))
                    for c in range(len(plan.cols))]
            one = tj._matmul(t, *shape, "int8")
            self.assertEqual(one["in"], sum(j[0] for j in jobs))
            self.assertEqual(one["steps"], sum(j[2]["steps"] for j in jobs))
            self.assertEqual(one["memory"], sum(j[2]["memory"] for j in jobs))


class Physics(unittest.TestCase):
    """Free storage, ports or bandwidth would show up here."""

    def cost(self, t, *shape):
        return tj._matmul(t, *shape)["cycles"]

    def test_one_batch_of_inputs_needs_its_own_space(self):
        # Found while attacking the judge: inputs that stay for a whole batch were once
        # allowed to be joined by the next batch without any extra space.
        board = tj.load_board("shuttle")
        board["memories"]["one_input"] = {"words": 1, "bits": 64, "ports": 2, "area_um2": 0}
        block = {"rows": 16, "cols": 8, "tokens": 1}
        one, two = (tile("shuttle", board, block=block, input_buffer={"memory": "one_input", "count": n},
                         result_buffer={"memory": "latch_16x32", "count": 2}) for n in (1, 2))
        self.assertGreater(self.cost(one, 16, 8, 64, "int8"), self.cost(two, 16, 8, 64, "int8"))

    def test_narrow_weight_buffer_slows_the_array(self):
        wide = tile("dram")
        narrow = tile("dram", weight_buffer={"memory": "sram_2048x39", "count": 20})
        self.assertGreater(self.cost(narrow, 4096, 4096, 256, "q4g32"), 1.5 * self.cost(wide, 4096, 4096, 256, "q4g32"))

    def test_single_port_memory_pays_for_filling(self):
        board = tj.load_board("dram")
        single = tile("dram", board)
        dual = copy.deepcopy(board)
        for mem in dual["memories"].values():
            mem["ports"] = 2
        self.assertGreater(self.cost(single, 4096, 4096, 256, "q4g32"),
                           self.cost(tile("dram", dual), 4096, 4096, 256, "q4g32"))

    def test_block_that_does_not_fit_is_rejected(self):
        for b in tj.BUFFERS:
            entry = baseline("dram")
            entry[b] = {"memory": "sram_64x32", "count": 1}
            with self.assertRaisesRegex(tj.Reject, b):
                tj.score(entry)

    def test_generating_is_bandwidth_bound_and_reading_is_array_bound(self):
        base, big = tile("dram"), tile("dram", tiles=8)
        dense = base.board["workloads"][0]
        a, b = tj.workload(base, dense), tj.workload(big, dense)
        self.assertLess(b["decode_tokens_per_s"] / a["decode_tokens_per_s"], 1.01)
        self.assertGreater(a["decode_tokens_per_s"], .95 * a["channel_ceiling_tokens_per_s"])
        # 7.5 billion weights at 4.5 bits, the cache at 1,152 tokens, 26.88 GB/s.
        weights = (32 * (4096 * 4096 * 2 + 2 * 1024 * 4096 + 3 * 14336 * 4096) + 128256 * 4096) * 4.5 / 8
        cache = 32 * 2 * 8 * 128 * 1152
        self.assertAlmostEqual(a["channel_ceiling_tokens_per_s"], 26.88e9 / (weights + cache), delta=.02)

    def test_on_chip_model_must_really_fit(self):
        """The whole model and the whole live state have to be paid for in memory."""
        base = tile("onchip")
        w = base.board["workloads"][0]
        shape = tj.MODELS["recurrent-10m"]
        d, ff = shape["dim"], shape["ff"]
        weights = shape["layers"] * (4 * d * d + 3 * d * ff) + shape["vocab"] * d
        self.assertGreater(weights, 9.5e6)
        # 2 bits per weight plus a 16-bit scale per 128 weights.
        self.assertGreaterEqual(base.T * base.cap["weight_buffer"], weights * 2.125)
        with self.assertRaisesRegex(tj.Reject, "whole model"):
            tj.workload(tile("onchip", weight_buffer={"memory": "sram_1024x32", "count": 155}), w)
        with self.assertRaisesRegex(tj.Reject, "live state"):
            tj.workload(tile("onchip", input_buffer={"memory": "sram_64x96", "count": 5}), w)

    def test_on_chip_token_by_hand(self):
        """One 256x256 step on the baseline: 4 tiles, 16 rows, 64 lanes, blocks of 64 x 256."""
        t = tile("onchip")
        # 4 row groups x 4 lane groups, 8 overhead, 3 cycles to write 256 results into a 768-bit
        # buffer, 4 to read 64 x 40-bit sums out of a 768-bit buffer, then 64 results through 8 lanes.
        self.assertEqual(self.cost(t, 256, 256, 1, "t5g128"), 16 + 8 + 3 + 4 + 8)
        r = tj.workload(t, t.board["workloads"][0])
        self.assertLess(r["first_token_s"], r["answer_s"])
        self.assertAlmostEqual(r["answer_s"], r["first_token_s"] + 63 * r["token_s"], delta=1e-6)
        # A larger array helps here, unlike on the memory-bound board.
        big = tj.workload(tile("onchip", rows=32), t.board["workloads"][0])
        self.assertLess(big["answer_s"], .9 * r["answer_s"])

    def test_drafting_helps_dense_and_hurts_experts(self):
        """The two bandwidth tricks do not multiply: drafts call different experts."""
        t = tile("dram", draft_tokens={"dense-8b": 2, "ternary-8b": 2, "moe-20b": 2})
        got = {w["id"]: tj.workload(t, w) for w in t.board["workloads"]}
        self.assertGreater(got["dense-8b"]["decode_tokens_per_s"], 1.4 * got["dense-8b"]["plain_decode_tokens_per_s"])
        self.assertLess(got["moe-20b"]["decode_tokens_per_s"], got["moe-20b"]["plain_decode_tokens_per_s"])
        loads = tj.expert_loads(4)
        self.assertEqual(sum(c * n for c, n in loads.items()), 16)   # four experts for each of four tokens
        self.assertGreater(sum(loads.values()), 12)                  # about 13 different ones, not 4

    def test_area_grows_with_every_part(self):
        for name in tj.boards():
            entry, size = baseline(name), tj.area(tile(name))["area_um2"]
            for change in ({"rows": entry["rows"] + 1}, {"requant": entry["requant"] + 1},
                           {"acc_bits": entry["acc_bits"] + 1}, {"dataflow": "weight_stationary"},
                           *({b: {**entry[b], "count": entry[b]["count"] + 1}} for b in tj.BUFFERS)):
                self.assertGreater(tj.area(tile(name, **change))["area_um2"], size, change)
            if name != "onchip":  # there, fewer tiles must each hold more of the model
                self.assertAlmostEqual(size / entry["tiles"], tj.area(tile(name, tiles=1))["area_um2"], delta=1)

    def test_too_big_is_rejected(self):
        with self.assertRaisesRegex(tj.Reject, "shuttle block"):
            tj.area(tile("shuttle", tiles=16))
        with self.assertRaisesRegex(tj.Reject, "board limit"):
            tj.area(tile("dram", tiles=64))


class Answers(unittest.TestCase):
    def test_accumulator_width_is_exact(self):
        """The narrowest accumulator that holds the widest sum passes; one bit less fails."""
        for name, enough in (("shuttle", 23), ("dram", 41), ("onchip", 34)):
            self.assertEqual(tj.check_answers(tile(name, acc_bits=enough))["status"], "exact")
            with self.assertRaisesRegex(tj.Reject, "accumulator"):
                tj.check_answers(tile(name, acc_bits=enough - 1))

    def test_every_dataflow_and_edge_gives_the_plain_answer(self):
        rng = random.Random(5)
        for _ in range(40):
            t = random_tile(rng)
            M, K, B = rng.randint(1, 20), rng.randint(1, 60), rng.randint(1, 6)
            for fmt in ("int8", "q4g32"):
                f = tj.FORMATS[fmt]
                if f["group"]:  # boards with group scales only allow blocks of whole groups
                    t.block = (t.block[0], 32 * rng.randint(1, 2), t.block[2])
                W = [[rng.randint(f["lo"], f["hi"]) for _ in range(K)] for _ in range(M)]
                X = [[rng.randint(-128, 127) for _ in range(B)] for _ in range(K)]
                S = [[rng.randint(0, 65535) for _ in range(tj.up(K, 32))] for _ in range(M)]
                t.acc_bits = 48
                self.assertEqual(tj.execute(t, W, S, X, f["group"]), tj.golden(W, S, X, f["group"]))

    def test_a_schedule_that_skips_work_is_caught(self):
        t = tile("shuttle")
        real = tj.pieces, tj.execute
        try:
            tj.execute = lambda t, W, S, X, g: [[v + 1 for v in row] for row in tj.golden(W, S, X, g)]
            with self.assertRaisesRegex(tj.Reject, "wrong answers"):
                tj.check_answers(t)
        finally:
            tj.pieces, tj.execute = real


class Entries(unittest.TestCase):
    def test_baselines_keep_their_scores(self):
        """Pinned results. A change here is a new board version, not a quiet edit."""
        want = json.loads((ROOT / "tests/tile_baseline_scores.json").read_text())
        have = {}
        for p in sorted((ROOT / "tile/baselines").glob("*.json")):
            r = tj.score(tj.parse(p.read_bytes()))
            self.assertTrue(r["provisional"])
            self.assertEqual(r["evidence"]["cycles"], "modelled")
            have[p.stem] = {"area_um2": r["area_um2"], "workloads": r["workloads"]}
        self.assertEqual(have, want)

    def test_hostile_files_are_rejected(self):
        good = json.dumps(baseline("shuttle"))
        bad = [b"", b"[]", b"null", b"[" * 4000, b"\xff\xfe", b" " * 5000, b'{"schema": NaN}',
               good.replace('"tiles": 1', '"tiles": 1, "tiles": 2').encode(),
               good.replace('"tiles": 1', '"tiles": 1.0').encode(),
               good.replace('"tiles": 1', '"tiles": 1e0').encode(),
               good.replace('"tiles": 1', '"tiles": true').encode(),
               good.replace('"tiles": 1', '"tiles": 0').encode(),
               good.replace('"tiles": 1', '"tiles": -1').encode(),
               good.replace('"tiles": 1', '"tiles": ' + "9" * 3000).encode(),
               good.replace('"tiles": 1', '"tiles": 1, "clock_hz": 9').encode(),
               good.replace('"tiles": 1, ', '').encode(),
               good.replace('"lanes": 8', '"lanes": 12').encode(),
               good.replace('"shuttle"', '"../boards/shuttle"').encode(),
               good.replace("latch_16x8", "free_ram").encode(),
               good.replace('"model": "none"', '"model": "<script>"').encode(),
               good.replace('"model": "none"', '"model": "a\\nb"').encode(),
               good.replace('"cols": 8', '"cols": 12').encode()]
        for data in bad:
            with self.assertRaises(tj.Reject, msg=data[:80]):
                tj.score(tj.parse(data))

    def test_one_bad_entry_does_not_block_the_board(self):
        real = tj.entries
        good = (ROOT / "tile/baselines/shuttle.json").read_bytes()
        try:
            tj.entries = lambda: [("good", "good.json", good), ("bad", "bad.json", b"{}")]
            text = tj.render()
        finally:
            tj.entries = real
        self.assertIn("[good](good.json) | 248,300", text)
        self.assertIn("## Not scored", text)
        self.assertIn("[bad](bad.json)", text)

    def test_front(self):
        axes = [["speed", "max"], ["area", "min"]]
        self.assertEqual(tj.front([(10, 5), (10, 5), (9, 5), (20, 9), (1, 1)], axes), [True, True, False, True, True])

    def test_sources_are_stated(self):
        for name in tj.boards():
            board = tj.load_board(name)
            self.assertTrue(board["sources"])
            for w in board["workloads"]:
                self.assertTrue(all(way in ("min", "max") for _, way in w["axes"]))
        # Latch areas follow the stated formula from the library cells.
        for mem in ("latch_8x8", "latch_16x8", "latch_32x8", "latch_16x32"):
            m = tj.load_board("shuttle")["memories"][mem]
            w, b = m["words"], m["bits"]
            self.assertAlmostEqual(m["area_um2"], w * b * 15.0144 + (w - 1) / 3 * b * 26.2752
                                   + w * (17.5168 + 2 * 6.256), delta=.1)


class Intake(unittest.TestCase):
    """The collector, on a throwaway repository."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.git("init", "-q", "-b", "main")
        self.write("tile/baselines/shuttle.json", (ROOT / "tile/baselines/shuttle.json").read_bytes())
        self.write("tools/tile_judge.py", b"trusted\n")
        self.base = self.commit()

    def git(self, *args):
        return subprocess.check_output(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                                        "-c", "commit.gpgsign=false", *args], cwd=self.dir, text=True).strip()

    def write(self, path, data):
        p = self.dir / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "x")
        return self.git("rev-parse", "HEAD")

    def entry(self, **change):
        return json.dumps({**baseline("shuttle"), **change}).encode()

    def test_one_new_file_is_accepted(self):
        self.write("tile/entries/alice-1/tile.json", self.entry(rows=2))
        path, data = collect_tile.check(self.commit(), self.base, cwd=self.dir)
        self.assertEqual(path, "tile/entries/alice-1/tile.json")
        self.assertEqual(tj.parse(data)["rows"], 2)

    def refuse(self, why):
        with self.assertRaisesRegex(SystemExit, why):
            collect_tile.check(self.commit(), self.base, cwd=self.dir)

    def test_changing_the_judge_is_refused(self):
        self.write("tile/entries/alice-1/tile.json", self.entry(rows=2))
        self.write("tools/tile_judge.py", b"mine\n")
        self.refuse("exactly one file")

    def test_other_places_are_refused(self):
        self.write("tile/baselines/mine.json", self.entry(rows=2))
        self.refuse("must be tile/entries")

    def test_links_are_refused(self):
        p = self.dir / "tile/entries/alice-1/tile.json"
        p.parent.mkdir(parents=True)
        p.symlink_to("../../baselines/shuttle.json")
        self.refuse("regular file")

    def test_copies_are_refused(self):
        self.write("tile/entries/alice-1/tile.json",
                   self.entry(credit={"model": "other", "effort": "max", "discovery": "GitHub"}))
        self.refuse("already on main")

    def test_big_files_are_refused(self):
        self.write("tile/entries/alice-1/tile.json", self.entry() + b" " * 5000)
        self.refuse("1 to 4096 bytes")


if __name__ == "__main__":
    unittest.main()
