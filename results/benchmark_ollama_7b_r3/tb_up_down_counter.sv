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
        // Test count up
        enable = 1;
        up_down = 1;
        load = 0;
        load_data = 8'h00;
        @(posedge clk);
        if (count !== 8'h00) $error("Count up failed at 0");
        for (int i = 1; i < 256; i++) begin
        @(posedge clk);
        if (count !== i) $error("Count up failed at %0h", i);
        end

        // Test count down
        enable = 1;
        up_down = 0;
        load = 0;
        load_data = 8'hFF;
        @(posedge clk);
        if (count !== 8'hFF) $error("Count down failed at 255");
        for (int i = 254; i >= 0; i--) begin
        @(posedge clk);
        if (count !== i) $error("Count down failed at %0h", i);
        end
        $display("[TEST PASSED]");
        $finish;
    end
endmodule