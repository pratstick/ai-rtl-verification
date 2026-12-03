`timescale 1ns/1ps
module tb_sync_fifo;
    reg clk = 0, rst_n = 0, wr_en = 0, rd_en = 0;
    reg  [7:0] wr_data = 0;
    wire [7:0] rd_data; wire full, empty; wire [4:0] fifo_count;
    reg  [7:0] q [0:15]; integer head = 0, tail = 0, cnt = 0, i, errors = 0;
    reg  [7:0] exp_rd; reg do_w, do_r;

    sync_fifo #(.DATA_WIDTH(8), .FIFO_DEPTH(16)) dut (.clk(clk), .rst_n(rst_n), .wr_en(wr_en), .wr_data(wr_data),
        .rd_en(rd_en), .rd_data(rd_data), .full(full), .empty(empty), .fifo_count(fifo_count));
    always #5 clk = ~clk;

    initial begin
        exp_rd = 0;
        @(negedge clk); rst_n = 1;
        for (i = 0; i < 3000; i = i + 1) begin
            @(negedge clk);
            // phases: mostly-write (fill to full), mostly-read (drain to empty), mixed
            wr_en = ((i / 200) % 3 == 0) ? ($random % 8 != 0) : ((i / 200) % 3 == 1) ? ($random % 8 == 0) : $random;
            rd_en = ((i / 200) % 3 == 0) ? ($random % 8 == 0) : ((i / 200) % 3 == 1) ? ($random % 8 != 0) : $random;
            wr_data = $random;
            #1;
            if (fifo_count !== cnt || full !== (cnt == 16) || empty !== (cnt == 0) || rd_data !== exp_rd)
                errors = errors + 1;
            do_w = wr_en && cnt != 16; do_r = rd_en && cnt != 0;
            @(posedge clk); #1;
            if (do_r) begin exp_rd = q[head]; head = (head + 1) % 16; end
            if (do_w) begin q[tail] = wr_data; tail = (tail + 1) % 16; end
            cnt = cnt + do_w - do_r;
        end
        if (errors) $fatal(1, "fifo: %0d mismatches", errors);
        $display("[TEST PASSED] All verification checks completed successfully.");
        $finish;
    end
endmodule
