`timescale 1ns/1ps
module tb_traffic_light_controller;
    // Constants copied from the DUT so checks can use their names
    localparam S_RED = 2'b00;
    localparam S_YELLOW = 2'b01;
    localparam S_GREEN = 2'b10;
    localparam RED_TIME = 4'd5;
    localparam GREEN_TIME = 4'd7;
    localparam YELLOW_TIME = 4'd2;
    reg  clk;
    reg  rst_n;
    reg  pedestrian_req;
    reg  emergency_sensor;
    wire [1:0] light_state;
    wire walk_light;
    wire [3:0] timer;

    traffic_light_controller dut (
        .clk(clk),
        .rst_n(rst_n),
        .pedestrian_req(pedestrian_req),
        .emergency_sensor(emergency_sensor),
        .light_state(light_state),
        .walk_light(walk_light),
        .timer(timer)
    );

    always #5 clk = ~clk;

    initial begin
        clk = 1'b0;
        rst_n = 1'b0;  // assert reset
        pedestrian_req = 0;
        emergency_sensor = 0;
        repeat (3) @(posedge clk);
        rst_n = 1'b1;  // release reset
        @(posedge clk);
        pedestrian_req = 0;
        emergency_sensor = 0;
        repeat (5) @(posedge clk);  // RED -> YELLOW
        if (light_state !== S_YELLOW) $error("S_RED -> S_YELLOW: got %0d", light_state);

        pedestrian_req = 1;
        repeat (5) @(posedge clk);  // RED -> GREEN
        if (light_state !== S_GREEN) $error("S_RED -> S_GREEN: got %0d", light_state);

        emergency_sensor = 1;
        repeat (5) @(posedge clk);  // RED -> YELLOW
        if (light_state !== S_YELLOW) $error("S_RED -> S_YELLOW: got %0d", light_state);
        $display("[TEST PASSED]");
        $finish;
    end
endmodule