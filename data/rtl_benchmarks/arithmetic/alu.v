// 8-bit Arithmetic Logic Unit (ALU)
// Supports arithmetic, logical, and shift operations with condition flags
module alu (
    input  wire [7:0] a,
    input  wire [7:0] b,
    input  wire [3:0] opcode,
    output reg  [7:0] out,
    output wire       zero,
    output reg        carry,
    output wire       negative,
    output reg        overflow
);

    localparam OP_ADD = 4'b0000;
    localparam OP_SUB = 4'b0001;
    localparam OP_AND = 4'b0010;
    localparam OP_OR  = 4'b0011;
    localparam OP_XOR = 4'b0100;
    localparam OP_NOT = 4'b0101;
    localparam OP_SHL = 4'b0110;
    localparam OP_SHR = 4'b0111;

    reg [8:0] sum_temp;

    always @(*) begin
        carry = 1'b0;
        overflow = 1'b0;
        case (opcode)
            OP_ADD: begin
                sum_temp = {1'b0, a} + {1'b0, b};
                out = sum_temp[7:0];
                carry = sum_temp[8];
                overflow = (a[7] == b[7]) && (out[7] != a[7]);
            end
            OP_SUB: begin
                sum_temp = {1'b0, a} - {1'b0, b};
                out = sum_temp[7:0];
                carry = sum_temp[8];
                overflow = (a[7] != b[7]) && (out[7] != a[7]);
            end
            OP_AND: out = a & b;
            OP_OR:  out = a | b;
            OP_XOR: out = a ^ b;
            OP_NOT: out = ~a;
            OP_SHL: begin
                out = a << b[2:0];
                carry = (b[2:0] > 0) ? a[8 - b[2:0]] : 1'b0;
            end
            OP_SHR: begin
                out = a >> b[2:0];
                carry = (b[2:0] > 0) ? a[b[2:0] - 1] : 1'b0;
            end
            default: out = 8'h00;
        endcase
    end

    assign zero = (out == 8'h00);
    assign negative = out[7];

endmodule
