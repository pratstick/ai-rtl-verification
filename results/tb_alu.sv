`timescale 1ns/1ps
module tb_alu;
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
        // Initial conditions
        a = 0;
        b = 0;
        opcode = OP_ADD;

        #40; // Wait for one cycle

        // Stimulus
        a = 0x01;
        b = 0x02;
        opcode = OP_SUB;

        #40; // Wait for another cycle

        // Check outputs
        if (out !== 0x01) $error("OUT should be 0x01");
        if (zero !== 1'b0) $error("ZERO should be 1'b0");
        if (carry !== 1'b0) $error("CARRY should be 1'b0");
        if (negative !== 1'b0) $error("NEGATIVE should be 1'b0");
        if (overflow !== 1'b0) $error("OVERFLOW should be 1'b0");

        // Close the module
        $display("[TEST PASSED]");
        $finish;
    end
endmodule