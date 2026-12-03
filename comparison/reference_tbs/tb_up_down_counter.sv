`timescale 1ns/1ps
module tb_up_down_counter;
    reg clk = 0, rst_n = 0, enable = 0, up_down = 0, load = 0;
    reg  [7:0] load_data = 0;
    wire [7:0] count;
    wire terminal_count;
    reg  [7:0] model; integer i, errors = 0;

    up_down_counter #(.WIDTH(8)) dut (.clk(clk), .rst_n(rst_n), .enable(enable), .up_down(up_down),
        .load(load), .load_data(load_data), .count(count), .terminal_count(terminal_count));
    always #5 clk = ~clk;

    initial begin
        model = 0;
        repeat (2) @(negedge clk);
        if (count !== 0) $fatal(1, "count not 0 in reset");
        rst_n = 1;
        for (i = 0; i < 2000; i = i + 1) begin
            @(negedge clk);
            enable = ($random % 4) != 0; up_down = (i / 300) % 2 ? $random : (i / 150) % 2;
            load = ($random % 40) == 0; load_data = (i % 3 == 0) ? 8'hFE : $random;
            #1;
            if (terminal_count !== (enable && ((up_down && model == 8'hFF) || (!up_down && model == 8'h00))))
                errors = errors + 1;
            @(posedge clk); #1;
            if (load) model = load_data; else if (enable) model = up_down ? model + 1 : model - 1;
            if (count !== model) errors = errors + 1;
        end
        rst_n = 0; #1; if (count !== 0) errors = errors + 1;
        if (errors) $fatal(1, "counter: %0d mismatches", errors);
        $display("[TEST PASSED] All verification checks completed successfully.");
        $finish;
    end
endmodule
