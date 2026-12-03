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
- Testbench `reg` signals to drive DUT inputs: clk, rst_n, data_in
- Testbench `wire` signals to monitor DUT outputs: seq_detected, state [1:0]

### RTL Verification Prioritization for Module: sequence_detector_1011
Overall Criticality Score: 5.5/10.0

**High-Priority Verification Objectives:**
1. [FSM - Priority 3.0] FSM State Register (state)
   Description: Verify complete state transitions and deadlock freedom. States: S0, S1, S2, S3
   Key SVA checks to include:
     - Assert valid state encoding: state is always within defined states
     - Assert expected state transition sequences according to control inputs
     - Assert recovery from illegal states back to initial state
2. [RESET - Priority 2.5] Reset Signal (rst_n)
   Description: Verify deterministic state initialization under ACTIVE-LOW (assert 0) reset.
   Key SVA checks to include:
     - Check output and state register values immediately following rst_n assert
     - Ensure no spurious transitions occur during reset assertion

**Testbench Stimulus Guidelines:**
- Apply rst_n for at least 2-3 clock cycles at simulation start.
- Stimulate key transitions for FSM state 'state' step-by-step; advance simulation time with delays (#40; or @(posedge clk)) so timer counters reach transition thresholds.
- Keep the testbench compact (under 75 lines) and avoid redundant repetitive toggle loops.

### RTL Source Code:
```verilog
// Sequence Detector 1011 (Overlapping, Mealy Machine)
module sequence_detector_1011 (
    input  wire clk,
    input  wire rst_n,
    input  wire data_in,
    output reg  seq_detected,
    output reg  [1:0] state
);

    localparam S0 = 2'b00; // Reset / initial state
    localparam S1 = 2'b01; // Got '1'
    localparam S2 = 2'b10; // Got '10'
    localparam S3 = 2'b11; // Got '101'

    reg [1:0] next_state;

    // State register
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n)
            state <= S0;
        else
            state <= next_state;
    end

    // Next-state & output logic (Mealy)
    always @(*) begin
        seq_detected = 1'b0;
        next_state   = state;
        case (state)
            S0: begin
                next_state = data_in ? S1 : S0;
            end
            S1: begin
                next_state = data_in ? S1 : S2;
            end
            S2: begin
                next_state = data_in ? S3 : S0;
            end
            S3: begin
                if (data_in) begin
                    seq_detected = 1'b1; // Detected 1011!
                    next_state   = S1;   // Overlap: final '1' can be start of next '1011'
                end else begin
                    next_state   = S2;   // Got '1010', suffix '10' moves to S2
                end
            end
            default: next_state = S0;
        endcase
    end

endmodule

```

Ensure the testbench is concise (under 75 lines), exercises all prioritized targets above, includes clock and reset generation, verifies outputs with self-checking assertions (`if (...) $fatal(1, ...);`), reports "[TEST PASSED]", and terminates with $finish and endmodule.
