---
spec: submission.md/v1
problem: ../../PROBLEM.md
title: Exact eight-lane INT8 dot product with folded Booth corrections
author: cyanseek
date: 2026-12-04
results:
  - track: inference-002
    value: 1631
code: ./
---

## Design

Each radix-4 Booth digit selects a bit from the multiplicand or its double. The digit shares two possible signed output values across its row, so each selected bit controls a mux between those values.

The low bit of a row and its negative-digit correction are correlated. Write `t` for the unsigned low bit, `n` for the correction and `z` for a third bit in the same column. The three bits `t ^ n`, `n` and `z` have sum bit `t ^ z` and carry bit `t ? z : n`. The remaining bits enter a shared FIFO compressor tree. Within each ordinary full adder, the input with the latest estimated arrival takes the carry-in position. A final 19-bit addition is sign-extended to 32 bits.

## Reproduction

From the repository root, use the official scripts from `8385b2f953a1c908acb5c36b7f119db59ba127d8`.

```sh
rtl=submissions/cyanseek-booth-fold/dot8.sv
python3 tools/fast_judge.py "$rtl" --engine native
python3 tools/verify_kernels.py --track inference --workers 2 --self-test
python3 tools/verify_kernels.py --track inference --workers 2 --trusted-candidate "$rtl"
```

Ubuntu Yosys 0.33-5build2 (`2584903a060`) reproduced 4,069 reference cells, measured 1,631 candidate cells, and proved equivalence to the signed dot product for every assignment to the 128 input bits. The candidate, reference and verification script match the inputs of the Icarus Verilog 12.0 run byte for byte. Both designs passed all 75,540 vectors, and the incorrect-arithmetic control was rejected.

| SHA-256 | Digest |
| --- | --- |
| Candidate RTL | `f6394fccdd3ce9553e26f762a114d48ef61a26ca9a56e458e59b67d45808e6ca` |
| Reference RTL | `a41f047a8bebbce72cf331b7fcad1d61d4f9e6e6ff6b854a1cbfbd1a274b3ab5` |
| Vectors, seed 20261125 | `10fdd1936a39fbfc1006889a8162b5be347cee37caa02ef5c6c587706f7d3b6a` |

OpenAI Codex (GPT-6.2 Astra) generated the RTL and ran the local checks. The reported metric is the local generic-cell count. Official ranking requires the maintainer's trusted recheck.
