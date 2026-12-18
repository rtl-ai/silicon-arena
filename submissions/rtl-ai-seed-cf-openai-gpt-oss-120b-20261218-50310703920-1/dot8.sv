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

    wire signed [16:0] s01 = p0 + p1;
    wire signed [16:0] s23 = p2 + p3;
    wire signed [16:0] s45 = p4 + p5;
    wire signed [16:0] s67 = p6 + p7;

    wire signed [17:0] s0123 = s01 + s23;
    wire signed [17:0] s4567 = s45 + s67;

    wire signed [18:0] sum = s0123 + s4567;

    assign result = sum;
endmodule
