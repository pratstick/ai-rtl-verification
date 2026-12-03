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
- Testbench `reg` signals to drive DUT inputs: clk, rst_n, pedestrian_req, emergency_sensor
- Testbench `wire` signals to monitor DUT outputs: light_state [1:0], walk_light, timer [3:0]

### RTL Verification Prioritization for Module: traffic_light_controller
Overall Criticality Score: 10.0/10.0

**High-Priority Verification Objectives:**
1. [FSM - Priority 3.0] FSM State Register (current_state)
   Description: Verify complete state transitions and deadlock freedom. States: S_RED, S_YELLOW, S_GREEN
   Key SVA checks to include:
     - Assert valid state encoding: state is always within defined states
     - Assert expected state transition sequences according to control inputs
     - Assert recovery from illegal states back to initial state
2. [RESET - Priority 2.5] Reset Signal (rst_n)
   Description: Verify deterministic state initialization under ACTIVE-LOW (assert 0) reset.
   Key SVA checks to include:
     - Check output and state register values immediately following rst_n assert
     - Ensure no spurious transitions occur during reset assertion
3. [HANDSHAKE - Priority 2.5] Control Handshakes (pedestrian_req, emergency_sensor)
   Description: Verify protocol compliance and signal handshaking.
   Key SVA checks to include:
     - Assert handshake response within maximum expected latency cycles
     - Assert signals deassert cleanly after transaction completion
4. [COUNTER - Priority 2.0] Counter Register (timer)
   Description: Verify monotonic up-counting, roll-over, and bounds preservation.
   Key SVA checks to include:
     - Assert timer increments/decrements by exactly 1 on active clock when enabled
     - Assert wrap-around behavior at maximum/minimum terminal boundary

**Testbench Stimulus Guidelines:**
- Apply rst_n for at least 2-3 clock cycles at simulation start.
- Stimulate key transitions for FSM state 'current_state' step-by-step; advance simulation time with delays (#40; or @(posedge clk)) so timer counters reach transition thresholds.
- Wait sufficient clock cycles for counter timer to advance and trigger transitions.
- Inject backpressure, staggered requests, and back-to-back transactions.
- Keep the testbench compact (under 75 lines) and avoid redundant repetitive toggle loops.

### RTL Source Code:
```verilog
// Traffic Light Controller FSM with Pedestrian Crossing and Emergency Override
module traffic_light_controller (
    input  wire       clk,
    input  wire       rst_n,
    input  wire       pedestrian_req,
    input  wire       emergency_sensor,
    output reg  [1:0] light_state, // 2'b00: RED, 2'b01: YELLOW, 2'b10: GREEN
    output reg        walk_light,
    output reg  [3:0] timer
);

    // State encoding
    localparam S_RED    = 2'b00;
    localparam S_YELLOW = 2'b01;
    localparam S_GREEN  = 2'b10;

    localparam RED_TIME    = 4'd5;
    localparam GREEN_TIME  = 4'd7;
    localparam YELLOW_TIME = 4'd2;

    reg [1:0] current_state, next_state;

    // Sequential state register and timer
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            current_state <= S_RED;
            timer         <= 4'd0;
        end else if (emergency_sensor) begin
            current_state <= S_RED;
            timer         <= 4'd0;
        end else begin
            if (current_state != next_state) begin
                current_state <= next_state;
                timer         <= 4'd0;
            end else begin
                timer         <= timer + 1'b1;
            end
        end
    end

    // Next-state logic
    always @(*) begin
        next_state = current_state;
        case (current_state)
            S_RED: begin
                if (timer >= RED_TIME && !emergency_sensor)
                    next_state = S_GREEN;
            end
            S_GREEN: begin
                if (emergency_sensor)
                    next_state = S_YELLOW;
                else if (pedestrian_req || (timer >= GREEN_TIME))
                    next_state = S_YELLOW;
            end
            S_YELLOW: begin
                if (timer >= YELLOW_TIME)
                    next_state = S_RED;
            end
            default: next_state = S_RED;
        endcase
    end

    // Output logic
    always @(*) begin
        light_state = current_state;
        walk_light  = (current_state == S_RED && !emergency_sensor);
    end

endmodule

```

Ensure the testbench is concise (under 75 lines), exercises all prioritized targets above, includes clock and reset generation, verifies outputs with self-checking assertions (`if (...) $fatal(1, ...);`), reports "[TEST PASSED]", and terminates with $finish and endmodule.
