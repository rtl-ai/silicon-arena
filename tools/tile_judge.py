#!/usr/bin/env python3
"""Tile-001 judge: score one accelerator tile described by one tile.json.

An entry is data. This file parses it, checks it against a fixed board, runs its
schedule on real integers to check the answers, and then counts cycles, area and
energy. Nothing in an entry is executed. Python standard library only.

Rules and the full machine description: research/tile-001.md

    python3 tools/tile_judge.py score path/to/tile.json
    python3 tools/tile_judge.py board            # print the board
    python3 tools/tile_judge.py board --write    # refresh tile/BOARD.md
"""
import argparse
from collections import deque
from fractions import Fraction
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import random
import re
import sys

import submission_meta

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "tile-001/v0.1"
MAX_BYTES = 4096
MAX_SLOTS = 8  # the sequencer tracks at most eight loads and eight results
SCALE_MAX = 65535
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}")

# Weight formats. channel = bits per weight on the external channel, buffer = bits per
# weight in the weight buffer, both including the group scale. lo and hi bound the
# integer the dot8 sees. group 0 means no group scale.
FORMATS = {
    "int8": {"lo": -128, "hi": 127, "group": 0, "channel": Fraction(8), "buffer": Fraction(8)},
    "q4g32": {"lo": -8, "hi": 7, "group": 32, "channel": Fraction(9, 2), "buffer": Fraction(9, 2)},
    "mx4g32": {"lo": -12, "hi": 12, "group": 32, "channel": Fraction(17, 4), "buffer": Fraction(17, 4)},
    "t5g128": {"lo": -1, "hi": 1, "group": 128, "channel": Fraction(7, 4), "buffer": Fraction(17, 8)},
}


class Reject(Exception):
    """The entry does not meet a pass condition."""


def need(ok, why):
    if not ok:
        raise Reject(why)


