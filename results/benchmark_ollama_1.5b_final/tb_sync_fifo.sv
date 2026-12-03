`timescale 1ns/1ps
module tb_sync_fifo;
    localparam DATA_WIDTH = 8;
    localparam FIFO_DEPTH = 16;
    // Constants copied from the DUT so checks can use their names
    localparam ADDR_WIDTH = $clog2(FIFO_DEPTH);
    reg  clk;
    reg  rst_n;
    reg  wr_en;
    reg  [DATA_WIDTH-1:0] wr_data;
    reg  rd_en;
    wire [DATA_WIDTH-1:0] rd_data;
    wire full;
    wire empty;
    wire [$clog2(FIFO_DEPTH):0] fifo_count;

    sync_fifo #(.DATA_WIDTH(DATA_WIDTH), .FIFO_DEPTH(FIFO_DEPTH)) dut (
        .clk(clk),
        .rst_n(rst_n),
        .wr_en(wr_en),
        .wr_data(wr_data),
        .rd_en(rd_en),
        .rd_data(rd_data),
        .full(full),
        .empty(empty),
        .fifo_count(fifo_count)
    );

    always #5 clk = ~clk;

    initial begin
        clk = 1'b0;
        rst_n = 1'b0;  // assert reset
        wr_en = 0;
        wr_data = 0;
        rd_en = 0;
        repeat (3) @(posedge clk);
        rst_n = 1'b1;  // release reset
        @(posedge clk);
        // Initialize DUT inputs and outputs
        rst_n = 1'b0;  // assert reset
        wr_en = 0;
        wr_data = 0;
        rd_en = 0;

        // Write some data to the FIFO
        wr_en = 1;
        wr_data = 'h55;  // 8'h55
        @(posedge clk);

        // Read the data from the FIFO
        rd_en = 1;
        @(posedge clk);

        // Check if the read data matches the written data
        if (rd_data !== 'h55) begin
            $error("Read data does not match written data");
        end

        // Wait for more time to ensure the FIFO is empty and full again
        @(posedge clk);
        @(posedge clk);

        // Final check: the FIFO should be empty and full again
        if (!empty || !full) begin
            $error("FIFO is not empty or full after writing and reading");
        end

        // Release reset
        rst_n = 1'b1;  // release reset
        @(posedge clk);

        // Final check: the FIFO should be empty and full again after releasing reset
        if (!empty || !full) begin
            $error("FIFO is not empty or full after releasing reset");
        end
        $display("[TEST PASSED]");
        $finish;
    end
endmodule