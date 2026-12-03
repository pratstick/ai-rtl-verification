`timescale 1ns/1ps
module tb_up_down_counter;
    localparam WIDTH = 8;
    reg  clk;
    reg  rst_n;
    reg  enable;
    reg  up_down;
    reg  load;
    reg  [WIDTH-1:0] load_data;
    wire [WIDTH-1:0] count;
    wire terminal_count;

    up_down_counter #(.WIDTH(WIDTH)) dut (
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
        clk = 1'b0;
        rst_n = 1'b0;  // assert reset
        enable = 0;
        up_down = 0;
        load = 0;
        load_data = 0;
        repeat (3) @(posedge clk);
        rst_n = 1'b1;  // release reset
        @(posedge clk);
        if (count !== 255) $error("Count did not reach 255");
        if (count !== 0) $error("Count did not reach 0");
        $display("[TEST PASSED]");
        $finish;
    end
endmodule