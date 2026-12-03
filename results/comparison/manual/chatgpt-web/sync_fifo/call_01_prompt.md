You are an expert SystemVerilog and RTL Verification Engineer.
Your task is to generate complete, syntactically correct, self-checking SystemVerilog testbenches
and SystemVerilog Assertions (SVAs) for the provided RTL hardware module.

Follow these strict verification standards:
1. Produce a standalone, compile-ready testbench module named `tb_<module_name>`.
   Must use `module` and `endmodule` (do NOT use `program` or `endprogram`).
2. Instantiate the Device Under Test (DUT) with correct port mappings.
3. Declare every DUT input as `reg`/`logic` and every DUT output as `wire`/`logic`.
   Never drive or procedurally assign to a DUT output from the testbench.
4. For a clocked DUT, generate a clock with `always #10 clk = ~clk;` and use a SINGLE `initial`
   block for reset, stimulus, and assertions. Do not drive signals across multiple initial blocks.
5. Use `timescale 1ns/1ps` at the very beginning of the testbench.
6. Keep the testbench compact and concise (under 75 lines), include the final `endmodule`,
   and do not use `$monitor` statements.
7. Avoid repetitive or redundant stimulus loops (do NOT toggle signals back-to-back in loops).
   Advance simulation time using clock delays (e.g., `#40;` or `repeat(5) @(posedge clk);`)
   to allow FSM states and internal counters to advance naturally.
8. Check functional correctness with portable immediate assertions such as:
   `if (condition_not_met) $fatal(1, "Error description");`.
   The target simulator is Icarus Verilog, so do NOT emit `property`,
   `endproperty`, or `assert property` concurrent SVA syntax.
9. Stimulate all high-priority corner cases, FSM states, and boundary conditions.
10. Print "[TEST PASSED] All verification checks completed successfully." when all tests pass.
11. Terminate with `$finish;`.
12. Enclose the code inside ```systemverilog ... ``` markdown codeblocks. Do not include extraneous conversational text.

---

Please generate a complete, self-checking SystemVerilog testbench with assertions for the following RTL module.

### DUT Port Interface (Declare all these in the testbench):
- Testbench `reg` signals to drive DUT inputs: clk, rst_n, wr_en, wr_data [DATA_WIDTH-1:0], rd_en
- Testbench `wire` signals to monitor DUT outputs: rd_data [DATA_WIDTH-1:0], full, empty, fifo_count [$clog2(FIFO_DEPTH):0]

### RTL Verification Prioritization for Module: sync_fifo
Overall Criticality Score: 8.5/10.0

**High-Priority Verification Objectives:**
1. [RESET - Priority 2.5] Reset Signal (rst_n)
   Description: Verify deterministic state initialization under ACTIVE-LOW (assert 0) reset.
   Key SVA checks to include:
     - Check output and state register values immediately following rst_n assert
     - Ensure no spurious transitions occur during reset assertion
2. [HANDSHAKE - Priority 2.5] Control Handshakes (wr_en, rd_en)
   Description: Verify protocol compliance and signal handshaking.
   Key SVA checks to include:
     - Assert handshake response within maximum expected latency cycles
     - Assert signals deassert cleanly after transaction completion
3. [COUNTER - Priority 2.0] Counter Register (fifo_count)
   Description: Verify monotonic up_down-counting, roll-over, and bounds preservation.
   Key SVA checks to include:
     - Assert fifo_count increments/decrements by exactly 1 on active clock when enabled
     - Assert wrap-around behavior at maximum/minimum terminal boundary
4. [BOUNDARY - Priority 1.5] Boundary Conditions (full, empty)
   Description: Verify extreme operational corner cases (full, empty, overflow, carry).
   Key SVA checks to include:
     - Assert mutual exclusion (e.g., cannot be both full and empty simultaneously)
     - Assert boundary flags trigger at precise boundary values

**Testbench Stimulus Guidelines:**
- Apply rst_n for at least 2-3 clock cycles at simulation start.
- Wait sufficient clock cycles for counter fifo_count to advance and trigger transitions.
- Inject backpressure, staggered requests, and back-to-back transactions.
- Drive design to maximum capacity and minimum exhaustion states.
- Keep the testbench compact (under 75 lines) and avoid redundant repetitive toggle loops.

### RTL Source Code:
```verilog
// Synchronous FIFO with Parameterized Width and Depth
module sync_fifo #(
    parameter DATA_WIDTH = 8,
    parameter FIFO_DEPTH = 16
)(
    input  wire                  clk,
    input  wire                  rst_n,
    input  wire                  wr_en,
    input  wire [DATA_WIDTH-1:0] wr_data,
    input  wire                  rd_en,
    output reg  [DATA_WIDTH-1:0] rd_data,
    output wire                  full,
    output wire                  empty,
    output reg  [$clog2(FIFO_DEPTH):0] fifo_count
);

    localparam ADDR_WIDTH = $clog2(FIFO_DEPTH);

    reg [DATA_WIDTH-1:0] mem [0:FIFO_DEPTH-1];
    reg [ADDR_WIDTH-1:0] wr_ptr;
    reg [ADDR_WIDTH-1:0] rd_ptr;

    assign full  = (fifo_count == FIFO_DEPTH);
    assign empty = (fifo_count == 0);

    // Write operation
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            wr_ptr <= {ADDR_WIDTH{1'b0}};
        end else if (wr_en && !full) begin
            mem[wr_ptr] <= wr_data;
            wr_ptr      <= (wr_ptr == FIFO_DEPTH - 1) ? {ADDR_WIDTH{1'b0}} : wr_ptr + 1'b1;
        end
    end

    // Read operation
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            rd_ptr  <= {ADDR_WIDTH{1'b0}};
            rd_data <= {DATA_WIDTH{1'b0}};
        end else if (rd_en && !empty) begin
            rd_data <= mem[rd_ptr];
            rd_ptr  <= (rd_ptr == FIFO_DEPTH - 1) ? {ADDR_WIDTH{1'b0}} : rd_ptr + 1'b1;
        end
    end

    // Counter tracking
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            fifo_count <= 0;
        end else begin
            case ({wr_en && !full, rd_en && !empty})
                2'b10: fifo_count <= fifo_count + 1'b1; // Write only
                2'b01: fifo_count <= fifo_count - 1'b1; // Read only
                default: fifo_count <= fifo_count;     // No-op or simultaneous
            endcase
        end
    end

endmodule

```

Ensure the testbench is concise (under 75 lines), exercises all prioritized targets above, includes clock and reset generation, verifies outputs with self-checking assertions (`if (...) $fatal(1, ...);`), reports "[TEST PASSED]", and terminates with $finish and endmodule.
