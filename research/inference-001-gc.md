# Inference-001 qualification pilot: NAND2-equivalent GC and pre-layout timing

This is an additional experimental score for the existing exact signed INT8 dot8 interface, not a migration or removal of Inference-002. Its original generic-cell scores, PRs, author credits, HDL files and verification criteria are unchanged. New candidates can use the same submission contract, then be re-evaluated after independent verification/merge. No new official challenge is advertised until maintainer acceptance.

## Fixed contract (sky130hd-gc-v0.1)

* RTL: existing exact stateless combinational `dot8`, two 64-bit inputs and one 32-bit signed sum. No SRAM, clocked state, pipelining or latency change. Source eligibility requires the canonical Inference-002 proof and simulation records plus exact SHA-256, not user-reported scores.
* Public ORFS commit `ab3f839e9229a2276ae3d50084233c7431d7bd2b`, SKY130HD TT 25 °C / 1.80 V Liberty (`ec0e1067a35c8bf20b11e58d1e8ac53326067e4dac84a125cc1b917a3518d0d9`). The script selects ordinary single-output combinational cell families, excludes sequential, clocks, isolation, tri-state, physical-only and marked don't-use cells. The derived library has 252 cells; hash is pinned. Same technology and standard-cell LEF revision for STA. No private foundry data.
* Yosys 0.33 / Ubuntu package 0.33-5build2 and its paired ABC binary, checked by SHA-256. A bounded, fixed ABC script (`strash; dc2; &get -n; &nf; &put`) avoids the several multi-minute timeouts observed in initial default ABC optimization. The entire cohort is evaluated under this script; never mix the earlier exploratory scores. No user-selected ABC or cell constraints.
* GC = sum of the area of all mapped standard-cell instances in µm² / area of `sky130_fd_sc_hd__nand2_1` (3.7536 µm²). kGC = GC/1,000. This is normalized NAND2-equivalent area, not the number of actual cells or die area. Exact area controls ties; display rounding does not. Independent Liberty area sum must match Yosys `stat -liberty`.
* Mapped connectivity is validated against the library. Independently evaluate every combinational cell from its Boolean truth table; simulate all 75,540 fixed ordered golden vectors on the actual mapped network; reject a flipped-output negative control. Require exact Boolean CEC between pre-ABC and mapped gates with a separate pinned ABC binary; require a formal counterexample to the deliberately wrong mapped output. The external cohort also requires exact pre-ABC polynomial equivalence to the dot product. Reference is pinned golden RTL; the pre-ABC reference polynomial expansion was inconclusive, but mapping CEC and all 75,540 vectors passed. Proof inconclusive cannot earn a new rank.
* Timing: pinned OpenROAD 26Q4-4911-gb6acd764df (OpenSTA), fixed virtual 10 ns clock, zero input/output delays, 0.100 ns input transition, 0.005 pF (5 fF) load **per output port**, all 32 output endpoints constrained. The 10 ns target was fixed before applying to candidates, by rounding the baseline measured 7.613708 ns up to the next 5 ns. Reproduce baseline 6,180 GC and delay to within 1 ps; baseline must satisfy all checks. Rank only nonnegative worst slack, zero TNS, no max slew or max capacitance violations. Keep failure reasons and raw observed values for all rows; reference is not ranked. No minimum/hold requirement for this purely combinational timing contract. Worst slack, WNS (clamped at zero) and TNS are distinct.
* This is pre-layout single-corner timing: not clocked Fmax, no routing parasitics, clock tree, power or signoff. A future Fmax track should fix a common register wrapper and clock/setup/uncertainty, multiple corners, and post-route timing with extracted parasitics. Later physical evaluation must add DRC/LVS, power/PDN, IR drop, EM, etc. SRAM and macro area must be separately modeled on future accelerator-tile benchmarks. Other PDKs (e.g. ICS55) are independent comparisons, not interchangeable with this ranking.

## Reproduce the pilot

Local evaluator is for inspected RTL in a disposable authorized environment. No execution of arbitrary PR scripts or credentials. The amd64 packages are publicly downloadable; install necessary runtime dependencies in a clean Ubuntu 24.04 or compatible Debian environment or use `judge/Dockerfile.gc`. The following script verifies every download against a fixed digest and extracts binaries into a local directory (no sudo, no vendor data bundled in this repo).

```bash
bash tools/setup_gc_eval.sh /tmp/gc-tools
D=/tmp/gc-tools
python3 -m unittest discover -s tests -p 'test_gc*.py' -v
python3 tools/gc_judge.py --liberty "$D/sky130hd.lib" \
  --yosys "$D/yosys-native/usr/bin/yosys" \
  --abc "$D/abc-tool/usr/bin/berkeley-abc" \
  --output /tmp/gc-scores.json --workdir /tmp/gc-work --jobs 2
python3 tools/gc_timing.py --results /tmp/gc-scores.json --workdir /tmp/gc-work \
  --liberty "$D/sky130hd.lib" --tech-lef "$D/sky130_fd_sc_hd.tlef" \
  --cell-lef "$D/sky130_fd_sc_hd_merged.lef" \
  --openroad "$D/openroad-tool/usr/bin/openroad" --output /tmp/gc-timing.json
python3 tools/render_gc.py /tmp/gc-timing.json --out /tmp/gc-board
```

Use an unused work directory each run. `--pr N` permits a specific historical approved candidate replay; `--candidate /path/to/reviewed/dot8.sv` permits a local preview (not an approved official source). A partial result or unverified record cannot replace the complete generated board. All artifacts and scores are tied to source and mapped-netlist hashes. The full reference and 16 merged designs were independently run twice on 2026-12-28 KST, matching cell counts, mapped SHA-256, GC, timing and electrical status. 2/16 pass 10 ns; only PR #36 passes both timing and electrical limits. The original generic leaderboard remains live.

## CI and dashboard

[GC/timing pilot scoreboard](../GC_LEADERBOARD.md) · [JSON](../docs/gc-results.json) · [HTML](../docs/gc.html).

The separate GC workflow uses a clean container, no network or credentials during evaluation, immutable source snapshot, fixed tools and read-only input. It publishes only generated GC files from trusted main once a complete valid snapshot is produced. The existing Verified arena board continues its own workflow. A successful workflow does not imply every row qualified; check each status. No automatic merge of submissions is granted here. Failed or incomplete evaluation uploads available evidence and leaves the previous valid GC board intact; retry after resolving the issue.

References: [OpenROAD-flow-scripts](https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts), [SkyWater standard cells](https://skywater-pdk.readthedocs.io/en/main/contents/libraries/foundry-provided.html), [OpenSTA](https://github.com/The-OpenROAD-Project/OpenSTA).
