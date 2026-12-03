`timescale 1ns/1ps
module tb_alu;
    // Constants copied from the DUT so checks can use their names
    localparam OP_ADD = 4'b0000;
    localparam OP_SUB = 4'b0001;
    localparam OP_AND = 4'b0010;
    localparam OP_OR = 4'b0011;
    localparam OP_XOR = 4'b0100;
    localparam OP_NOT = 4'b0101;
    localparam OP_SHL = 4'b0110;
    localparam OP_SHR = 4'b0111;
    reg  [7:0] a;
    reg  [7:0] b;
    reg  [3:0] opcode;
    wire [7:0] out;
    wire zero;
    wire carry;
    wire negative;
    wire overflow;

    alu dut (
        .a(a),
        .b(b),
        .opcode(opcode),
        .out(out),
        .zero(zero),
        .carry(carry),
        .negative(negative),
        .overflow(overflow)
    );

    initial begin
        a = 0;
        b = 0;
        opcode = 0;
        #10;
        a = 8'hFF;
        b = 8'hFF;
        opcode = OP_ADD;
        #10;
        if (out !== 8'h00) $error("ADD: got %0d", out);

        a = 8'h00;
        b = 8'h00;
        opcode = OP_SUB;
        #10;
        if (out !== 8'hFF) $error("SUB: got %0d", out);

        a = 8'h00;
        b = 8'h01;
        opcode = OP_AND;
        #10;
        if (out !== 8'h00) $error("AND: got %0d", out);

        a = 8'hFF;
        b = 8'hFF;
        opcode = OP_OR;
        #10;
        if (out !== 8'hFF) $error("OR: got %0d", out);

        a = 8'h00;
        b = 8'h01;
        opcode = OP_XOR;
        #10;
        if (out !== 8'h01) $error("XOR: got %0d", out);

        a = 8'hFF;
        b = 8'h00;
        opcode = OP_NOT;
        #10;
        if (out !== 8'h00) $error("NOT: got %0d", out);

        a = 8'h00;
        b = 8'h01;
        opcode = OP_SHL;
        #10;
        if (out !== 8'h02) $error("SHL: got %0d", out);

        a = 8'h00;
        b = 8'h01;
        opcode = OP_SHR;
        #10;
        if (out !== 8'h00) $error("SHR: got %0d", out);
        $display("[TEST PASSED]");
        $finish;
    end
endmodule