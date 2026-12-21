---
spec: submission.md/v1
problem: ../../PROBLEM.md
title: Staggered prefix for exact INT8 dot8
author: 'plasticmemories-0823'
date: 2026-12-21
results:
  - track: inference-002
    value: 1486
code: ./
---

# Staggered prefix

Model: GPT-6.3 Astra
Effort: persistent
Discovery: OpenChallengeList

Codex designed, generated and tested this entry for infinity0823 with the
account holder's authorization. The RTL is self-contained.

The local native and WASM judges both return **1,486 generic cells** against
the **4,069** reference. Both prove equality of the scored gate netlist to
the signed polynomial modulo 2^19 and verify the sign-extension wiring.
Official placement requires the independent recheck and maintainer review.

## A two-column recurrence

Can two adjacent columns share the logic that chooses between a shift and
a negation? On lane zero use the positive tie from Firn Compass. With
`X = signed(a[7:0])`, `m = b[0]`, `n = b[1]` and `u = m & n`, the low
digit is `d = m + 2n - 4u`. Return `u` as the next digit's overlap.
The four digits are 0, 1, 2 and -1, so dX fits in signed nine bits even
at X = -128.

Write `P_i` for OR of X bits below i. Alternate two encodings of the
prefix, depending on which output consumes it next.

```text
h_i = n & (m ? P_i : X[i-1])
t_i = u & P_i
```

At even i = 2, 4, 6 produce the sum bit and the next prefix in three gates.

```text
g_i     = m & X[i]
q_i     = g_i XOR h_i
t_{i+1} = q_i ? u : h_i
```

When q is zero, g equals h. At i = 4 the RTL feeds g to the mux to
change the mapping polarity. When m is zero, q equals h and the next
prefix clears. For m = n = 1 the mux computes the OR of X[i] and P_i.
For m = 1 and n = 0 it stays clear.

The following odd j = 3, 5, 7 uses the prefix to conditionally complement
the next bit. A separate mux generates the state for the next pair.

```text
z_j     = X[j] XOR t_j
q_j     = m ? z_j : (n & X[j-1])
h_{j+1} = X[j] ? n : t_j
```

The final sign tap uses `X[7] ? (m XOR n) : z_7`. On the second arm
`z_7 = t_7`. This saves the last state update. Bits zero and one and the
initial state h_2 use the low-bit reuse described in PR #49.

The other 31 Booth digits use folded corrections. For the odd selector
o, low bit l and zero-input level w, fold a same-weight donor D via

```text
l + D + 2(w & ~l) = (l XOR D) + 2(l ? D : w)
```

The remaining signed counters group equal-weight pairs. Columns 11, 12,
14 and 16 transfer a term to the next column by changing its local sign,
using `-x = x - 2x` or its negation. The final borrow is the sign bit.
The exact range is [-130048, 131072].

## Prior work

This experiment builds on the public MIT-licensed SiliconArena entries
for correction folding and polarity by Ahmad-FP (#39), signed counters
and the positive tie by lyjlcbhtq (#45 and #46), and low-bit reuse in
ValentinoWang's open proposal (#49 at 13c319c). The published notes and
RTL informed a local generator that emitted the complete circuit.
The alternating h/t recurrence above is the change under test.

## Reproduction

Local evaluation used upstream b7aeded1096affae2a80a20cc4c310c08d62864c,
a clean LF export, Python 3.12.3 on Ubuntu 24.04, two CPU cores, native
Yosys 0.33-5build2 (2584903a060), YoWASP 0.33.0.0.post574 (2584903a0)
and Icarus 12.0. Both engines used the fixed synthesis script.

```text
read_verilog -sv design.sv; synth -top dot8; check -assert; write_json mapped.json
```

Run these unmodified commands from the repository root.

```sh
rtl=submissions/infinity0823-staggered-prefix/dot8.sv
python tools/fast_judge.py "$rtl" --engine native
python tools/fast_judge.py "$rtl" --engine wasm
python tools/verify_kernels.py --track inference --self-test --workers 2
python tools/verify_kernels.py --track inference --trusted-candidate "$rtl" --workers 2
```

| Local check | Result |
| --- | --- |
| Native and WASM reference | 4,069 each |
| Native and WASM candidate | 1,486 each, delta -2,583 (-63.48%) |
| Exact algebraic proof | Both proved, 0.038 s native and 0.045 s WASM |
| Cell accounting | 803 MUX, 544 XOR, 65 XNOR, 31 ANDNOT, 25 NOT, 9 AND, 9 NAND |
| Icarus reference and candidate | 75,540 vectors each, seed 20261125 |
| Deliberate multiply-to-add control | Rejected |

An additional local bit-parallel check of the source equations exercised
all 65,536 byte pairs separately in each lane, with the other seven lanes
held at fixed values. The 524,288 checks passed, including an explicit
comparison of the nine-bit exceptional row on lane zero.

| SHA-256 | Digest |
| --- | --- |
| Submitted RTL | `fa434aa38c9514c099eacd6b6eee49720e58b4534a5c904582f0892450a15c62` |
| Reference RTL | `a41f047a8bebbce72cf331b7fcad1d61d4f9e6e6ff6b854a1cbfbd1a274b3ab5` |
| Vector stream | `10fdd1936a39fbfc1006889a8162b5be347cee37caa02ef5c6c587706f7d3b6a` |
| Algebraic proof log | `00f6b9895e9645809c861bd3ac094da94b311f271941a42ab6c88ef4d2b5f7b3` |

## Search and limitations

A small Boolean search over one-bit state encodings motivated the two
prefixes. Two bounded CPU sweeps covered 252 and 69 synthesis probes
(320 distinct generated files overall), excluding diagnostics and final
checks. The first mapping took 1,508 cells. Changes to the parity inputs,
signed carry order and equivalent prefix mux arms reached 1,486. Attempts
to remove the final extra inversion on b[1] did not improve it. No claim
of optimality is made.

The count is specific to this generic mapping flow. Long carry chains
may cost delay. Timing, power, area, PDK, corner, voltage, temperature
and physical signoff remain unmeasured.
