# Training-001 · One edge from any state

This is a formal verification contribution for [issue #4](https://github.com/rtl-ai/silicon-arena/issues/4).
The hypothesis is that every defined input and every 32-bit pre-state of the
[reference](https://github.com/rtl-ai/silicon-arena/blob/207541522431dc23030dad1e74182fcddbe4ab0a/training/gradient_accumulator.sv)
produce the specified next state on a rising edge. A single failing transition
refutes the hypothesis.

## Reproduce

Use a checkout with the upstream LF line endings. In a fresh Python 3.12
environment, run from the repository root.

```sh
python -m pip install yowasp-yosys==0.33.0.0.post574 yowasp-runtime==1.96 wasmtime==47.0.1
python -B training/formal/test_prove.py
python -I -B training/formal/prove.py
```

For a separate reviewed copy of the reference, append
`--rtl path/to/gradient_accumulator.sv`. The runner checks its SHA-256 against
the [upstream evidence](https://github.com/rtl-ai/silicon-arena/blob/main/research/evidence/bootstrap-20261125.json)
before creating any design variants. It writes only to temporary files, runs
nine SAT queries in one serial YoWASP process, and emits JSON on success.
The process has a 30-second wall limit, including startup. The product query
has a 15-second solver limit and each edge query has a 5-second limit.
A timeout, an error or a missing witness leaves the run unverified.

## Proof obligations

1. **Product.** The separate combinational lemma compares the signed multiply
   with a shift-and-add expansion that subtracts the weight of bit 7. All
   intermediates are residues modulo 2^16. The exact signed product lies in
   [−16256, 16384], so its 16-bit result is unambiguous.
2. **Transition.** Let `s` be the pre-edge bit pattern and `p` the signed
   product. A monitor samples the DUT's own `s`. It predicts zero if either
   synchronous reset or clear is high, otherwise the low 32 bits of
   `s + enable * p` using a 33-bit adder. A disabled edge holds `s`.
   Control signals can coincide. The monitor also records the pre-state
   and operands for independent counterexample replay.

The SAT query uses two frames and checks equality only in frame 2. Each
step represents a rising edge of the single clock. Frame 1 allows any
defined register bits, including the initial monitor registers. All input
bits are arbitrary and defined. There is no reset assumption or constraint
on the pre-state. X/Z behavior, asynchronous activity between edges, physical
timing and power are outside this contract.

**Why the one-edge theorem suffices.** The only reference state is `total`.
For an arbitrary initial value, initialize the mathematical recurrence to
that same value. If it agrees with the DUT before an edge, the universal
transition theorem gives agreement after that edge. By induction this covers
every finite sequence. Starting from unrelated states, a shared reset or
clear edge first establishes equality at zero. This argument depends on both
obligations passing. The solver itself checks a bounded two-frame miter.

## Fault sensitivity

The checker applies each mutation to a separate temporary copy. Each
query must find a model violating the very same edge property. The runner
decodes the 115-bit trace and recomputes the specified and faulty next states
with Python integers. Both must match the model and differ from each other.

| Fault | Required effect of a witness |
| --- | --- |
| `add` | Replacing multiplication by addition changes the enabled update |
| `unsigned` | A negative product is zero-extended |
| `priority` | Enable defeats a simultaneous reset or clear |
| `drop_clear` | A high clear input is ignored when reset is low |
| `hold` | A disabled update changes the old state |
| `floor` | Negative overflow from INT32_MIN sticks at the minimum |
| `clip` | Positive overflow from INT32_MAX sticks at the maximum |

## Measured evidence

[The captured report](evidence.json) came from a local Windows x86-64 run
on Python 3.12.10 with the three pins above and one Rayon worker. Both
mismatch queries were **UNSAT**. All seven negative controls were **SAT**
and replayed against the two integer recurrences. Witnesses may vary.
The formal runner supplies no random seed.

For example, the saturation mutant at INT32_MIN prevented a wrap.
With both reset and clear low and enable high, 19 × (−33) adds −627.
The low 32 bits give 2,147,483,021. The mutant instead kept −2,147,483,648.
This exercises the boundary with a symbolic initial state in one edge.

All four offline tests passed, including all 65,536 operand pairs, malformed
witness checks and a changed-reference rejection. The separate unmodified
simulation check also passed **348,725** vectors (seed 20261125) and
rejected its addition mutant. Its vector SHA-256 matched the [published
snapshot](../../research/evidence/bootstrap-20261125.json). I used Icarus
Verilog 13.0 stable (`v13_0`) for the simulation.

```sh
python -B tools/verify_kernels.py --track training --self-test
```

These numbers cover the functional contract. Clock frequency, activity in
hardware, PDK, process corner, supply voltage, temperature, timing, area,
power and PPBA are unmeasured. The simulation and solver results are
local and await independent review.

## Attribution

OpenAI Codex designed, implemented and tested the harness for this account.
The work addresses [Training-001](../../research/challenge-contract.md).
The reference, official simulation, workflows and ranked submissions are
unchanged.
