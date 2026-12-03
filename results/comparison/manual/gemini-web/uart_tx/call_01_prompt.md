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
- Testbench `reg` signals to drive DUT inputs: clk, rst_n, tx_start, tx_data [7:0]
- Testbench `wire` signals to monitor DUT outputs: tx_active, tx_serial, tx_done

### RTL Verification Prioritization for Module: uart_tx
Overall Criticality Score: 10.0/10.0

**High-Priority Verification Objectives:**
1. [FSM - Priority 3.0] FSM State Register (state)
   Description: Verify complete state transitions and deadlock freedom. States: STATE_IDLE, STATE_START, STATE_DATA, STATE_STOP, STATE_CLEAN
   Key SVA checks to include:
     - Assert valid state encoding: state is always within defined states
     - Assert expected state transition sequences according to control inputs
     - Assert recovery from illegal states back to initial state
2. [RESET - Priority 2.5] Reset Signal (rst_n)
   Description: Verify deterministic state initialization under ACTIVE-LOW (assert 0) reset.
   Key SVA checks to include:
     - Check output and state register values immediately following rst_n assert
     - Ensure no spurious transitions occur during reset assertion
3. [HANDSHAKE - Priority 2.5] Control Handshakes (tx_start, tx_done)
   Description: Verify protocol compliance and signal handshaking.
   Key SVA checks to include:
     - Assert handshake response within maximum expected latency cycles
     - Assert signals deassert cleanly after transaction completion
4. [COUNTER - Priority 2.0] Counter Register (clk_count)
   Description: Verify monotonic up-counting, roll-over, and bounds preservation.
   Key SVA checks to include:
     - Assert clk_count increments/decrements by exactly 1 on active clock when enabled
     - Assert wrap-around behavior at maximum/minimum terminal boundary
5. [COUNTER - Priority 2.0] Counter Register (bit_index)
   Description: Verify monotonic up-counting, roll-over, and bounds preservation.
   Key SVA checks to include:
     - Assert bit_index increments/decrements by exactly 1 on active clock when enabled
     - Assert wrap-around behavior at maximum/minimum terminal boundary

**Testbench Stimulus Guidelines:**
- Apply rst_n for at least 2-3 clock cycles at simulation start.
- Stimulate key transitions for FSM state 'state' step-by-step; advance simulation time with delays (#40; or @(posedge clk)) so timer counters reach transition thresholds.
- Wait sufficient clock cycles for counter clk_count to advance and trigger transitions.
- Wait sufficient clock cycles for counter bit_index to advance and trigger transitions.
- Inject backpressure, staggered requests, and back-to-back transactions.
- Keep the testbench compact (under 75 lines) and avoid redundant repetitive toggle loops.

### RTL Source Code:
```verilog
// UART Transmitter (8 data bits, 1 stop bit, optional parity)
module uart_tx #(
    parameter CLKS_PER_BIT = 16
)(
    input  wire       clk,
    input  wire       rst_n,
    input  wire       tx_start,
    input  wire [7:0] tx_data,
    output reg        tx_active,
    output reg        tx_serial,
    output reg        tx_done
);

    localparam STATE_IDLE  = 3'b000;
    localparam STATE_START = 3'b001;
    localparam STATE_DATA  = 3'b010;
    localparam STATE_STOP  = 3'b011;
    localparam STATE_CLEAN = 3'b100;

    reg [2:0] state;
    reg [7:0] clk_count;
    reg [2:0] bit_index;
    reg [7:0] data_reg;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            state      <= STATE_IDLE;
            tx_serial  <= 1'b1;
            tx_done    <= 1'b0;
            tx_active  <= 1'b0;
            clk_count  <= 8'd0;
            bit_index  <= 3'd0;
            data_reg   <= 8'd0;
        end else begin
            case (state)
                STATE_IDLE: begin
                    tx_done   <= 1'b0;
                    tx_serial <= 1'b1;
                    clk_count <= 8'd0;
                    bit_index <= 3'd0;
                    if (tx_start) begin
                        tx_active <= 1'b1;
                        data_reg  <= tx_data;
                        state     <= STATE_START;
                    end else begin
                        tx_active <= 1'b0;
                    end
                end

                STATE_START: begin
                    tx_serial <= 1'b0; // Start bit = 0
                    if (clk_count < CLKS_PER_BIT - 1) begin
                        clk_count <= clk_count + 1'b1;
                    end else begin
                        clk_count <= 8'd0;
                        state     <= STATE_DATA;
                    end
                end

                STATE_DATA: begin
                    tx_serial <= data_reg[bit_index];
                    if (clk_count < CLKS_PER_BIT - 1) begin
                        clk_count <= clk_count + 1'b1;
                    end else begin
                        clk_count <= 8'd0;
                        if (bit_index < 7) begin
                            bit_index <= bit_index + 1'b1;
                        end else begin
                            bit_index <= 3'd0;
                            state     <= STATE_STOP;
                        end
                    end
                end

                STATE_STOP: begin
                    tx_serial <= 1'b1; // Stop bit = 1
                    if (clk_count < CLKS_PER_BIT - 1) begin
                        clk_count <= clk_count + 1'b1;
                    end else begin
                        tx_done   <= 1'b1;
                        clk_count <= 8'd0;
                        state     <= STATE_CLEAN;
                    end
                end

                STATE_CLEAN: begin
                    tx_active <= 1'b0;
                    tx_done   <= 1'b0;
                    state     <= STATE_IDLE;
                end

                default: state <= STATE_IDLE;
            endcase
        end
    end

endmodule

```

Ensure the testbench is concise (under 75 lines), exercises all prioritized targets above, includes clock and reset generation, verifies outputs with self-checking assertions (`if (...) $fatal(1, ...);`), reports "[TEST PASSED]", and terminates with $finish and endmodule.
