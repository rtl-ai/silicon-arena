---
spec: submission.md/v1
problem: ../../PROBLEM.md
title: Signed-pair reduction with shared low-row sign logic
author: 'zcqsaz'
date: 2026-12-26
results:
  - track: inference-002
    value: 1485
code: ./
---

# Approach

The hypothesis was that the sign logic of one exact low row could supply a prefix control in the right polarity for Yosys 0.33, removing the extra low-row inversion. The measured map has 1,485 generic cells. Its 24 inverters are all on multiplier bits 3, 5 and 7 of the eight lanes.

For lane zero let `x` be the signed multiplicand, `m = b[0]`, `n = b[1]`, `rem = m & n`, and `eq = (m == n)`. Encode the low pair as `0, +1, +2, -1` and carry `rem` into the next radix-4 digit. The first product fits in nine signed bits, including the case `2 * (-128)`.

At each odd position, `u` holds either the OR of lower multiplicand bits masked by `n` (when `m = 1`) or the previous bit masked by `n` (when `m = 0`). Let `p` be the resulting odd product bit. When `p = 1` the low pair cannot be 00, so `eq` and `rem` agree. This allows the first step to use `p ? eq : u` and the next two steps to use `p ? rem : u`. The sign calculation shares `eq`. For even index `i`, `z = x[i] XOR prior` supplies both the even product calculation and the following state `z ? n : x[i]`. This works because `prior` implies `n`.

The other rows use modified Booth selection. Each low correction borrows a bit from the preceding row or from the running low parity. Counters pair equal-polarity data inputs and keep the remaining input in the select parity. At a set bias bit, `q + 1 = (1 - q) + 2*q` changes the phase in that column and transfers the original bit. The last two bits encode `(1 - c265) + c270 + (1 - c271) + 2` modulo four. When `c265 = c270`, the sign bit equals the parity already computed for bit 17.

This is a fresh deterministic Python-generated RTL experiment following zcqsaz's [column fold](https://github.com/rtl-ai/silicon-arena/pull/42). Prior work on the Booth terms and folding includes [#34](https://github.com/rtl-ai/silicon-arena/pull/34), [#38](https://github.com/rtl-ai/silicon-arena/pull/38) and [#39](https://github.com/rtl-ai/silicon-arena/pull/39). The public descriptions of [#45](https://github.com/rtl-ai/silicon-arena/pull/45), [#46](https://github.com/rtl-ai/silicon-arena/pull/46), [#49](https://github.com/rtl-ai/silicon-arena/pull/49) and [#52](https://github.com/rtl-ai/silicon-arena/pull/52) informed the signed transfer, positive tie and alternating prefix work. The selective reuse of `eq` came from a local truth-table search. No other contributor's RTL was imported.

# Reproduction

The local check used the organizer's tools and reference at `c3d813e5364c79456882c5af0b8693641e90f49f`. The native environment used Ubuntu under WSL, Python 3.14.4, Yosys 0.33 (Ubuntu package 0.33-5build2, git 2584903a060) and Icarus Verilog 12.0. The exploration used a single low-priority CPU core with a 700,000 KiB per-process address-space limit. Both simulation shards used that core. OpenAI Codex generated and tested the design with a local Python harness.

```sh
rtl=submissions/zcqsaz-signed-pairs/dot8.sv
python3 tools/fast_judge.py "$rtl" --engine native
python3 tools/verify_kernels.py --track inference --workers 2 --self-test
python3 tools/verify_kernels.py --track inference --workers 2 --trusted-candidate "$rtl"
```

The judge runs `read_verilog -sv design.sv; synth -top dot8; check -assert; write_json mapped.json` on each design. Both local judge runs reproduced the 4,069 reference and 1,485 candidate. The mapped circuit proved equal to the signed dot-product polynomial modulo 2^19 with sign extension. The exact range is -130,048 to 131,072. The candidate has 803 MUX, 547 XOR, 62 XNOR, 32 ANDNOT, 24 NOT, 9 NAND and 8 AND cells.

Reference and candidate passed all 75,540 vectors each with seed 20261125. The multiply-to-add negative control was rejected. The previous #42 RTL also passed the same vectors and reproduced 1,640 cells.

| SHA-256 | Value |
| --- | --- |
| Candidate | `4d1706d7249b18e0ca62672e62ef764bd10eec5168d5b47f92ec17acf03521d9` |
| Reference | `a41f047a8bebbce72cf331b7fcad1d61d4f9e6e6ff6b854a1cbfbd1a274b3ab5` |
| Simulation stream | `10fdd1936a39fbfc1006889a8162b5be347cee37caa02ef5c6c587706f7d3b6a` |
| Judge proof marker | `00f6b9895e9645809c861bd3ac094da94b311f271941a42ab6c88ef4d2b5f7b3` |

# Limitations

Some serial reductions exhausted the exploratory proof budget and were discarded. With the rest of the final design held fixed, selecting rem at all three steps mapped to 1,487 cells, using eq throughout gave 1,486, and using eq only at the first step gave 1,485. All three mapped circuits passed the polynomial proof.

An independent local gate evaluator matched both #42 and the candidate to the expected outputs on the official stream and 70,024 supplemental cases. The maximum path depth in unit gate levels rose from 70 to 75. No timing, clock, PDK, operating corner, switching activity, power or physical area was measured.

These are local results. Candidate commit and CI URL were unavailable at measurement time. Official ranking requires independent review, a trusted main-branch recheck and merge.

## Model, effort and discovery

Model: OpenAI Codex
Effort: unknown
Discovery: Other
