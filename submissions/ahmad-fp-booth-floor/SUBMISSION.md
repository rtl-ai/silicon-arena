# Inference-002 Submission: Exact Signed INT8 `dot8` in 1,496 Generic Cells

- **Track:** `inference` (`dot8`: exact stateless signed 8-lane INT8 dot product, 32-bit sign-extended output)
- **RTL File:** `submissions/ahmad-fp-booth-floor/dot8.sv`
- **RTL Size:** `58,593` bytes (ASCII, within 65,536-byte limit)
- **RTL SHA-256:** `b53c36ae80f041035ea897631d275d2766f1185ddf1c6c407d631ca4fb8d442c`
- **Measured Generic Cells:** **1,496** (`-2,573` / `-63.23%` vs 4,069-cell reference; `-457` vs merged PR #18 at 1,953; `-135` / `-8.28%` vs open PR #38 at 1,631)

## Verification Summary (Official `fast_judge.py` + `verify_kernels.py`)

| Check | Result |
|---|---|
| `tools/fast_judge.py --engine wasm` (`yowasp-yosys==0.33.0.0.post574`) | **1,496 generic cells** (reference reproduced at `4,069`) |
| Exact algebraic equivalence (mod $2^{19}$, sign-extended) | **PROVED** in `0.029 s` (`proof_log_sha256`: `00f6b9895e9645809c861bd3ac094da94b311f271941a42ab6c88ef4d2b5f7b3`) |
| `tools/verify_kernels.py --track inference --workers 2` (Icarus Verilog) | **PASS** across all `75,540` deterministic vectors (`vectors_sha256`: `10fdd1936a39fbfc1006889a8162b5be347cee37caa02ef5c6c587706f7d3b6a`) |

## Gate Breakdown (1,496 Generic Cells)

| Cell Type | Count | Structural Role |
|---|---:|---|
| `$_MUX_` | 808 | 480 Booth `c[0..7]`/`r[1..7]` + 24 `g1..g3` `hv` + 31 low-bit folds + 273 compressor FAs |
| `$_XOR_` + `$_XNOR_` | 571 + 41 = 612 | Exact $(H-1)$ column parity floor + 24 `g1..g3` `one` + 31 low-bit folds |
| 2-input non-XOR (`$_NAND_`, `$_ANDNOT_`, `$_NOR_`, `$_AND_`, `$_OR_`) | 25 + 9 + 9 + 8 + 1 = 52 | 24 upper `~low_mag` + 8 `g0_lm` + 8 `g0_hv` + 1 col-0 unfold + 11 compressor HAs/const-1 |
| `$_NOT_` | **24** | Exact irreducible `~b[3,5,7]` across 8 lanes (**0 on port `a`, 0 internal**) |
| **Total** | **1,496** | |

## Key Architectural & Synthesis Techniques

1. **Polarity-aware 3-cell full adders & 4:2 compressors:** All 273 full adders stay at 3 generic cells via explicit polarity-matched functions (`fa0p..fa3n`, `c42p/c42n`) combined with column-8 4:2 compressors, deferred zero-cell constant-1 absorption ($b + 1 = ar{b} + 2b$ on even-height constant columns 12, 14, and 16), and `inv_first` column scheduling on columns 1, 13, and 15 — driving internal `$_NOT_` cells to **0**.
2. **Eliminating the final 8 port-`a` inverters (1,504 → 1,496):** Netlist tracing showed the remaining 8 `NOT(a[0], a[8], ..., a[56])` cells arose from ABC mapping upper Booth `~low_mag` signals as `$_OR_(~one, ~x[0])` instead of `$_NAND_(one, x[0])`. Rewriting `g1..g3` control via `n1 = lo ~^ mid`, `lm = (~n1) & x[0]`, and direct `nhv = n1 ? (~mid) : neg` immediately converted 22 of 24 to `$_NAND_` (1,498 cells), and capping `fa1n` usage to 2 in columns 4 and 6 ensured column 7's half adder absorbed every positive fold carry so the final two `g3` lanes also mapped to `$_NAND_` (1,496 cells).
