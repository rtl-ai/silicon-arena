module dot8 (
    input wire [63:0] a,
    input wire [63:0] b,
    output wire signed [31:0] result
);
    wire signed [7:0] a0 = a[7:0];
    wire signed [7:0] b0 = b[7:0];
    wire signed [7:0] a1 = a[15:8];
    wire signed [7:0] b1 = b[15:8];
    wire signed [7:0] a2 = a[23:16];
    wire signed [7:0] b2 = b[23:16];
    wire signed [7:0] a3 = a[31:24];
    wire signed [7:0] b3 = b[31:24];
    wire signed [7:0] a4 = a[39:32];
    wire signed [7:0] b4 = b[39:32];
    wire signed [7:0] a5 = a[47:40];
    wire signed [7:0] b5 = b[47:40];
    wire signed [7:0] a6 = a[55:48];
    wire signed [7:0] b6 = b[55:48];
    wire signed [7:0] a7 = a[63:56];
    wire signed [7:0] b7 = b[63:56];

    wire signed [15:0] p0 = a0 * b0;
    wire signed [15:0] p1 = a1 * b1;
    wire signed [15:0] p2 = a2 * b2;
    wire signed [15:0] p3 = a3 * b3;
    wire signed [15:0] p4 = a4 * b4;
    wire signed [15:0] p5 = a5 * b5;
    wire signed [15:0] p6 = a6 * b6;
    wire signed [15:0] p7 = a7 * b7;

    wire signed [16:0] s01 = p0 + p1;
    wire signed [16:0] s23 = p2 + p3;
    wire signed [16:0] s45 = p4 + p5;
    wire signed [16:0] s67 = p6 + p7;

    wire signed [17:0] s0123 = s01 + s23;
    wire signed [17:0] s4567 = s45 + s67;

    wire signed [18:0] s01234567 = s0123 + s4567;

    assign result = s01234567;
endmodule
