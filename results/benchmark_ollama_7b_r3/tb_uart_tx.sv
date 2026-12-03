// State transition check
        tx_start = 1;
        tx_data = 8'h55;
        @(posedge clk);
        if (state !== STATE_START) $error("Did not enter START state");
        repeat (CLKS_PER_BIT) @(posedge clk);
        if (state !== STATE_DATA) $error("Did not enter DATA state");
        repeat (8 * CLKS_PER_BIT) @(posedge clk);
        if (state !== STATE_STOP) $error("Did not enter STOP state");
        repeat (CLKS_PER_BIT) @(posedge clk);
        if (state !== STATE_CLEAN) $error("Did not enter CLEAN state");

        // Control handshake check
        tx_start = 0;
        @(posedge clk);
        if (tx_active !== 1'b0) $error("TX active should be deasserted after done");
        if (tx_serial !== 1'b1) $error("TX serial should be high after done");
        if (tx_done !== 1'b1) $error("TX done should be asserted");

        // Counter check
        tx_start = 1;
        tx_data = 8'hAA;
        @(posedge clk);
        repeat (CLKS_PER_BIT + 1) @(posedge clk);
        if (clk_count !== 1) $error("Clock count should be 1 after one bit time");
        repeat (8 * CLKS_PER_BIT) @(posedge clk);
        if (clk_count !== 8) $error("Clock count should be 8 after data bits");
        repeat (CLKS_PER_BIT + 1) @(posedge clk);
        if (clk_count !== 9) $error("Clock count should be 9 after stop bit");

        // Coverage
        tx_start = 1;
        tx_data = 8'h00;
        @(posedge clk);
        repeat (CLKS_PER_BIT * 10) @(posedge clk);
        if (tx_active !== 1'b0 || tx_serial !== 1'b1 || tx_done !== 1'b1) $error("Coverage: TX active, serial, and done not as expected");
        $display("[TEST PASSED]");
        $finish;
    end
endmodule