`timescale 1ns/1ps
module tb_sync_fifo;
    reg clk, rst_n, wr_en, rd_en;
    reg [7:0] wr_data;
    wire [7:0] rd_data;
    wire full, empty;
    wire [4:0] fifo_count;

    sync_fifo #(.DATA_WIDTH(8), .FIFO_DEPTH(16)) dut (
        .clk(clk), .rst_n(rst_n),
        .wr_en(wr_en), .wr_data(wr_data),
        .rd_en(rd_en), .rd_data(rd_data),
        .full(full), .empty(empty),
        .fifo_count(fifo_count)
    );

    always #5 clk = ~clk;

    initial begin
        clk = 0; rst_n = 0; wr_en = 0; rd_en = 0; wr_data = 8'h00;
        #20;
        rst_n = 1;

        // Check initial empty
        if (!empty || full) $fatal(1, "Initial empty/full flags incorrect");

        // Write 4 items
        @(posedge clk);
        wr_en = 1; wr_data = 8'h11;
        @(posedge clk); wr_data = 8'h22;
        @(posedge clk); wr_data = 8'h33;
        @(posedge clk); wr_data = 8'h44;
        @(posedge clk);
        wr_en = 0;
        #10;

        // Read items and verify
        @(posedge clk);
        rd_en = 1;
        @(posedge clk);
        if (rd_data !== 8'h11) $fatal(1, "Read mismatch 1");
        @(posedge clk);
        if (rd_data !== 8'h22) $fatal(1, "Read mismatch 2");
        @(posedge clk);
        rd_en = 0;
        #20;

        $display("[TEST PASSED] Synchronous FIFO verification passed.");
        $finish;
    end
endmodule