module dot8 (
    input wire [63:0] a,
    input wire [63:0] b,
    output reg [31:0] result
);
    integer i;
    reg signed [18:0] acc;
    reg signed [7:0] sa, sb;
    reg signed [15:0] p;

    always @* begin
        acc = 19'sd0;
        for (i = 0; i < 8; i = i + 1) begin
            sa = a[i*8 +: 8];
            sb = b[i*8 +: 8];
            p = sa * sb;
            acc = acc + {{3{p[15]}}, p};
        end
        result = acc;
    end
endmodule
