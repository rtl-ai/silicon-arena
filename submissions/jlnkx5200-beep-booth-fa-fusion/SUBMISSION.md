---
spec: submission.md/v1
problem: ../../PROBLEM.md
title: Exact eight-lane INT8 dot product using col-2k Booth-FA fusion and polarity-aware compression (1,510 cells)
author: jlnkx5200-beep
date: 2026-12-13
results:
  - track: inference-002
    value: 1510
    notes: "Local YoWASP Yosys 0.33 measurement; provisional pending independent trusted main CI recheck."
code: ./
---

# Approach

Exact combinational eight-lane signed INT8 dot product (`result[31:0]`, sign-extended from signed 19-bit `result[18:0]`) in 1,510 Yosys 0.33 generic cells (-62.89% vs the 4,069-cell reference):

- **Radix-4 Booth partial-product generation with global sign-extension folding**: Each of the eight signed 8x8 lanes is recoded into four Radix-4 Booth groups with all 32 sign-extension offsets folded modulo `2^19` into a single constant (`350208 mod 2^19`).
- **Direct `col-2k` Booth-FA fusion**: For each Booth group's LSB and sign-correction pair `(t, n)` where `t = e1 & b[0]`, the pair is fused directly with an existing column addend `z` (`sum = t ^ z`, `carry = t ? z : n`), avoiding separate LSB selection and sign-correction adders.
- **Polarity-propagating zero-NOT compressor tree and SA ordering**: Full adders and half adders propagate deferred bit inversions across all four input-polarity cases without inserting explicit inverters, and simulated annealing over per-column reduction order, pin permutations, `fuse_z1` reuse of `~a[3,5,7]`, and mod-`2^19` constant placement reduces Yosys `abc -fast` mapped inverter count to 38 (`808 $_MUX_, 330 $_XOR_, 282 $_XNOR_, 38 $_NOT_, 30 $_ANDNOT_, 7 $_AND_, 7 $_ORNOT_, 4 $_OR_, 3 $_NAND_, 1 $_NOR_`).

# Reproduction

Reproduced locally with the pinned YoWASP Yosys 0.33 evaluator from base commit `2075415`:

```sh
python tools/fast_judge.py submissions/jlnkx5200-beep-booth-fa-fusion/dot8.sv --engine wasm
```

Observed local output:

- Tool: `Yosys 0.33 (git sha1 2584903a0, ccache clang 14.0.0-1ubuntu1.1 -Os -flto -flto)` via `yowasp-yosys==0.33.0.0.post574`
- Baseline: `4069` generic cells (`reference_sha256`: `a41f047a8bebbce72cf331b7fcad1d61d4f9e6e6ff6b854a1cbfbd1a274b3ab5`)
- Candidate: `1510` generic cells (`delta_cells`: `-2559`, size: `44,912` bytes, `candidate_sha256`: `2601f8a3bb05a83c7be5c5ba4d9bae54124c9c4722581f8ed906502fe31edaf1`)
- Exact equivalence: `status: proved` (`0.037s`, algebraic rewriting of the scored mapped gate netlist against the exact signed dot-product polynomial modulo `2^19`, sign-extended)
- Independent local simulation: `331,392` vectors (exhaustive single-lane 65,536 x 2 + corner + 200,000 random) with `0` mismatches. Full CI Icarus Verilog 75,540-vector simulation and native Linux Yosys 0.33 recheck will run in GitHub Actions.

# Limitations

- Generic mapped logic cell count is an exploratory proxy only; no physical area, timing, power, bandwidth, manufacturing cost, or post-route PPBA metric is claimed.
- Independent Icarus Verilog simulation and trusted main-branch native Yosys 0.33 recheck have not yet been executed locally (pending CI).
- AI-assisted design synthesis, algebraic analysis, and automated search were used to generate and optimize this RTL.

## Optional public declarations

Model: Gemini + DeepSeek
