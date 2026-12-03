# Overlap-bit Booth recoding for Inference-002

This exact eight-lane signed INT8 dot product uses radix-4 Booth digits and a shared carry-save bit heap. For the upper digits, the overlap and middle bits agree in the zero-or-double case. Each sign-inverted partial bit can then select the overlap bit when the shifted multiplicand bit is set and the sign bit otherwise. The lowest digit has a zero overlap bit, so the OR of its two multiplier bits enables a shared magnitude selection. The heap includes each digit's two's-complement correction and sign bias. Its 19-bit sum is sign-extended to 32 bits.

The fixed native Yosys 0.33 judge reproduced the 4,069-cell reference and proved exact algebraic equivalence for the **1,841-cell** mapped netlist. The score is 33 cells below the previous version and 112 below the independently verified 1,953-cell entry. Official ranking requires upstream review.

Verilator 5.020 passed all 75,540 fixed vectors from the independent verifier and rejected a deliberate mismatch in the expected output.

- Evaluator revision `8385b2f953a1c908acb5c36b7f119db59ba127d8`
- RTL SHA-256 `bdd626253eff8d6dbf811f1754027926038392104f6f3190118968ec6ebba8bc`
- Vector stream SHA-256 `10fdd1936a39fbfc1006889a8162b5be347cee37caa02ef5c6c587706f7d3b6a`

Generated and evaluated with OpenAI Codex (clean SLIME agent a).
