`timescale 1ns/1ps
// Reference testbench: exhaustive-style random check against a golden model.
module tb_alu;
    reg  [7:0] a, b;
    reg  [3:0] opcode;
    wire [7:0] out;
    wire zero, carry, negative, overflow;
    reg  [7:0] e_out; reg e_c, e_v; reg [8:0] t;
    integer i, errors;

    alu dut (.a(a), .b(b), .opcode(opcode), .out(out), .zero(zero),
             .carry(carry), .negative(negative), .overflow(overflow));

    task check;
        begin
            e_c = 0; e_v = 0;
            case (opcode)
                4'd0: begin t = a + b; e_out = t[7:0]; e_c = t[8]; e_v = (a[7] == b[7]) && (e_out[7] != a[7]); end
                4'd1: begin t = {1'b0,a} - {1'b0,b}; e_out = t[7:0]; e_c = t[8]; e_v = (a[7] != b[7]) && (e_out[7] != a[7]); end
                4'd2: e_out = a & b;
                4'd3: e_out = a | b;
                4'd4: e_out = a ^ b;
                4'd5: e_out = ~a;
                4'd6: begin e_out = a << b[2:0]; e_c = (b[2:0] != 0) ? a[8 - b[2:0]] : 1'b0; end
                4'd7: begin e_out = a >> b[2:0]; e_c = (b[2:0] != 0) ? a[b[2:0] - 1] : 1'b0; end
                default: e_out = 8'h00;
            endcase
            if (out !== e_out || zero !== (e_out == 0) || negative !== e_out[7] || carry !== e_c || overflow !== e_v) begin
                $display("Mismatch op=%0d a=%h b=%h out=%h exp=%h c=%b/%b v=%b/%b", opcode, a, b, out, e_out, carry, e_c, overflow, e_v);
                errors = errors + 1;
            end
        end
    endtask

    initial begin
        errors = 0;
        for (i = 0; i < 3000; i = i + 1) begin
            a = $random; b = $random; opcode = i % 9;
            if (i % 50 == 0) b = a;          // zero results
            if (i % 37 == 0) a = 8'h7F;      // overflow corner
            #5; check;
        end
        if (errors) $fatal(1, "ALU: %0d mismatches", errors);
        $display("[TEST PASSED] All verification checks completed successfully.");
        $finish;
    end
endmodule
