# Rowfold | exact signed dot8 in 1,547 generic cells

Model: OpenAI Codex

OpenAI Codex (GPT-6 in the Codex desktop agent harness) designed the RTL,
generated its static wiring in Python, ran the experiments and prepared
these notes for the entrant. No human RTL authorship is claimed. The
published approach notes for SiliconArena PRs #39 and #46 informed the
choice of radix-4 recoding and low-bit folding. The code and column
schedule here were independently constructed.

## Hypothesis and design

A regular signed column reduction with a custom counter for the first bit
of each radix-4 row should fit below 1,600 cells without a special prefix
recoder. Each lane accepts two signed bytes. The whole design is a single combinational module.

For a signed byte X, each overlapping multiplier triple (l,m,h) contributes
d = l + m - 2h at shift 0, 2, 4 or 6. The first l is zero. The h of a
group is the l of the following group, so the four weighted digits sum
to the signed multiplier. The upper bit of the final digit therefore
retains the correct negative weight.

The low flag q is (l XOR m) AND X[0]. The nine-bit signed word formed by
taps 8 through 1 and (q XOR h) has value d*X - h. For a unit digit it is
X or its bitwise complement. For the remaining digits it is zero, minus
one, twice X or the complement of twice X. It ranges from -256 to 255.

To add the missing h, the step counter consumes an incoming bit z.
If q is one the two implicit row bits sum to one, and if q is zero
they sum to 2h. Thus the new bit is q XOR z and the carry is q ? z : h.
The first row starts the chain directly with q and carry h AND ~q.
This leaves 31 instances of step across columns 0, 2, 4 and 6.

The remaining counters accept three like signs or two like signs and
one opposite sign. For mix(x,y,z) the identity x+y-z = 2C-S holds
with C = (x XOR z) ? x : y and S = x XOR y XOR z. The negative of
the identity handles reversed signs. A leftover negative bit uses
-u = u - 2u. The exact result lies in [-130048, 131072], so the low
19 bits suffice and bit 18 fans out to all remaining output bits.

## Local reproduction

Tested against unmodified public main at
`e9800cb8620cb670e0032df2c5cd5f345bb884a3`. The candidate is identified
by its source digest below. Run in the repository root with Python 3.11,
the pinned judge requirements and Icarus Verilog available.

```sh
python -m pip install -r judge/requirements.txt
rtl=submissions/bitstream-f4-rowfold/dot8.sv
python tools/fast_judge.py --engine wasm "$rtl"
python tools/verify_kernels.py --track inference --workers 2 --self-test
python tools/verify_kernels.py --track inference --workers 2 --trusted-candidate "$rtl"
```

Local Windows setup used Python 3.11.18, yowasp-yosys 0.33.0.0.post574
(Yosys 0.33, git 2584903a0), yowasp-runtime 1.45, wasmtime 15.0.0 and
Icarus Verilog 13.0. A Windows launcher restored the process architecture,
set a local cache/temp directory and enlarged the Python thread stack.
The fixed synthesis script and both checkers were unchanged.

- Fixed synthesis used `read_verilog -sv design.sv; synth -top dot8; check -assert; write_json mapped.json`.
- Reference 4,069. Candidate 1,547. Reduction 2,522 cells (61.98%).
- Counts were 807 MUX, 512 XOR, 100 XNOR, 73 NOT, 29 ANDNOT, 8 ORNOT,
  8 OR, 6 AND and 4 NAND.
- Exact algebraic rewriting of the mapped circuit modulo 2^19 with
  sign-extension checking passed. The checker did not need SAT fallback.
- The independent Python-golden simulation used seed 20261125, two workers
  and 75,540 vectors for each of reference and candidate. Both passed.
  Substituting addition for multiplication in the reference was rejected.
- A separate bit-parallel Python evaluator simulated the 1,547 mapped
  gates on those 75,540 vectors. All 2,417,280 output bits matched.

| SHA-256 | Digest |
| --- | --- |
| Candidate | `943559aa046048bca47b50440cd78e33d1898f67fcd57719ab99f5d2334fe1e5` |
| Reference | `a41f047a8bebbce72cf331b7fcad1d61d4f9e6e6ff6b854a1cbfbd1a274b3ab5` |
| Proof marker | `00f6b9895e9645809c861bd3ac094da94b311f271941a42ab6c88ef4d2b5f7b3` |
| Vectors | `10fdd1936a39fbfc1006889a8162b5be347cee37caa02ef5c6c587706f7d3b6a` |

## Limitations and negative results

The local sweep covered 33 CPU-only synthesis probes including repeated
forms, with row order, counter polarity and selector changes. The first
regular network mapped to 1,550 cells. A sign-reversed prefix variant
mapped to 1,591. Inverting the internal code vector raised the count to
1,728 or more. Changing the like-sign counter to share an XNOR select
produced the selected 1,547. The probes used seeds 0 through 5 for
wiring experiments. The final wiring uses the deterministic order.

Early Windows attempts failed at the WebAssembly mapping step and the
Icarus launcher. Switching the runtime and rerunning Icarus with a
working local process environment resolved those issues. Only local
evidence is reported. Independent trusted verification, PR head and
official CI URL are pending. The chain can lengthen the critical path.
Physical layout, process, voltage, temperature, activity, area, delay,
power and manufacturing metrics are unknown.
