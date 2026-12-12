---
spec: submission.md/v1
problem: ../../PROBLEM.md
title: "Inference-002: exact signed dot8 at 1,737 generic cells"
author: fabriciopdesouza
date: 2026-12-05
results:
  - track: inference-002
    value: 1737
code: ./
---

# Approach

This revision replaces the 1,791-cell candidate in PR #37. The stateless datapath computes the exact sum of eight signed INT8 products. It retains radix-4 Booth partial products and carry-save reduction. It uses 27 disjoint, independently truth-table-checked rewrites of three- and four-input cuts in the reduction and downstream arithmetic. The public interface, precision and combinational behavior are unchanged.

The signed multiplication and two-bit grouping techniques build on [O. L. MacSorley, “High-Speed Arithmetic in Binary Computers” (1961)](https://www.ece.ucdavis.edu/~bbaas/281/papers/MacSorley.1961.pdf). The benchmark, reference and evaluator are credited to the SiliconArena maintainers. Implementation and experiments: Fabrício Souza with Lia, an OpenAI ChatGPT agent, using AI-assisted Python/SystemVerilog; exact model snapshot was not exposed.

# Reproduction

- `python3 tools/fast_judge.py submissions/fabriciopdesouza-paired-booth-1901/dot8.sv --engine wasm`: Yosys 0.33 (git `2584903a0`), reference 4,069 cells, candidate **1,737**. Status: `proved`, exact algebraic rewriting of the scored netlist against the signed dot-product polynomial modulo 2^19 with sign extension.
- `python3 tools/verify_kernels.py --track inference --trusted-candidate submissions/fabriciopdesouza-paired-booth-1901/dot8.sv --workers 1`: Icarus Verilog 12.0, all 75,540 deterministic vectors passed (seed 20261125). A separate candidate with its result LSB flipped was rejected.
- An independent arithmetic test set of 143,296 vectors also passed in both the RTL and the scored netlist.
- Candidate RTL SHA-256: `7cd46290b1773362b8c35c5f07cb25f79de31651b314fe70b25f96c1a972c046`.
- Reference RTL SHA-256: `a41f047a8bebbce72cf331b7fcad1d61d4f9e6e6ff6b854a1cbfbd1a274b3ab5`.
- Evaluator SHA-256: `ff434919e2a7cb8e6b0d58117583978bfeb5e072c97f5b8f6178b9ae85a5cb9b`. Vector verifier SHA-256: `f890b8d6bfabbddb00cd5a4385ddc71691a1c9772c45c9f3e22f79ce63f53b32`.
- Official vector stream SHA-256: `10fdd1936a39fbfc1006889a8162b5be347cee37caa02ef5c6c587706f7d3b6a`.

# Limitations

These are local results. Maintainer review and independent reproduction in the trusted workflow are pending. Generic cell count does not measure physical area, timing, power or manufacturing performance.
