`timescale 1ns/1ps
module tb_alu;
    // Constants copied from the DUT so checks can use their names
    localparam OP_ADD = 4'b0000;
    localparam OP_SUB = 4'b0001;
    localparam OP_AND = 4'b0010;
    localparam OP_OR  = 4'b0011;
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
        // Stimulus
        a = 8'h01; // Add
        b = 8'h02;
        opcode = OP_ADD;
        #10; // Wait for 10 ns
        // Check
        if (out !== 8'h03) $error("Addition failed: expected 'h03, got 0x%h", out);

        a = 8'h01; // Subtraction
        b = 8'h02;
        opcode = OP_SUB;
        #10; // Wait for 10 ns
        // Check
        if (out !== 8'h00) $error("Subtraction failed: expected 'h00, got 0x%h", out);

        a = 8'h01; // AND
        b = 8'h02;
        opcode = OP_AND;
        #10; // Wait for 10 ns
        // Check
        if (out !== 8'h00) $error("AND failed: expected 'h00, got 0x%h", out);

        a = 8'h01; // OR
        b = 8'h02;
        opcode = OP_OR;
        #10; // Wait for 10 ns
        // Check
        if (out !== 8'h03) $error("OR failed: expected 'h03, got 0x%h", out);

        a = 8'h01; // XOR
        b = 8'h02;
        opcode = OP_XOR;
        #10; // Wait for 10 ns
        // Check
        if (out !== 8'h03) $error("XOR failed: expected 'h03, got 0x%h", out);

        a = 8'h01; // NOT
        b = 8'h02;
        opcode = OP_NOT;
        #10; // Wait for 10 ns
        // Check
        if (out !== 8'h00) $error("NOT failed: expected 'h00, got 0x%h", out);

        a = 8'h01; // SHL
        b = 8'h02;
        opcode = OP_SHL;
        #10; // Wait for 10 ns
        // Check
        if (out !== 8'h04) $error("SHL failed: expected 'h04, got 0x%h", out);

        a = 8'h01; // SHR
        b = 8'h02;
        opcode = OP_SHR;
        #10; // Wait for 10 ns
        // Check
        if (out !== 8'h00) $error("SHR failed: expected 'h00, got 0x%h", out);

        $display("[TEST PASSED]");
        $finish;
    end
endmodule