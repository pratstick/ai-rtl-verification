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