def up(a, b=1):
    """Ceiling of a / b for integers or Fractions."""
    q = Fraction(a) / Fraction(b)
    return -(-q.numerator // q.denominator)


# --- entry -----------------------------------------------------------------------

def parse(data):
    """Parse tile.json bytes. Duplicate keys, floats and non-ASCII are errors."""
    need(0 < len(data) <= MAX_BYTES, "tile.json must be 1 to %d bytes" % MAX_BYTES)

    def pairs(items):
        out = dict(items)
        need(len(out) == len(items), "duplicate key")
        return out

    def no(token):
        raise Reject("only integers are allowed, not " + token[:20])

    def integer(token):
        need(len(token) <= 9, "integer too long")
        return int(token)

    try:
        return json.loads(data.decode("ascii"), object_pairs_hook=pairs, parse_float=no,
                          parse_constant=no, parse_int=integer)
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
        raise Reject("tile.json is not plain ASCII JSON: " + type(exc).__name__)


def keys(obj, names, where):
    need(isinstance(obj, dict), where + " must be an object")
    need(set(obj) == set(names), "%s needs exactly these keys: %s" % (where, ", ".join(names)))


def number(obj, key, low, high, where=""):
    v = obj[key]
    need(type(v) is int and low <= v <= high, "%s%s must be an integer from %d to %d" % (where, key, low, high))
    return v


def load_board(name, folder=ROOT / "tile/boards"):
    return json.loads((folder / (name + ".json")).read_text(encoding="utf-8"))


MODELS = json.loads((ROOT / "tile/models.json").read_text(encoding="utf-8"))
BUFFERS = ("weight_buffer", "input_buffer", "result_buffer")


def boards():
    names = [p.stem for p in (ROOT / "tile/boards").glob("*.json")]
    return sorted(names, key=lambda n: load_board(n)["order"])


def validate(entry, board=None):
    """Check shape and ranges. Returns the board the entry asked for."""
    need(isinstance(entry, dict) and isinstance(entry.get("board"), str) and entry["board"] in boards(),
         "board must be one of: " + ", ".join(boards()))
    board = board or load_board(entry["board"])
    names = ["schema", "board", "credit", "tiles", "rows", "lanes", "dataflow", "block", *BUFFERS,
             "acc_bits", "requant"]
    drafted = [w["id"] for w in board["workloads"] if w.get("draft")]
    if drafted:
        names.append("draft_tokens")
    keys(entry, names, "tile.json")
    need(entry["schema"] == SCHEMA, "schema must be " + SCHEMA)
    keys(entry["credit"], ("model", "effort", "discovery"), "credit")
    for k in ("model", "effort"):
        v = entry["credit"][k]
        need(isinstance(v, str) and re.fullmatch(submission_meta.LABEL, v), "credit." + k + " must be a short label")
    need(entry["credit"]["discovery"] in submission_meta.CHANNELS,
         "credit.discovery must be one of: " + ", ".join(submission_meta.CHANNELS))
    number(entry, "tiles", 1, 64)
    number(entry, "rows", 1, 64)
    need(number(entry, "lanes", 8, 64) in (8, 16, 32, 64), "lanes must be 8, 16, 32 or 64")
    need(entry["dataflow"] in ("output_stationary", "weight_stationary"),
         "dataflow must be output_stationary or weight_stationary")
    keys(entry["block"], ("rows", "cols", "tokens"), "block")
    number(entry["block"], "rows", 1, 1024, "block.")
    m = board["cols_multiple"]
    need(number(entry["block"], "cols", m, 16384, "block.") % m == 0, "block.cols must be a multiple of %d" % m)
    number(entry["block"], "tokens", 1, 1024, "block.")
    for b in BUFFERS:
        keys(entry[b], ("memory", "count"), b)
        need(isinstance(entry[b]["memory"], str) and entry[b]["memory"] in board["memories"],
             b + ".memory must be one of: " + ", ".join(board["memories"]))
        number(entry[b], "count", 1, 4096, b + ".")
    number(entry, "acc_bits", 16, 64)
    number(entry, "requant", 1, 64)
    if drafted:
        keys(entry["draft_tokens"], drafted, "draft_tokens")
        for w in drafted:
            number(entry["draft_tokens"], w, 0, 8, "draft_tokens.")
    return board


class Tile:
    """An entry on a board, with buffer capacity (bits) and width (bits per cycle) worked out."""

    def __init__(self, entry, board):
        self.entry, self.board = entry, board
        self.T, self.R, self.L = entry["tiles"], entry["rows"], entry["lanes"]
        self.weight_stationary = entry["dataflow"] == "weight_stationary"
        self.block = (entry["block"]["rows"], entry["block"]["cols"], entry["block"]["tokens"])
        self.acc_bits, self.requant = entry["acc_bits"], entry["requant"]
        self.cap, self.width, self.ports = {}, {}, {}
        for b in BUFFERS:
            mem = board["memories"][entry[b]["memory"]]
            self.cap[b] = entry[b]["count"] * mem["words"] * mem["bits"]
            self.width[b] = entry[b]["count"] * mem["bits"]
            self.ports[b] = mem["ports"]
        c = board["channel"]
        self.in_rate, self.out_rate = Fraction(*c["in_bytes_per_cycle"]), Fraction(*c["out_bytes_per_cycle"])
        self.shared, self.latency = c["shared"], c["latency_cycles"]
        self.overhead = board["job_overhead_cycles"]
        # Where the weights live. "channel": every matrix, its inputs and its results use the
        # channel. "on_chip": the weight buffer holds the whole model for good, and results go
        # straight back into the input buffer.
        self.on_chip = board["weights_live"] == "on_chip"


# --- one matrix multiply -----------------------------------------------------------
#
# Y[M x B] = W[M x K] * X[K x B]. Rows are split over the tiles, all tiles run in lockstep
# and the input is broadcast. The loop nest is: token batches, then row chunks, then
# column chunks. One (batch, row chunk, column chunk) is a job; one (batch, row chunk) is
# a result that leaves through requantization when its last job is done.

def pieces(total, size):
    """Sizes of the chunks a loop of this length is cut into."""
    return [size] * (total // size) + ([total % size] if total % size else [])


class Plan:
    """Sizes, slots and per-job costs for one matrix multiply on one tile design."""

    def __init__(self, t, M, K, B, fmt):
        f = FORMATS[fmt]
        self.t, self.M, self.K, self.B, self.f = t, M, K, B, f
        mt, kt, ut = t.block
        self.rows, self.cols, self.tokens = pieces(M, t.T * mt), pieces(K, kt), pieces(B, ut)
        m, k, u = up(self.rows[0], t.T), self.cols[0], self.tokens[0]
        cap = t.cap
        self.w_resident = t.on_chip or up(M, t.T) * K * f["buffer"] <= cap["weight_buffer"]
        self.x_resident = t.on_chip or K * u * 8 <= cap["input_buffer"]
        w = MAX_SLOTS if self.w_resident else cap["weight_buffer"] // up(m * k * f["buffer"])
        x = MAX_SLOTS if self.x_resident else cap["input_buffer"] // (k * u * 8)
        # Inputs that stay for a whole token batch hold their space until the batch is done.
        self.batches_held = len(self.tokens) if t.on_chip else cap["input_buffer"] // (K * u * 8)
        y = cap["result_buffer"] // (m * u * t.acc_bits)
        need(w >= 1, "weight_buffer cannot hold one block of %d x %d %s weights" % (m, k, fmt))
        need(x >= 1, "input_buffer cannot hold one block of %d x %d inputs" % (k, u))
        need(y >= 1, "result_buffer cannot hold one block of %d x %d results" % (m, u))
        self.slots, self.results = min(w, x, MAX_SLOTS), min(y, MAX_SLOTS)
        self.patch_bits = t.R * t.L * f["buffer"]

    def job(self, batch, chunk, col):
        """(channel bytes in, cycles on the array, memory bits by use) for one job."""
        t, f = self.t, self.f
        rows, k, u = self.rows[chunk], self.cols[col], self.tokens[batch]
        m = up(rows, t.T)
        load_w = not (t.on_chip or self.w_resident and batch)
        load_x = not (t.on_chip or self.x_resident and chunk)
        bytes_in = (rows * k * f["channel"] / 8 if load_w else 0) + (k * u if load_x else 0)
        rg, cg = up(m, t.R), up(k, t.L)
        w_read = up(self.patch_bits, t.width["weight_buffer"])
        x_read = up(t.L * 8, t.width["input_buffer"])
        acc = up(t.R * t.acc_bits, t.width["result_buffer"])
        update = acc if t.ports["result_buffer"] > 1 else 2 * acc
        if t.weight_stationary:
            array = rg * cg * max(u * max(1, x_read, update), w_read)
        else:
            array = rg * u * max(cg * max(1, w_read, x_read), update)
        # A single-port memory cannot fill or drain while the array reads it.
        stall = 0
        w_fill = m * k * f["buffer"] if load_w else 0
        x_fill = k * u * 8 if load_x else 0
        if t.ports["weight_buffer"] == 1:
            stall += up(w_fill, t.width["weight_buffer"])
        last = col == len(self.cols) - 1
        y_drain = m * u * t.acc_bits if last else 0
        if t.on_chip and last:  # the finished results are written back for the next step
            x_fill = rows * u * 8
        if t.ports["input_buffer"] == 1:
            stall += up(x_fill, t.width["input_buffer"])
        if t.ports["result_buffer"] == 1:
            stall += up(y_drain, t.width["result_buffer"])
        steps = rg * cg * u
        bits = {
            "memory": t.T * (w_fill + x_fill + y_drain + steps * t.L * 8
                             + self.patch_bits * (rg * cg if t.weight_stationary else steps)
                             + 2 * t.R * t.acc_bits * (steps if t.weight_stationary else rg * u)),
            "steps": steps,
        }
        return bytes_in, array + stall + t.overhead, bits

    def drain(self, batch, chunk):
        """(channel bytes out, requantization cycles) for one result."""
        t, rows, u = self.t, self.rows[chunk], self.tokens[batch]
        m = up(rows, t.T)
        unit = max(up(m * u, t.requant), up(m * u * t.acc_bits, t.width["result_buffer"]))
        if t.on_chip:  # results are broadcast to every tile's input buffer, not to the channel
            return 0, max(unit, up(rows * u * 8, t.width["input_buffer"]))
        return rows * u, unit


def cycles(plan, skip=True):
    """Cycle at which the last result byte has left.

    Loads and drains use the channel in the order they are asked for. A load is asked
    for when the space it needs is free and the load before it has been asked for. A
    drain is asked for when its result is complete and goes first on a tie. With
    skip=True, a repeating pattern is recognised by its exact state and jumped over;
    skip=False steps through every job.
    """
    t = plan.t
    nb, nr, nc, S, A = len(plan.tokens), len(plan.rows), len(plan.cols), plan.slots, plan.results
    chunks = nb * nr
    cache = {}

    def cost(j):
        b, r = divmod(j, nr)
        key = plan.tokens[b], plan.rows[r], b == 0, r == 0
        if key not in cache:
            jobs = []
            for c in range(nc):
                bytes_in, busy, _ = plan.job(b, r, c)
                jobs.append((up(bytes_in, t.in_rate), busy))
            bytes_out, unit = plan.drain(b, r)
            cache[key] = jobs, up(bytes_out, t.out_rate), unit
        return cache[key]

    free = [0, 0]           # when the in and out channels are next free
    out = 0 if t.shared else 1
    loaded = deque()        # when each job whose load was asked for has its data
    drains = deque([0] * A, maxlen=A)  # when each result slot is free again
    unit_free = now = 0
    lookahead = up(S, nc) + 1  # later chunks whose loads may already be placed

    def freed_by(job):
        """The job whose end frees the space this load needs."""
        batch, r = divmod(job // nc, nr)
        if plan.x_resident and r == 0:
            return max(job - S, (batch - plan.batches_held + 1) * nr * nc - 1)
        return job - S

    def ask(done, at):
        """Ask for every load that the end of job `done` allows."""
        nonlocal asked
        while asked < chunks * nc and freed_by(asked) <= done:
            j, c = divmod(asked, nc)
            n = cost(j)[0][c][0]
            if n:
                free[0] = max(at + t.latency, free[0]) + n
                loaded.append(free[0])
            else:
                loaded.append(at)
            asked += 1

    asked = 0
    ask(-1, 0)
    across, inside = {}, {}
    short_batch, short_rows = plan.tokens[-1] != plan.tokens[0], plan.rows[-1] != plan.rows[0]
    j = 0
    while j < chunks:
        jobs, out_cycles, unit_cycles = cost(j)
        for c in range(nc):
            start = max(now, loaded.popleft())
            if c == 0:
                start = max(start, drains[0])
            now = start + jobs[c][1]
            if c == nc - 1:
                begin = max(now, free[out], unit_free)
                free[out] = begin + out_cycles
                unit_free = begin + max(out_cycles, unit_cycles)
                drains.append(unit_free)
            ask(j * nc + c, now)
        j += 1
        if not skip:
            continue
        # Has the machine looked exactly like this before? If so, what follows repeats too.
        # Times in the past cannot matter again, so they are clipped to now.
        state = tuple(tuple(max(0, x - now) for x in xs) for xs in ((*free, unit_free), loaded, drains))
        b, r = divmod(j, nr)
        if r == 0:   # between batches: whole batches repeat, except a short last one
            seen, first_ok, end = across, nr if plan.w_resident else 0, (nb - short_batch) * nr
            inside.clear()
        else:        # inside a batch: row chunks repeat, except a short last one
            seen, first_ok, end = inside, b * nr + (1 if plan.x_resident else 0), b * nr + nr - short_rows
        old = seen.get(state)
        if old is None:
            if j >= first_ok:
                seen[state] = now, j
            continue
        period = j - old[1]
        n = (end - j - lookahead) // period
        if n > 0:
            delta = n * (now - old[0])
            now += delta
            unit_free += delta
            free[:] = [x + delta for x in free]
            loaded = deque(x + delta for x in loaded)
            drains = deque((x + delta for x in drains), maxlen=A)
            j += n * period
            asked += n * period * nc
    return max(now, unit_free, *free)


def channel_time(t, moved):
    """Cycles the channel alone needs. Nothing can be faster than this."""
    i, o = moved["in"] / t.in_rate, moved["out"] / t.out_rate
    return i + o if t.shared else max(i, o)


@lru_cache(maxsize=None)
def _matmul(t, M, K, B, fmt):
    plan = Plan(t, M, K, B, fmt)
    total = {"cycles": cycles(plan), "in": Fraction(0), "out": Fraction(0), "memory": Fraction(0), "steps": 0,
             "scaled": 0, "macs": M * K * B}
    # Every job is one of a few kinds, so counts are exact without listing the jobs.
    def groups(sizes, first):
        out = {}
        for i, s in enumerate(sizes):
            key = (s, first and i == 0, i == len(sizes) - 1)
            out.setdefault(key, [i, 0])[1] += 1
        return out.values()
    for b, nb in groups(plan.tokens, True):
        for r, nr in groups(plan.rows, True):
            bytes_out, _ = plan.drain(b, r)
            total["out"] += nb * nr * bytes_out
            for c, nc in groups(plan.cols, False):
                bytes_in, _, use = plan.job(b, r, c)
                n = nb * nr * nc
                total["in"] += n * bytes_in
                total["memory"] += n * use["memory"]
                total["steps"] += n * use["steps"]
    if plan.f["group"]:
        total["scaled"] = total["steps"]
    # No free bandwidth and no free arithmetic, checked on the finished count.
    assert total["cycles"] >= channel_time(t, total), "cycle model beat the channel"
    assert total["cycles"] >= total["steps"] and total["steps"] * t.T * t.R * t.L >= total["macs"], \
        "cycle model beat the array"
    return total


class Sum:
    """Weighted sum of matrix multiplies."""

    def __init__(self):
        self.v = {k: Fraction(0) for k in ("cycles", "in", "out", "memory", "steps", "scaled", "macs")}

    def add(self, t, count, *shape):
        one = _matmul(t, *shape)
        for k in self.v:
            self.v[k] += count * one[k]
        return self

    def merge(self, other, count=1):
        for k in self.v:
            self.v[k] += count * other.v[k]
        return self


# --- language model workloads ------------------------------------------------------

def experts_for(token):
    """Four distinct experts for one token. Fixed, uniform, independent per token."""
    chosen, n = [], 0
    while len(chosen) < 4:
        for byte in hashlib.sha256(b"tile-001 routing %d %d" % (token, n)).digest():
            e = byte % 32
            if e not in chosen and len(chosen) < 4:
                chosen.append(e)
        n += 1
    return chosen


@lru_cache(maxsize=None)
def expert_loads(tokens, rounds=64):
    """{tokens sent to one expert: average number of such experts} for a small batch."""
    count = {}
    for r in range(rounds):
        load = {}
        for i in range(tokens):
            for e in experts_for(r * tokens + i):
                load[e] = load.get(e, 0) + 1
        for c in load.values():
            count[c] = count.get(c, 0) + 1
    return {c: Fraction(n, rounds) for c, n in count.items()}


def shapes(model, weights, expert_weights, B, ctx, head_tokens, prompt):
    """(count, M, K, B, format) for one pass of B tokens over a model."""
    d, h, kv, hd, ff = (model[k] for k in ("dim", "heads", "kv_heads", "head_dim", "ff"))
    layer = [
        (1, h * hd, d, B, weights), (2, kv * hd, d, B, weights),   # queries; keys and values
        (kv, ctx, hd, h // kv * B, "int8"), (kv, hd, ctx, h // kv * B, "int8"),  # attention on the cache
        (1, d, h * hd, B, weights),
    ]
    if "experts" in model:
        n = model["experts"]
        layer.append((1, n, d, B, weights))
        # A long prompt is spread evenly. A small batch uses the fixed routing trace.
        loads = {B * model["experts_per_token"] // n: Fraction(n)} if prompt else expert_loads(B)
        for c, many in sorted(loads.items()):
            layer += [(2 * many, ff, d, c, expert_weights), (many, d, ff, c, expert_weights)]
    else:
        layer += [(2, ff, d, B, weights), (1, d, ff, B, weights)]
    out = [(n * model["layers"], *rest) for n, *rest in layer]
    if head_tokens:
        out.append((1, model["vocab"], d, head_tokens, weights))
    return out


def run_pass(t, model, w, fmt, B, ctx, head_tokens, prompt=False):
    s = Sum()
    for count, *shape in shapes(MODELS[model], fmt, w.get("expert_weights"), B, ctx, head_tokens, prompt):
        s.add(t, count, *shape)
    return s


def recurrent_step(model):
    """(count, M, K) for one token through a gated recurrent model with a gated feed-forward."""
    d, ff, n = model["dim"], model["ff"], model["layers"]
    return [(4 * n, d, d), (2 * n, ff, d), (n, d, ff)]


def recurrent(t, w):
    """One user, one token at a time, everything on the chip."""
    model, fmt, hz = MODELS[w["model"]], w["weights"], t.board["clock_hz"]
    d, ff, n, vocab = (model[k] for k in ("dim", "ff", "layers", "vocab"))
    held = sum(c * up(M, t.T) * K for c, M, K in [*recurrent_step(model), (1, vocab, d)])
    need(held * FORMATS[fmt]["buffer"] <= t.cap["weight_buffer"],
         "weight_buffer must hold the whole model: %d bits per tile" % up(held * FORMATS[fmt]["buffer"]))
    # Recurrent state, the residual, one layer input and both feed-forward halves.
    live = (n * d + 2 * d + 2 * ff) * 8
    need(live <= t.cap["input_buffer"], "input_buffer must hold the live state: %d bits per tile" % live)
    step, head = Sum(), Sum().add(t, 1, vocab, d, 1, fmt)
    for count, M, K in recurrent_step(model):
        step.add(t, count, M, K, 1, fmt)
    # Gates, products and residuals pass through the requantization lanes once more.
    step.v["cycles"] += n * up(5 * d + ff, t.T * t.requant)
    P, G = w["prompt"], w["generate"]
    link_in = t.latency + up(2 * P, t.in_rate)
    token = step.v["cycles"] + head.v["cycles"]
    first = link_in + P * step.v["cycles"] + head.v["cycles"] + up(2, t.out_rate)
    whole = Sum().merge(step, P + G - 1).merge(head, G)
    whole.v["in"] += 2 * P
    whole.v["out"] += 2 * G
    return {
        "first_token_s": sig(first / hz), "token_s": sig(token / hz), "decode_tokens_per_s": sig(hz / token),
        "answer_s": sig((first + (G - 1) * token) / hz), "answer_joules": sig(energy(t, whole.v)),
        "array_use": sig(whole.v["macs"] / (whole.v["cycles"] * t.T * t.R * t.L), 3),
    }


def expected_tokens(accept, k):
    """Expected tokens per round with k drafts: 1 + a + ... + a^k (arXiv 2211.17192, eq. 1)."""
    return sum((accept ** i for i in range(k + 1)), Fraction(0))


def energy(t, s):
    e = t.board["energy_pj"]
    if e is None:
        return None
    dot8 = s["steps"] * t.T * t.R * (t.L // 8)
    scale = s["scaled"] * t.T * t.R * up(t.L, 32)
    pj = (dot8 * e["dot8"] + scale * e["scaler"] + s["steps"] * t.T * t.R * t.acc_bits * e["acc_bit"]
          + s["memory"] * e["memory_bit"] + s["in"] * 8 * e["in_bit"] + s["out"] * 8 * e["out_bit"])
    return float(pj) * 1e-12


def sig(x, digits=4):
    return None if x is None else float("%.*g" % (digits, float(x)))


def workload(t, w):
    hz = t.board["clock_hz"]
    if w["kind"] == "matmul":
        s = _matmul(t, w["rows"], w["cols"], w["inputs"], w["weights"])
        return {"cycles": s["cycles"], "inputs_per_s": sig(Fraction(w["inputs"] * hz, s["cycles"])),
                "array_use": sig(Fraction(s["macs"], s["cycles"] * t.T * t.R * t.L), 3)}
    if w["kind"] == "recurrent":
        return recurrent(t, w)
    P, G, ctx = w["prompt"], w["generate"], w["prompt"] + w["generate"] // 2
    fmt = w["weights"]
    prompt = run_pass(t, w["model"], w, fmt, P, P // 2, 1, True)
    plain = run_pass(t, w["model"], w, fmt, 1, ctx, 1)
    k = t.entry.get("draft_tokens", {}).get(w["id"], 0)
    made, turn = Fraction(1), plain
    if k:
        draft = w["draft"]
        made = expected_tokens(Fraction(*draft["accept"]), k)
        turn = run_pass(t, w["model"], w, fmt, k + 1, ctx, k + 1)
        turn.merge(run_pass(t, draft["model"], {}, draft["weights"], 1, ctx, 1), k)
        prompt.merge(run_pass(t, draft["model"], {}, draft["weights"], P, P // 2, 0, True))
    p, one, d = prompt.v, plain.v, turn.v
    moved = channel_time(t, one)
    out = {
        "decode_tokens_per_s": sig(made * hz / d["cycles"]),
        "plain_decode_tokens_per_s": sig(hz / one["cycles"]),
        "channel_ceiling_tokens_per_s": sig(hz / moved),
        "prompt_tokens_per_s": sig(P * hz / p["cycles"]),
        "draft_tokens": k,
        "tokens_per_round": sig(made),
        "bytes_per_token": int(round((d["in"] + d["out"]) / made)),
        "first_token_s": sig(p["cycles"] / hz),
        "answer_s": sig((p["cycles"] + (G - 1) * d["cycles"] / made) / hz),
        "decode_joules_per_token": None, "answer_joules": None,
        "decode_array_use": sig(d["macs"] / (d["cycles"] * t.T * t.R * t.L), 3),
        "prompt_array_use": sig(p["macs"] / (p["cycles"] * t.T * t.R * t.L), 3),
    }
    if t.board["energy_pj"]:
        out["decode_joules_per_token"] = sig(energy(t, d) / float(made))
        out["answer_joules"] = sig(energy(t, p) + (G - 1) * energy(t, d) / float(made))
    return out


# --- area ----------------------------------------------------------------------------

def area(t):
    """Modelled area. Cells and macros only: no routing, clock tree, channel controller or PHY."""
    a, mem = t.board["area_um2"], t.board["memories"]
    groups = up(t.L, 32)
    row = (t.L // 8 * a["dot8"] + (t.L // 8 - groups) * 20 * a["add_bit"]   # dot8s, joined into groups of 32 lanes
           + groups * a["scaler"] + (groups - 1) * t.acc_bits * a["add_bit"]  # a scaler per group, then a join
           + t.acc_bits * (a["add_bit"] + a["flop_bit"])                   # accumulator adder and register
           + t.L * t.board["weight_register_bits"] * a["flop_bit"] * (2 if t.weight_stationary else 1))  # doubled when held
    cells = (t.R * row + t.L * 8 * a["flop_bit"] + t.requant * t.acc_bits * a["requant_per_acc_bit"]
             + a["control_per_tile"])
    macros, sizes = 0.0, []
    for b in BUFFERS:
        spec, n = mem[t.entry[b]["memory"]], t.entry[b]["count"]
        if "size_um" in spec or t.board["energy_pj"]:
            macros += n * spec["area_um2"]
            sizes += [spec["size_um"]] if "size_um" in spec else []
        else:
            cells += n * spec["area_um2"]
    out = {"area_um2": round(t.T * (cells + macros)), "logic_um2": round(t.T * cells), "memory_um2": round(t.T * macros)}
    fit = t.board.get("fit")
    if fit:
        wanted = t.T * (cells / fit["cell_density"] + macros)
        for name, w, h in fit["blocks_um"]:
            if wanted <= w * h and all(min(s) <= min(w, h) and max(s) <= max(w, h) for s in sizes):
                out["smallest_block"] = name
                break
        else:
            raise Reject("does not fit the largest shuttle block at %d%% cell density" % (100 * fit["cell_density"]))
    if "max_area_um2" in t.board:
        need(out["area_um2"] <= t.board["max_area_um2"], "area is over the board limit")
    return out


# --- exact answers ---------------------------------------------------------------------

def wrap(x, bits):
    x &= (1 << bits) - 1
    return x - (1 << bits) if x >> (bits - 1) else x


def execute(t, W, S, X, group):
    """Run the entry's own schedule on integers, with accumulators of its own width."""
    M, K, B = len(W), len(W[0]), len(X[0])
    mt, kt, ut = t.block
    Y = [[None] * B for _ in range(M)]
    for b0 in range(0, B, ut):
        for r0 in range(0, M, t.T * mt):
            rows = range(r0, min(M, r0 + t.T * mt))
            acc = {(r, b): 0 for r in rows for b in range(b0, min(B, b0 + ut))}
            for c0 in range(0, K, kt):
                c1 = min(K, c0 + kt)
                for (r, b) in acc:
                    line, total = W[r], acc[r, b]
                    for l0 in range(c0, c1, 32):  # one scaler input is at most 32 lanes
                        part = sum(line[c] * X[c][b] for c in range(l0, min(c1, l0 + 32)))
                        total = wrap(total + (part * S[r][l0 // group] if group else part), t.acc_bits)
                    acc[r, b] = total
            for (r, b), v in acc.items():
                Y[r][b] = v
    return Y


def golden(W, S, X, group):
    """The plain definition, in unbounded integers."""
    return [[sum(w * X[c][b] * (S[r][c // group] if group else 1) for c, w in enumerate(line))
             for b in range(len(X[0]))] for r, line in enumerate(W)]


def longest(board):
    """Longest row each weight format sees on this board."""
    out = {}
    for w in board["workloads"]:
        if w["kind"] == "matmul":
            todo = [(1, w["rows"], w["cols"], 1, w["weights"])]
        elif w["kind"] == "recurrent":
            todo = [(c, M, K, 1, w["weights"]) for c, M, K in recurrent_step(MODELS[w["model"]])]
        else:
            ctx = w["prompt"] + w["generate"] // 2
            todo = shapes(MODELS[w["model"]], w["weights"], w.get("expert_weights"), 1, ctx, 1, False)
            if w.get("draft"):
                todo += shapes(MODELS[w["draft"]["model"]], w["draft"]["weights"], None, 1, ctx, 1, False)
        for _, _, K, _, fmt in todo:
            out[fmt] = max(out.get(fmt, 0), K)
    return out


def check_answers(t):
    """Bit-exact gate: random blocks through the entry's schedule, then the worst case at full length."""
    rng = random.Random(20261228)
    products = 0
    for fmt, K_max in sorted(longest(t.board).items()):
        f = FORMATS[fmt]
        lo, hi, group = f["lo"], f["hi"], f["group"]
        step = t.board["cols_multiple"]
        K = min(K_max, min(t.block[1], 1024) + step)
        M, B = min(t.T * t.block[0], 6) + 1, min(t.block[2], 2) + 1
        cases = [([[rng.randint(lo, hi) for _ in range(K)] for _ in range(M)],
                  [[rng.randint(-128, 127) for _ in range(B)] for _ in range(K)], False)]
        # Full-length rows that reach the largest positive and negative sums.
        cases.append(([[lo] * K_max, [lo] * K_max, [hi] * K_max],
                      [[-128, 127] for _ in range(K_max)], True))
        for W, X, worst in cases:
            groups = up(len(X), group) if group else 0
            S = [[SCALE_MAX if worst else rng.randint(0, SCALE_MAX) for _ in range(groups)] for _ in W]
            need(execute(t, W, S, X, group) == golden(W, S, X, group),
                 "wrong answers in %s: a %d-bit accumulator cannot hold a row of %d" % (fmt, t.acc_bits, K_max)
                 if worst else "wrong answers in " + fmt)
            products += len(W) * len(X) * len(X[0])
    return {"status": "exact", "formats": sorted(longest(t.board)), "products_checked": products}


# --- report ----------------------------------------------------------------------------

def score(entry, board=None):
    board = validate(entry, board)
    t = Tile(entry, board)
    size = area(t)
    answers = check_answers(t)
    return {
        "challenge": "tile-001", "status": "scored", "provisional": True,
        "board": board["id"], "board_version": board["version"],
        "answers": answers,
        "macs_per_cycle": t.T * t.R * t.L,
        "evidence": {"cycles": "modelled", "energy": "modelled" if board["energy_pj"] else "unknown", "area": "modelled"},
        **size,
        "workloads": {w["id"]: workload(t, w) for w in board["workloads"]},
    }


def beats(a, b, axes):
    """True if a is at least as good as b on every axis and better on one."""
    better = False
    for (_, way), x, y in zip(axes, a, b):
        if way == "min":
            x, y = -x, -y
        if x < y:
            return False
        better |= x > y
    return better


def front(rows, axes):
    return [not any(beats(o, r, axes) for o in rows) for r in rows]


LABELS = {
    "inputs_per_s": "Inputs/s", "decode_tokens_per_s": "Generate tok/s", "first_token_s": "Prompt to first token",
    "answer_s": "Prompt to full answer", "answer_joules": "Energy per answer", "area_um2": "Area mm2",
}
EXTRA = {  # shown, not ranked
    "matmul": (("Array use", lambda d: "%.0f%%" % (100 * d["array_use"])),),
    "recurrent": (("First token", lambda d: unit(d["first_token_s"], "s")),
                  ("Tok/s", lambda d: "{:,.0f}".format(d["decode_tokens_per_s"]))),
    "llm": (("Full answer", lambda d: unit(d["answer_s"], "s")),
            ("Channel limit, no drafts", lambda d: "%.4g" % d["channel_ceiling_tokens_per_s"]),
            ("Drafts", lambda d: str(d["draft_tokens"]))),
}


def unit(value, name):
    for size, prefix in ((1, ""), (1e-3, "m"), (1e-6, "u")):
        if value >= size or prefix == "u":
            return "%.4g %s%s" % (value / size, prefix, name)


def cell(key, value):
    if key == "area_um2":
        return "%.3f" % (value / 1e6)
    if key in ("first_token_s", "answer_s"):
        return unit(value, "s")
    if key == "answer_joules":
        return unit(value, "J")
    return "{:,.0f}".format(value) if value >= 1000 else "%.4g" % value


def entries():
    """(name, link, entry bytes) for baselines and merged entries."""
    for p in sorted((ROOT / "tile/baselines").glob("*.json")):
        yield "baseline " + p.stem, "baselines/" + p.name, p.read_bytes()
    for p in sorted((ROOT / "tile/entries").glob("*/tile.json")):
        if NAME.fullmatch(p.parent.name):
            yield p.parent.name, "entries/%s/tile.json" % p.parent.name, p.read_bytes()


def render():
    lines = ["# Tile-001 board", "",
             "Generated by `python3 tools/tile_judge.py board --write`. Do not edit by hand.", "",
             "**Provisional.** Every number here is modelled. None is synthesized, routed or measured, and the cycle",
             "model has not been checked against RTL yet. Rules: [research/tile-001.md](../research/tile-001.md).", "",
             "There is no single winner. A design marked with a star is on the front: no other design is at least as",
             "good on every column and better on one.", ""]
    scored, unscored = [], []
    for n, link, data in entries():
        try:
            scored.append((n, link, score(parse(data))))
        except Reject as exc:  # one bad file is listed below the tables; it never blocks the board
            unscored.append("- [%s](%s): %s" % (n, link, exc))
    for name in boards():
        b = load_board(name)
        lines += ["## Board: " + name, "", b["about"], ""]
        rows = [x for x in scored if x[2]["board"] == name]
        for w in b["workloads"]:
            axes = w["axes"]
            table = [[r["workloads"][w["id"]].get(k, r.get(k)) for k, _ in axes] for _, _, r in rows]
            stars = front(table, axes)
            extra = EXTRA[w["kind"]]
            lines += ["### " + w["title"], "",
                      "| Front | Design | " + " | ".join([LABELS[k] for k, _ in axes] + [n for n, _ in extra]) + " |",
                      "| --- | --- |" + " ---: |" * (len(axes) + len(extra))]
            for (n, link, r), values, star in zip(rows, table, stars):
                d = r["workloads"][w["id"]]
                shown = [cell(k, v) for (k, _), v in zip(axes, values)] + [f(d) for _, f in extra]
                lines.append("| %s | [%s](%s) | %s |" % ("*" if star else "", n, link, " | ".join(shown)))
            lines.append("")
    if unscored:
        lines += ["## Not scored", "", *unscored, ""]
    return "\n".join(lines)


def main():
    p = argparse.ArgumentParser(description="Tile-001 judge")
    sub = p.add_subparsers(dest="command", required=True)
    one = sub.add_parser("score", help="score one tile.json")
    one.add_argument("path", type=Path)
    board = sub.add_parser("board", help="score every baseline and merged entry")
    board.add_argument("--write", action="store_true")
    a = p.parse_args()
    if a.command == "board":
        text = render()
        if a.write:
            (ROOT / "tile/BOARD.md").write_text(text, encoding="utf-8")
        else:
            sys.stdout.write(text)
        return 0
    data = a.path.read_bytes()
    try:
        result = score(parse(data))
        result["entry_sha256"] = hashlib.sha256(data).hexdigest()
    except Reject as exc:
        print(json.dumps({"challenge": "tile-001", "status": "rejected", "reason": str(exc)}, indent=2))
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
