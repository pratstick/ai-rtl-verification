`timescale 1ns/1ps
module tb_up_down_counter;
    logic clk;
    logic rst_n;
    logic enable;
    logic up_down;
    logic load;
    logic [31:0] load_data;
    wire [31:0] count;
    wire terminal_count;

    up_down_counter dut (
        .clk(clk),
        .rst_n(rst_n),
        .enable(enable),
        .up_down(up_down),
        .load(load),
        .load_data(load_data),
        .count(count),
        .terminal_count(terminal_count)
    );

    always #5 clk = ~clk;


    initial begin
        enable = '0;
        up_down = '0;
        load = '0;
        load_data = '0;
        clk = 1'b0;
        rst_n = 1'b0;
        #20;
        rst_n = 1'b1;

        #100;
        if (^(count) === 1'bx) $error("count is X after reset");
        if (^(terminal_count) === 1'bx) $error("terminal_count is X after reset");
        $display("[TEST PASSED] Smoke test completed for up_down_counter.");
        $finish;
    end
endmodule