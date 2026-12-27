# SiliconArena — SKY130HD GC & timing pilot

[Live generic arena](https://rtl-ai.github.io/silicon-arena/arena.html) · [Machine-readable GC data](docs/gc-results.json) · [Protocol](research/inference-001-gc.md)

**Pilot, not an alteration of Inference-002.** GC = standard-cell area / 3.7536 µm² (NAND2_1); kGC = GC / 1,000. Only 10 ns TT pre-layout timing and electrical-rule compliant designs rank. No measured silicon or post-route PPA.

Reference: 6,180.00 GC; 7.614 ns. Qualified external designs: 1/16.

| Qualified rank | Contributor | Generic cells | GC | kGC | Area (µm²) | Delay (ns) | Worst slack (ns) | TNS (ns) | Slew violations | Cap violations | Status | PR |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| — | rtl-ai | 4069 | 6,180.00 | 6.180 | 23,197.25 | 7.614 | 2.386 | 0.000 | 0 | 0 | Reference (not ranked) | Reference |
| 1 | fabriciopdesouza | 2274 | 4,566.33 | 4.566 | 17,140.19 | 6.811 | 3.189 | 0.000 | 0 | 0 | Qualified | [#36](https://github.com/rtl-ai/silicon-arena/pull/36) |
| — | zcqsaz | 1640 | 3,741.67 | 3.742 | 14,044.72 | 15.085 | -5.085 | -89.862 | 1 | 1 | Timing + electrical fail | [#42](https://github.com/rtl-ai/silicon-arena/pull/42) |
| — | cyanseek | 1631 | 3,746.33 | 3.746 | 14,062.24 | 12.093 | -2.093 | -32.067 | 1 | 1 | Timing + electrical fail | [#38](https://github.com/rtl-ai/silicon-arena/pull/38) |
| — | zcqsaz | 1485 | 3,756.00 | 3.756 | 14,098.52 | 15.974 | -5.974 | -105.632 | 1 | 1 | Timing + electrical fail | [#53](https://github.com/rtl-ai/silicon-arena/pull/53) |
| — | Ahmad-FP | 1496 | 3,804.00 | 3.804 | 14,278.69 | 36.982 | -26.982 | -657.272 | 0 | 0 | Timing fail | [#39](https://github.com/rtl-ai/silicon-arena/pull/39) |
| — | 39-Null | 1547 | 3,811.33 | 3.811 | 14,306.22 | 16.061 | -6.061 | -113.668 | 0 | 0 | Timing fail | [#50](https://github.com/rtl-ai/silicon-arena/pull/50) |
| — | jlnkx5200-beep | 1510 | 3,814.33 | 3.814 | 14,317.48 | 21.482 | -11.482 | -224.149 | 0 | 0 | Timing fail | [#47](https://github.com/rtl-ai/silicon-arena/pull/47) |
| — | zcqsaz | 1953 | 3,936.33 | 3.936 | 14,775.42 | 14.770 | -4.770 | -85.280 | 1 | 1 | Timing + electrical fail | [#18](https://github.com/rtl-ai/silicon-arena/pull/18) |
| — | viftode4 | 1941 | 3,967.00 | 3.967 | 14,890.53 | 15.626 | -5.626 | -106.394 | 0 | 0 | Timing fail | [#35](https://github.com/rtl-ai/silicon-arena/pull/35) |
| — | plasticmemories-0823 | 1486 | 4,008.00 | 4.008 | 15,044.43 | 66.447 | -56.447 | -1,225.505 | 0 | 0 | Timing fail | [#52](https://github.com/rtl-ai/silicon-arena/pull/52) |
| — | lyjlcbhtq | 1491 | 4,025.33 | 4.025 | 15,109.49 | 66.626 | -56.626 | -1,227.480 | 0 | 0 | Timing fail | [#46](https://github.com/rtl-ai/silicon-arena/pull/46) |
| — | ValentinoWang | 1487 | 4,036.67 | 4.037 | 15,152.03 | 57.271 | -47.271 | -1,013.879 | 0 | 0 | Timing fail | [#49](https://github.com/rtl-ai/silicon-arena/pull/49) |
| — | viftode4 | 1748 | 4,073.67 | 4.074 | 15,290.92 | 15.772 | -5.772 | -109.665 | 0 | 0 | Timing fail | [#34](https://github.com/rtl-ai/silicon-arena/pull/34) |
| — | lyjlcbhtq | 1497 | 4,082.33 | 4.082 | 15,323.45 | 69.212 | -59.212 | -1,282.721 | 0 | 0 | Timing fail | [#45](https://github.com/rtl-ai/silicon-arena/pull/45) |
| — | weihaoyang | 1952 | 4,168.33 | 4.168 | 15,646.26 | 6.569 | 3.431 | 0.000 | 1 | 1 | Electrical fail | [#31](https://github.com/rtl-ai/silicon-arena/pull/31) |
| — | fabriciopdesouza | 1737 | 4,185.33 | 4.185 | 15,710.07 | 12.779 | -2.779 | -46.335 | 1 | 1 | Timing + electrical fail | [#37](https://github.com/rtl-ai/silicon-arena/pull/37) |

Original entries and Inference-002 rankings remain intact. Failing GC rows show measurements, not new official ranks. All area scores replayed mapped equivalence and 75,540 deterministic vectors; TT timing results are not physical signoff.
