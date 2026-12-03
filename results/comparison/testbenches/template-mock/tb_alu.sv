`timescale 1ns/1ps
module tb_alu;
    reg [7:0] a, b;
    reg [3:0] opcode;
    wire [7:0] out;
    wire zero, carry, negative, overflow;

    alu dut (
        .a(a), .b(b), .opcode(opcode),
        .out(out), .zero(zero), .carry(carry),
        .negative(negative), .overflow(overflow)
    );

    initial begin
        $dumpfile("alu.vcd");
        $dumpvars(0, tb_alu);

        // Test 1: ADD
        a = 8'd10; b = 8'd20; opcode = 4'b0000; #10;
        if (out !== 8'd30 || zero !== 1'b0) $fatal(1, "ADD failed");

        // Test 2: SUB
        a = 8'd50; b = 8'd20; opcode = 4'b0001; #10;
        if (out !== 8'd30) $fatal(1, "SUB failed");

        // Test 3: ZERO flag check
        a = 8'd15; b = 8'd15; opcode = 4'b0001; #10;
        if (out !== 8'd0 || zero !== 1'b1) $fatal(1, "ZERO flag failed");

        // Test 4: Bitwise AND
        a = 8'hAA; b = 8'h0F; opcode = 4'b0010; #10;
        if (out !== 8'h0A) $fatal(1, "AND failed");

        $display("[TEST PASSED] All ALU verification checks passed.");
        $finish;
    end
endmodule