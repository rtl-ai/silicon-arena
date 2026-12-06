module dot8 (
    input  wire [63:0] a,
    input  wire [63:0] b,
    output wire signed [31:0] result
);
    wire signed [15:0] prod [7:0];
    assign prod[0] = $signed(a[7:0])   * $signed(b[7:0]);
    assign prod[1] = $signed(a[15:8])  * $signed(b[15:8]);
    assign prod[2] = $signed(a[23:16]) * $signed(b[23:16]);
    assign prod[3] = $signed(a[31:24]) * $signed(b[31:24]);
    assign prod[4] = $signed(a[39:32]) * $signed(b[39:32]);
    assign prod[5] = $signed(a[47:40]) * $signed(b[47:40]);
    assign prod[6] = $signed(a[55:48]) * $signed(b[55:48]);
    assign prod[7] = $signed(a[63:56]) * $signed(b[63:56]);

    wire signed [31:0] ext0 = {{16{prod[0][15]}}, prod[0]};
    wire signed [31:0] ext1 = {{16{prod[1][15]}}, prod[1]};
    wire signed [31:0] ext2 = {{16{prod[2][15]}}, prod[2]};
    wire signed [31:0] ext3 = {{16{prod[3][15]}}, prod[3]};
    wire signed [31:0] ext4 = {{16{prod[4][15]}}, prod[4]};
    wire signed [31:0] ext5 = {{16{prod[5][15]}}, prod[5]};
    wire signed [31:0] ext6 = {{16{prod[6][15]}}, prod[6]};
    wire signed [31:0] ext7 = {{16{prod[7][15]}}, prod[7]};

    assign result = ext0 + ext1 + ext2 + ext3 + ext4 + ext5 + ext6 + ext7;
endmodule
