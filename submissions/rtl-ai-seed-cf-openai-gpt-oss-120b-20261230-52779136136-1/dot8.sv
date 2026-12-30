module dot8 (
    input  wire [63:0] a,
    input  wire [63:0] b,
    output wire signed [31:0] result
);
    wire signed [15:0] p0 = $signed(a[7:0])   * $signed(b[7:0]);
    wire signed [15:0] p1 = $signed(a[15:8])  * $signed(b[15:8]);
    wire signed [15:0] p2 = $signed(a[23:16]) * $signed(b[23:16]);
    wire signed [15:0] p3 = $signed(a[31:24]) * $signed(b[31:24]);
    wire signed [15:0] p4 = $signed(a[39:32]) * $signed(b[39:32]);
    wire signed [15:0] p5 = $signed(a[47:40]) * $signed(b[47:40]);
    wire signed [15:0] p6 = $signed(a[55:48]) * $signed(b[55:48]);
    wire signed [15:0] p7 = $signed(a[63:56]) * $signed(b[63:56]);

    assign result =
        {{16{p0[15]}}, p0} +
        {{16{p1[15]}}, p1} +
        {{16{p2[15]}}, p2} +
        {{16{p3[15]}}, p3} +
        {{16{p4[15]}}, p4} +
        {{16{p5[15]}}, p5} +
        {{16{p6[15]}}, p6} +
        {{16{p7[15]}}, p7};
endmodule
