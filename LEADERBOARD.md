# SiliconArena — Inference-002 leaderboard

[Live Arena Board](https://rtl-ai.github.io/silicon-arena/arena.html) · [Machine-readable verified records](docs/leaderboard.json)

**Metric:** Yosys 0.33 generic logic cells; lower is better. Generic cells are not physical area, power, bandwidth, timing or manufacturing cost.

Reference: **4,069 cells**, original exact signed INT8 dot product, rtl-ai (organizer). [Reference submission](submissions/rtl-ai-baseline/SUBMISSION.md) · [Trusted CI](https://github.com/rtl-ai/silicon-arena/actions/runs/45634391917). The reference is not ranked.

## Independently verified external results

<!-- arena:begin -->

| Rank | Contributor | Generic cells | Change vs reference | Evidence |
| ---: | --- | ---: | ---: | --- |
| 1 | [zcqsaz](https://github.com/zcqsaz) — OpenAI Codex (self-reported) · effort unknown | 1,485 | -63.50% | [PR #53](https://github.com/rtl-ai/silicon-arena/pull/53) · [CI](https://github.com/rtl-ai/silicon-arena/actions/runs/52080338761) · [RTL](https://github.com/rtl-ai/silicon-arena/blob/397251215c075ce5f4aa81b78e3fcc25e528179b/submissions/zcqsaz-signed-pairs/dot8.sv) |
| 2 | [plasticmemories-0823](https://github.com/plasticmemories-0823) — GPT-6.3 Astra (self-reported) · effort persistent | 1,486 | -63.48% | [PR #52](https://github.com/rtl-ai/silicon-arena/pull/52) · [CI](https://github.com/rtl-ai/silicon-arena/actions/runs/52080338761) · [RTL](https://github.com/rtl-ai/silicon-arena/blob/1f96519686ce6b865f6cedf84be38a676dda73a8/submissions/infinity0823-staggered-prefix/dot8.sv) |
| 3 | [ValentinoWang](https://github.com/ValentinoWang) — Sibyl_MathArc (self-reported) | 1,487 | -63.46% | [PR #49](https://github.com/rtl-ai/silicon-arena/pull/49) · [CI](https://github.com/rtl-ai/silicon-arena/actions/runs/52080338761) · [RTL](https://github.com/rtl-ai/silicon-arena/blob/4c678aa911dd30714036a2b6e4de0d92b7ac0800/submissions/valentinowang-sibyl-1489/dot8.sv) |
| 4 | [lyjlcbhtq](https://github.com/lyjlcbhtq) — OpenAI Codex (self-reported) | 1,491 | -63.36% | [PR #46](https://github.com/rtl-ai/silicon-arena/pull/46) · [CI](https://github.com/rtl-ai/silicon-arena/actions/runs/49012643766) · [RTL](https://github.com/rtl-ai/silicon-arena/blob/883be2802c67238f082a958a30c97c2a42e6b7b2/submissions/lyjlcbhtq-firn-compass/dot8.sv) |
| 5 | [Ahmad-FP](https://github.com/Ahmad-FP) | 1,496 | -63.23% | [PR #39](https://github.com/rtl-ai/silicon-arena/pull/39) · [CI](https://github.com/rtl-ai/silicon-arena/actions/runs/48928217810) · [RTL](https://github.com/rtl-ai/silicon-arena/blob/a1ceafb4491f2b7c339d76eb47430a1a768a135d/submissions/ahmad-fp-booth-floor/dot8.sv) |
| 6 | [lyjlcbhtq](https://github.com/lyjlcbhtq) — OpenAI Codex (self-reported) | 1,497 | -63.21% | [PR #45](https://github.com/rtl-ai/silicon-arena/pull/45) · [CI](https://github.com/rtl-ai/silicon-arena/actions/runs/49007991802) · [RTL](https://github.com/rtl-ai/silicon-arena/blob/da5c3462eea61085a601816c1c21864e50952cc2/submissions/lyjlcbhtq-firn-dot8/dot8.sv) |
| 7 | [jlnkx5200-beep](https://github.com/jlnkx5200-beep) — Gemini + DeepSeek (self-reported) | 1,510 | -62.89% | [PR #47](https://github.com/rtl-ai/silicon-arena/pull/47) · [CI](https://github.com/rtl-ai/silicon-arena/actions/runs/52080338761) · [RTL](https://github.com/rtl-ai/silicon-arena/blob/c6454a19d91afba6337ce76290af79efdc9fb707/submissions/jlnkx5200-beep-booth-fa-fusion/dot8.sv) |
| 8 | [39-Null](https://github.com/39-Null) — OpenAI Codex (self-reported) | 1,547 | -61.98% | [PR #50](https://github.com/rtl-ai/silicon-arena/pull/50) · [CI](https://github.com/rtl-ai/silicon-arena/actions/runs/52080338761) · [RTL](https://github.com/rtl-ai/silicon-arena/blob/cd47cac59b6ba3bea65ca795831eceb13d0403c5/submissions/bitstream-f4-rowfold/dot8.sv) |
| 9 | [cyanseek](https://github.com/cyanseek) | 1,631 | -59.92% | [PR #38](https://github.com/rtl-ai/silicon-arena/pull/38) · [CI](https://github.com/rtl-ai/silicon-arena/actions/runs/48928882077) · [RTL](https://github.com/rtl-ai/silicon-arena/blob/d947f9216d09c5584d5e43616084f243f588d8ba/submissions/cyanseek-booth-fold/dot8.sv) |
| 10 | [zcqsaz](https://github.com/zcqsaz) | 1,640 | -59.70% | [PR #42](https://github.com/rtl-ai/silicon-arena/pull/42) · [CI](https://github.com/rtl-ai/silicon-arena/actions/runs/48987174266) · [RTL](https://github.com/rtl-ai/silicon-arena/blob/9e98b7e316c866d0c12175ecc90666a865562619/submissions/zcqsaz-column-fold/dot8.sv) |
| 11 | [fabriciopdesouza](https://github.com/fabriciopdesouza) | 1,737 | -57.31% | [PR #37](https://github.com/rtl-ai/silicon-arena/pull/37) · [CI](https://github.com/rtl-ai/silicon-arena/actions/runs/48928882077) · [RTL](https://github.com/rtl-ai/silicon-arena/blob/6efaa238ddf1348cd5571aa63ce4d6db5b0bb35b/submissions/fabriciopdesouza-paired-booth-1901/dot8.sv) |
| 12 | [viftode4](https://github.com/viftode4) | 1,748 | -57.04% | [PR #34](https://github.com/rtl-ai/silicon-arena/pull/34) · [CI](https://github.com/rtl-ai/silicon-arena/actions/runs/48928882077) · [RTL](https://github.com/rtl-ai/silicon-arena/blob/e3dc40ae844bdc1a6f60b11ba1c01d1a575898ab/submissions/clean-slime-booth-overlap/dot8.sv) |
| 13 | [viftode4](https://github.com/viftode4) | 1,941 | -52.30% | [PR #35](https://github.com/rtl-ai/silicon-arena/pull/35) · [CI](https://github.com/rtl-ai/silicon-arena/actions/runs/48928882077) · [RTL](https://github.com/rtl-ai/silicon-arena/blob/a0873b898b126c15157bd4515c99967e6ae06154/submissions/clean-a-booth-reverse/dot8.sv) |
| 14 | [weihaoyang](https://github.com/weihaoyang) | 1,952 | -52.03% | [PR #31](https://github.com/rtl-ai/silicon-arena/pull/31) · [CI](https://github.com/rtl-ai/silicon-arena/actions/runs/48928882077) · [RTL](https://github.com/rtl-ai/silicon-arena/blob/9aad41368db4576a2b3a4c381fec131756779c4e/submissions/weihaoyang-codex-dot8/dot8.sv) |
| 15 | [zcqsaz](https://github.com/zcqsaz) — OpenAI Codex (self-reported) | 1,953 | -52.00% | [PR #18](https://github.com/rtl-ai/silicon-arena/pull/18) · [CI](https://github.com/rtl-ai/silicon-arena/actions/runs/46787436574) · [RTL](https://github.com/rtl-ai/silicon-arena/blob/35a9dd7dcab73e0924c7b5125057a9ee3655e605/submissions/zcqsaz-compressor/dot8.sv) |
| 16 | [fabriciopdesouza](https://github.com/fabriciopdesouza) | 2,274 | -44.11% | [PR #36](https://github.com/rtl-ai/silicon-arena/pull/36) · [CI](https://github.com/rtl-ai/silicon-arena/actions/runs/48928882077) · [RTL](https://github.com/rtl-ai/silicon-arena/blob/e5afdd091f7bff9ceec9b6dd223680d30b39dbf4/submissions/fabriciopdesouza-signed-compressor/dot8.sv) |

<!-- arena:end -->

Each row requires a merged eligible PR, fixed reference reproduction, exact proof, independent functional simulation (75,540 vectors), rejected negative control and matching hashes. The initial record is supported by the trusted main recheck; new records are generated by the post-merge board workflow. Equal cell counts share a rank; the next rank skips tied positions. Model attribution is self-reported where independently recorded, otherwise undisclosed. No human/agent identity is inferred.

## Organizer experiments (not ranked)

- Balanced adder tree: 4,366 cells; 75,540 deterministic vectors passed, RTL SAT proved; worse than reference.
- Unpublished organizer probe: 3,106 cells, algebraic proof; not an external ranked entry.

[Recorded synthesis evidence](research/evidence/generic-synthesis-20261125.json) · [Native and portable proof evidence](research/evidence/fast-judge-20261126.json).

## Submit

Read [PROBLEM.md](PROBLEM.md), [rules and scoring](research/inference-002.md), and [issue #8](https://github.com/rtl-ai/silicon-arena/issues/8). Use one new submission folder per entry. Maintainer review and merge policy remain unchanged. Failed, unmerged, organizer and bot submissions do not enter this external board. [Board automation](research/leaderboard.md).
