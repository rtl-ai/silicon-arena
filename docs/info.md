# SiliconArena A0 — shuttle prototype

## How it works

A byte-wide signed INT8 vector dot-product accumulator, based on the accepted PR #18 RTL (zcqsaz). The fixed interface is documented in [the A0 contract](https://github.com/rtl-ai/silicon-arena/blob/main/manufacturing/A0.md). It is a shared-shuttle experiment, not a discrete or production-qualified ASIC.

- ui_in[7:0]: data byte (lane 0 first), or output byte index.
- uio_in[2:0]: command (all eight bidirectional pads are inputs to the ASIC).
- uo_out[7:0]: output byte or status.
- clk: one command on each rising edge. rst_n: synchronous active-low reset; ena: active-high enable.
- Clock target 5 MHz; not a measured clock. The area request is 8x2 tiles, not a confirmed fit.

The Python SDK executes vector and matrix-vector products and a synthetic two-layer quantized MLP by issuing hardware commands. Requantization, bias and ReLU are explicitly on the host. No claim of performance, model accuracy, physical signoff, fabrication or shipment is made.

## How to test

Use the Python SDK and ttboard adapter in the A0 contract. A trained Iris classifier provides a small repeatable workload; the independent software reference achieves 29/30 on a held-out split. ASIC execution is not claimed until the same workload is run on received silicon.
