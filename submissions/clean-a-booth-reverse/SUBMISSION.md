# Inference-002 · Reverse-order Booth compressor

This candidate uses radix-4 Booth partial products with a single 19-bit accumulator across all eight lanes. For Booth digit group 1, it folds the least-significant complemented bit and the negation correction into an uncomplemented bit and a carry one column higher. For bit `p` and negation flag `n`, the identity is `(p ^ n) + n = p + 2*(n & ~p)`. The other three groups retain the usual correction bits. The compressor reverses the initial order of terms in each weighted column. Each full adder implements its carry with a mux controlled by the parity of the first two inputs. The result is sign-extended to 32 bits.

The fixed judge reproduced the 4,069-cell baseline and mapped the candidate to 1,941 generic cells with native Yosys 0.33 (2584903a060). Algebraic rewriting proved the mapped gate netlist equivalent to the exact signed dot product. Icarus Verilog 12.0 independently passed all 75,540 deterministic vectors for the candidate and reference. The multiply-to-add negative control was rejected. This is a local score pending maintainer review. Physical area, timing, power, and process corner are unmeasured.

```sh
python3 tools/fast_judge.py submissions/clean-a-booth-reverse/dot8.sv --engine native
python3 tools/verify_kernels.py --track inference --trusted-candidate submissions/clean-a-booth-reverse/dot8.sv --workers 2
python3 tools/verify_kernels.py --track inference --self-test --workers 2
```

Candidate SHA-256 `50fde11e9719397ed3c3d3ffe04b0d0b552d99e4ec88fa73d1dfff7b55fa5b51`.
