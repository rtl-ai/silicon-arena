// A named arithmetic cut point shared by the two obligations.
module byte_product (
    input wire signed [7:0] x, y,
    output wire signed [15:0] p
);
    assign p = x * y;
endmodule

module product_lemma (
    input wire signed [7:0] x, y,
    output wire ok
);
    wire signed [15:0] p;
    byte_product refmul(x, y, p);

    // In Z/(2^16) the sign bit of y has weight -128.
    wire [15:0] sx = {{8{x[7]}}, x};
    wire [15:0] partial [0:7];
    assign partial[0] = 16'b0;
    for (genvar j = 0; j < 7; j = j + 1) begin : digits
        assign partial[j+1] = partial[j] + (y[j] ? (sx << j) : 16'b0);
    end
    wire [15:0] expanded = partial[7] - (y[7] ? (sx << 7) : 16'b0);
    assign ok = (p == expanded);
endmodule

module step_lemma (
    input wire clk, reset, clear, enable,
    input wire signed [7:0] activation, gradient,
    output wire ok,
    output wire [114:0] trace
);
    wire signed [31:0] total;
    gradient_accumulator dut(clk, reset, clear, enable, activation, gradient, total);

    wire signed [15:0] p;
    byte_product refmul(activation, gradient, p);
    wire [32:0] addend = {{17{p[15]}}, p};
    wire [32:0] sum = {1'b0, total} + (enable ? addend : 33'b0);

    // Sample the actual pre-state. No independent initial-state match is assumed.
    reg [31:0] expected;
    reg [50:0] before_edge;
    always @(posedge clk) begin
        expected <= (reset || clear) ? 32'b0 : sum[31:0];
        before_edge <= {total, reset, clear, enable, activation, gradient};
    end
    assign ok = (total == expected);
    assign trace = {before_edge, expected, total};
endmodule
