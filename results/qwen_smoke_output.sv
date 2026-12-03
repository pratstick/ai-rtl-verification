```verilog
// Define the ALU module
module alu (
    input  wire [7:0] a, b,
    input  wire [3:0] opcode,
    output reg  [7:0] out,
    output wire       zero
);

// Implement the ALU logic
always @(posedge clk or negedge rst) begin
    if (~rst) begin
        out <= 8'b0;
        zero <= 1'b1; // Initialize zero to 1 (true)
    end else begin
        case (opcode)
            4'b0000: out