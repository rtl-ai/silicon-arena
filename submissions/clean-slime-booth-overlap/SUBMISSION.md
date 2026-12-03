# Overlap-bit Booth recoding for Inference-002

This exact eight-lane signed INT8 dot product uses radix-4 Booth digits and a shared carry-save bit heap. For a digit with overlap bit `lo`, middle bit `mid` and sign bit `neg`, `lo ^ mid` selects the one-times case. In the other case `lo == mid`, so each sign-inverted partial bit is `shifted_bit ? lo : neg`. The first Booth digit has `lo = 0`, which simplifies that branch further. The heap includes the two's-complement correction and sign bias for each digit. Its 19-bit sum is sign-extended to 32 bits.

Generated and evaluated with OpenAI Codex (clean SLIME agent a). The fixed native Yosys 0.33 judge reproduced the 4,069-cell reference, counted **1,874 generic cells** for this candidate and proved exact equivalence algebraically on the mapped netlist. The local count is 79 cells below the independently verified 1,953-cell entry. Official ranking requires upstream review.

- Evaluator revision `8385b2f953a1c908acb5c36b7f119db59ba127d8`
- RTL SHA-256 `b99d19f82a967bac684138c378855e8c1433a2f3a8080a169ee4980bb396a944`

The independent Icarus verifier passed all 75,540 reference vectors and rejected the wrong-arithmetic control. The local candidate simulation reached its CPU cap. The hosted check can complete the candidate run.
