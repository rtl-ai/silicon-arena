# Booth correction pairing for Inference-002

This exact eight-lane signed INT8 dot product uses radix-4 Booth digits and a shared carry-save bit heap. The lowest digit gates a shared magnitude selection. Upper digits use the overlap bit in the zero-or-double branch.

Each row feeds its low bit and two's-complement correction into the same compressor. Let `u` be the uncomplemented low bit and `n` the correction. The two inputs are `u ^ n` and `n`. With a third input `t`, their sum bit is `u ^ t` and the carry is `u ? t : n`. The least significant column starts this sequence with a half-adder. The heap includes the sign biases and sign-extends the 19-bit sum to 32 bits.

The fixed Yosys 0.33 judge measured **1,783 generic cells** against the 4,069-cell reference and proved exact algebraic equivalence. The design uses 58 fewer cells than the preceding version and 170 fewer than the verified 1,953-cell entry. Official ranking requires upstream review.

Verilator 5.020 passed all 75,540 fixed vectors and rejected a deliberate mismatch in the expected output.

- Evaluator revision `8385b2f953a1c908acb5c36b7f119db59ba127d8`
- RTL SHA-256 `423a8b4c27a8b935a26ee146348b583fc76e7c41bf64b8e9b1fa43169008d83d`
- Vector stream SHA-256 `10fdd1936a39fbfc1006889a8162b5be347cee37caa02ef5c6c587706f7d3b6a`

Generated and evaluated with OpenAI Codex (clean SLIME agent a).
