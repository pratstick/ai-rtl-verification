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
