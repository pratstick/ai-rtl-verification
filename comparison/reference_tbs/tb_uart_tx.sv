`timescale 1ns/1ps
// Reference testbench: cycle-accurate check of every output for each frame.
module tb_uart_tx;
    reg clk = 0, rst_n = 0, tx_start = 0;
    reg [7:0] tx_data = 0;
    wire tx_active, tx_serial, tx_done;
    reg e_serial, e_active, e_done;
    integer f, k, errors = 0;

    uart_tx #(.CLKS_PER_BIT(16)) dut (.clk(clk), .rst_n(rst_n), .tx_start(tx_start), .tx_data(tx_data),
        .tx_active(tx_active), .tx_serial(tx_serial), .tx_done(tx_done));
    always #5 clk = ~clk;

    initial begin
        repeat (2) @(negedge clk);
        if (tx_serial !== 1 || tx_active !== 0 || tx_done !== 0) $fatal(1, "bad reset outputs");
        rst_n = 1;
        for (f = 0; f < 10; f = f + 1) begin
            repeat (3) @(negedge clk);
            if (tx_serial !== 1 || tx_active !== 0 || tx_done !== 0) errors = errors + 1;
            tx_data = (f == 0) ? 8'h00 : (f == 1) ? 8'hFF : $random;
            tx_start = 1;
            // k = posedges after the one that accepted tx_start (k = 0)
            for (k = 0; k <= 163; k = k + 1) begin
                @(posedge clk); #1;
                tx_start = 0;
                e_serial = (k == 0) ? 1'b1 : (k <= 16) ? 1'b0 : (k <= 144) ? tx_data[(k - 17) / 16] : 1'b1;
                e_done   = (k == 160);
                e_active = (k <= 160);
                if (tx_serial !== e_serial || tx_done !== e_done || tx_active !== e_active) begin
                    errors = errors + 1;
                    if (errors < 5) $display("frame %0d k=%0d serial %b/%b done %b/%b active %b/%b", f, k,
                        tx_serial, e_serial, tx_done, e_done, tx_active, e_active);
                end
            end
        end
        if (errors) $fatal(1, "uart_tx: %0d errors", errors);
        $display("[TEST PASSED] All verification checks completed successfully.");
        $finish;
    end
endmodule
