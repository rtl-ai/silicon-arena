// SPDX-License-Identifier: MIT
// A0: byte-wide, externally clocked INT8 dot-product accumulator.
module tt_um_rtl_ai_arena_a0 (
    input wire [7:0] ui_in,
    output reg [7:0] uo_out,
    input wire [7:0] uio_in,
    output wire [7:0] uio_out,
    output wire [7:0] uio_oe,
    input wire ena, clk, rst_n
);
    localparam [2:0] NOP=0, LOAD_A=1, LOAD_B=2, MAC=3,
                     READ=4, CLEAR=5, STATUS=6;
    reg [63:0] a, b;
    reg [3:0] na, nb;
    reg [31:0] acc;
    reg fault;
    wire [2:0] cmd = uio_in[2:0];
    wire ready = (na == 8 && nb == 8);
    wire signed [31:0] partial;
    dot8 compute (.a(a), .b(b), .result(partial));
    assign uio_out = 8'b0;
    assign uio_oe = 8'b0;
    wire unused = &{1'b0, uio_in[7:3]};
    always @(posedge clk) begin
        if (!rst_n) begin
            a <= 0; b <= 0; na <= 0; nb <= 0; acc <= 0; fault <= 0;
        end else if (ena) begin
            case (cmd)
                CLEAR: begin
                    a <= 0; b <= 0; na <= 0; nb <= 0; acc <= 0; fault <= 0;
                end
                LOAD_A: if (!fault && na < 8) begin
                    a <= {ui_in, a[63:8]}; na <= na + 1'b1;
                end else fault <= 1;
                LOAD_B: if (!fault && nb < 8) begin
                    b <= {ui_in, b[63:8]}; nb <= nb + 1'b1;
                end else fault <= 1;
                MAC: if (!fault && ready) begin
                    acc <= acc + partial;
                    na <= 0; nb <= 0;
                end else fault <= 1;
                NOP, READ, STATUS: begin end
                default: fault <= 1;
            endcase
        end
    end
    always @* begin
        uo_out = 0;
        if (ena && rst_n) begin
            if (cmd == STATUS) uo_out = {fault, ready, 5'b0, 1'b1};
            else if (cmd == READ) begin
                case (ui_in[1:0])
                    0: uo_out = acc[7:0];
                    1: uo_out = acc[15:8];
                    2: uo_out = acc[23:16];
                    3: uo_out = acc[31:24];
                endcase
            end
        end
    end
endmodule
