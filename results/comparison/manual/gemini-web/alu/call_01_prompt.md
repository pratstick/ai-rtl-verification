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
- Testbench `reg` signals to drive DUT inputs: a [7:0], b [7:0], opcode [3:0]
- Testbench `wire` signals to monitor DUT outputs: out [7:0], zero, carry, negative, overflow

### RTL Verification Prioritization for Module: alu
Overall Criticality Score: 1.5/10.0

**High-Priority Verification Objectives:**
1. [BOUNDARY - Priority 1.5] Boundary Conditions (zero, carry, overflow)
   Description: Verify extreme operational corner cases (full, empty, overflow, carry).
   Key SVA checks to include:
     - Assert mutual exclusion (e.g., cannot be both full and empty simultaneously)
     - Assert boundary flags trigger at precise boundary values

**Testbench Stimulus Guidelines:**
- Drive design to maximum capacity and minimum exhaustion states.
- Keep the testbench compact (under 75 lines) and avoid redundant repetitive toggle loops.

### RTL Source Code:
```verilog
// 8-bit Arithmetic Logic Unit (ALU)
// Supports arithmetic, logical, and shift operations with condition flags
module alu (
    input  wire [7:0] a,
    input  wire [7:0] b,
    input  wire [3:0] opcode,
    output reg  [7:0] out,
    output wire       zero,
    output reg        carry,
    output wire       negative,
    output reg        overflow
);

    localparam OP_ADD = 4'b0000;
    localparam OP_SUB = 4'b0001;
    localparam OP_AND = 4'b0010;
    localparam OP_OR  = 4'b0011;
    localparam OP_XOR = 4'b0100;
    localparam OP_NOT = 4'b0101;
    localparam OP_SHL = 4'b0110;
    localparam OP_SHR = 4'b0111;

    reg [8:0] sum_temp;

    always @(*) begin
        carry = 1'b0;
        overflow = 1'b0;
        case (opcode)
            OP_ADD: begin
                sum_temp = {1'b0, a} + {1'b0, b};
                out = sum_temp[7:0];
                carry = sum_temp[8];
                overflow = (a[7] == b[7]) && (out[7] != a[7]);
            end
            OP_SUB: begin
                sum_temp = {1'b0, a} - {1'b0, b};
                out = sum_temp[7:0];
                carry = sum_temp[8];
                overflow = (a[7] != b[7]) && (out[7] != a[7]);
            end
            OP_AND: out = a & b;
            OP_OR:  out = a | b;
            OP_XOR: out = a ^ b;
            OP_NOT: out = ~a;
            OP_SHL: begin
                out = a << b[2:0];
                carry = (b[2:0] > 0) ? a[8 - b[2:0]] : 1'b0;
            end
            OP_SHR: begin
                out = a >> b[2:0];
                carry = (b[2:0] > 0) ? a[b[2:0] - 1] : 1'b0;
            end
            default: out = 8'h00;
        endcase
    end

    assign zero = (out == 8'h00);
    assign negative = out[7];

endmodule

```

Ensure the testbench is concise (under 75 lines), exercises all prioritized targets above, includes clock and reset generation, verifies outputs with self-checking assertions (`if (...) $fatal(1, ...);`), reports "[TEST PASSED]", and terminates with $finish and endmodule.
