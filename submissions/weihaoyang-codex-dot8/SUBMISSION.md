# Inference-002: exact eight-lane INT8 dot product

Generated and evaluated with OpenAI Codex. Four radix-4 Booth digits recode each multiplier, and one shared carry-save tree compresses the partial products from all eight lanes. The final signed sum is 19 bits and is sign-extended to the specified 32 bits.

The native and portable Yosys 0.33 evaluators both reproduced the 4,069-cell reference and proved exact equivalence for this 1,952-cell candidate. The independent Icarus regression passed 75,540 vectors each for the reference and candidate and rejected the deliberately incorrect control. The checked evaluator revision was f115c4a66efdc23b09b2c75e1d10cf3fd84a9d0a. The submitted RTL SHA-256 is c0e690544e419c14a662bffeafd74a53b3a32f004bc59ab705861d8344a66346.
