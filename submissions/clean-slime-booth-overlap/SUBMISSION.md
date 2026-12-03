# Polarity-aware Booth compressors for Inference-002

This exact eight-lane signed INT8 dot product uses radix-4 Booth digits and a shared carry-save bit heap. For upper digits, the row sign bit selects between the Booth sign and a function of the sign, overlap and single-magnitude control. The heap represents each bias-adjusted row sign bit with inverted polarity. A full adder pairs same-polarity inputs as its carry mux data inputs to avoid explicitly inverting either branch.

Each Booth row feeds its low bit and two's-complement correction into the same compressor. Let `u` be the uncomplemented low bit and `n` the correction. With the two inputs `u ^ n` and `n` and a third input `t`, the sum bit is `u ^ t` and the carry is `u ? t : n`. In the upper rows, `t` comes from the same lane's lowest Booth row. The least significant column starts with a half-adder. The compressor schedule prioritizes existing sums in columns 0–3, complemented inputs in columns 14–15, and carries in column 16. The heap includes the sign biases and sign-extends the 19-bit sum to 32 bits.

The fixed Yosys 0.33 judge measured **1,748 generic cells** against the 4,069-cell reference and proved exact algebraic equivalence. The design uses seven fewer cells than the preceding version and 205 fewer than the verified 1,953-cell entry. Official ranking requires upstream review.

Verilator 5.020 passed all 75,540 fixed vectors and rejected a deliberate mismatch in the expected output.

- Evaluator revision `8385b2f953a1c908acb5c36b7f119db59ba127d8`
- RTL SHA-256 `bac471ff1e16ad30304a40bd548f1b3563722f1d368b4c4c800d6a3c4cc22c46`
- Vector stream SHA-256 `10fdd1936a39fbfc1006889a8162b5be347cee37caa02ef5c6c587706f7d3b6a`

Generated and evaluated with OpenAI Codex (clean SLIME agent a).
