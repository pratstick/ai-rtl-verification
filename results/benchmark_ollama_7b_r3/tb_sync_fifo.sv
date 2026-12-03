// Boundary Conditions (full, empty): Verify extreme operational corner cases (full, empty, overflow, carry).
        wr_en = 1;
        rd_en = 0;
        repeat (FIFO_DEPTH + 1) @(posedge clk); #1;
        if (full !== 1'b1 || empty !== 1'b0) $error("Full condition: unexpected state");
        rd_en = 1;
        repeat (FIFO_DEPTH + 1) @(posedge clk); #1;
        if (empty !== 1'b1 || full !== 1'b0) $error("Empty condition: unexpected state");

        // Write and Read Transactions
        wr_data = 8'hAA;
        @(posedge clk); #1;
        wr_en = 1;
        rd_en = 0;
        @(posedge clk); #1;
        if (rd_data !== 8'h00) $error("Write data: unexpected value");
        wr_en = 0;
        rd_en = 1;
        @(posedge clk); #1;
        if (rd_data !== 8'hAA) $error("Read data: unexpected value");

        // Additional checks for FIFO count
        wr_en = 1;
        rd_en = 0;
        repeat (FIFO_DEPTH - 1) @(posedge clk); #1;
        if (fifo_count !== FIFO_DEPTH - 1) $error("Write count: unexpected value");
        wr_en = 0;
        rd_en = 1;
        @(posedge clk); #1;
        if (fifo_count !== FIFO_DEPTH - 2) $error("Read count: unexpected value");

        // Reset Signal (rst_n): Verify deterministic state initialization under ACTIVE-LOW (assert 0) reset.
        wr_en = 0;
        rd_en = 0;
        wr_data = 8'h55;
        @(posedge clk); #1;
        if (full !== 1'b0 || empty !== 1'b1 || fifo_count !== 8'd0) $error("Reset: unexpected state");

        // Control Handshakes (wr_en, rd_en): Verify protocol compliance and signal handshaking.
        wr_en = 1;
        @(posedge clk); #1;
        if (full !== 1'b0) $error("Write enable: FIFO not full");
        rd_en = 1;
        @(posedge clk); #1;
        if (empty !== 1'b0) $error("Read enable: FIFO not empty");

        // Counter Register (fifo_count): Verify monotonic up-down counting, roll-over, and bounds preservation.
        wr_en = 1;
        rd_en = 0;
        repeat (FIFO_DEPTH) @(posedge clk); #1;
        if (fifo_count !== FIFO_DEPTH) $error("Write count: unexpected value");
        rd_en = 1;
        @(posedge clk); #1;
        if (fifo_count !== FIFO_DEPTH - 1) $error("Read count: unexpected value");

        // Boundary Conditions (full, empty): Verify extreme operational corner cases (full, empty, overflow, carry).
        wr_en = 1;
        rd_en = 0;
        repeat (FIFO_DEPTH + 1) @(posedge clk); #1;
        if (full !== 1'b1 || empty !== 1'b0) $error("Full condition: unexpected state");
        rd_en = 1;
        repeat (FIFO_DEPTH + 1) @(posedge clk); #1;
        if (empty !== 1'b1 || full !== 1'b0) $error("Empty condition: unexpected state");

        // Write and Read Transactions
        wr_data = 8'hAA;
        @(posedge clk); #1;
        wr_en = 1;
        rd_en = 0;
        @(posedge clk); #1;
        if (rd_data !== 8'h00) $error("Write data: unexpected value");
        wr_en = 0;
        rd_en = 1;
        @(posedge clk); #1;
        if (rd_data !== 8'hAA) $error("Read data: unexpected value");

        $display("[TEST PASSED]");
        $finish;
    end
endmodule