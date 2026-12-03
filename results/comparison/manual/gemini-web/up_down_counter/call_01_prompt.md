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
- Testbench `reg` signals to drive DUT inputs: clk, rst_n, enable, up_down, load, load_data [WIDTH-1:0]
- Testbench `wire` signals to monitor DUT outputs: count [WIDTH-1:0], terminal_count

### RTL Verification Prioritization for Module: up_down_counter
Overall Criticality Score: 8.5/10.0

**High-Priority Verification Objectives:**
1. [RESET - Priority 2.5] Reset Signal (rst_n)
   Description: Verify deterministic state initialization under ACTIVE-LOW (assert 0) reset.
   Key SVA checks to include:
     - Check output and state register values immediately following rst_n assert
     - Ensure no spurious transitions occur during reset assertion
2. [HANDSHAKE - Priority 2.5] Control Handshakes (enable)
   Description: Verify protocol compliance and signal handshaking.
   Key SVA checks to include:
     - Assert handshake response within maximum expected latency cycles
     - Assert signals deassert cleanly after transaction completion
3. [COUNTER - Priority 2.0] Counter Register (count)
   Description: Verify monotonic up_down-counting, roll-over, and bounds preservation.
   Key SVA checks to include:
     - Assert count increments/decrements by exactly 1 on active clock when enabled
     - Assert wrap-around behavior at maximum/minimum terminal boundary
4. [BOUNDARY - Priority 1.5] Boundary Conditions (terminal_count)
   Description: Verify extreme operational corner cases (full, empty, overflow, carry).
   Key SVA checks to include:
     - Assert mutual exclusion (e.g., cannot be both full and empty simultaneously)
     - Assert boundary flags trigger at precise boundary values

**Testbench Stimulus Guidelines:**
- Apply rst_n for at least 2-3 clock cycles at simulation start.
- Wait sufficient clock cycles for counter count to advance and trigger transitions.
- Inject backpressure, staggered requests, and back-to-back transactions.
- Drive design to maximum capacity and minimum exhaustion states.
- Keep the testbench compact (under 75 lines) and avoid redundant repetitive toggle loops.

### RTL Source Code:
```verilog
// Parameterized Up/Down Counter with Synchronous Load, Enable, and Terminal Count
module up_down_counter #(
    parameter WIDTH = 8
)(
    input  wire             clk,
    input  wire             rst_n,
    input  wire             enable,
    input  wire             up_down, // 1: Count Up, 0: Count Down
    input  wire             load,
    input  wire [WIDTH-1:0] load_data,
    output reg  [WIDTH-1:0] count,
    output wire             terminal_count
);

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            count <= {WIDTH{1'b0}};
        end else if (load) begin
            count <= load_data;
        end else if (enable) begin
            if (up_down)
                count <= count + 1'b1;
            else
                count <= count - 1'b1;
        end
    end

    // Terminal count flag: max value when counting up, 0 when counting down
    assign terminal_count = enable && (
        (up_down && (count == {WIDTH{1'b1}})) ||
        (!up_down && (count == {WIDTH{1'b0}}))
    );

endmodule

```

Ensure the testbench is concise (under 75 lines), exercises all prioritized targets above, includes clock and reset generation, verifies outputs with self-checking assertions (`if (...) $fatal(1, ...);`), reports "[TEST PASSED]", and terminates with $finish and endmodule.
