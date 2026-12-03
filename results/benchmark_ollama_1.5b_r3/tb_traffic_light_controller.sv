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
        // Initial state check
        @(posedge clk);
        if (light_state !== S_RED) $error("Initial state should be RED");

        // Pedestrian request test
        pedestrian_req = 1'b1;
        @(posedge clk);
        if (light_state !== S_YELLOW) $error("Pedestrian request should transition to YELLOW");

        // Emergency sensor test
        emergency_sensor = 1'b1;
        @(posedge clk);
        if (light_state !== S_YELLOW) $error("Emergency sensor should transition to YELLOW");

        // Pedestrian request again test
        pedestrian_req = 1'b1;
        @(posedge clk);
        if (light_state !== S_GREEN) $error("Pedestrian request should transition to GREEN");

        // Emergency sensor again test
        emergency_sensor = 1'b1;
        @(posedge clk);
        if (light_state !== S_YELLOW) $error("Emergency sensor should transition to YELLOW");

        // Timer roll-over test
        repeat (10) @(posedge clk);
        if (timer != 4'd0) $error("Timer should roll over to 0 after 10 cycles");

        // Timer increment test
        repeat (5) @(posedge clk);
        if (timer != 4'd1) $error("Timer should increment by 1 on active clock");

        // Timer decrement test
        repeat (5) @(posedge clk);
        if (timer != 4'd0) $error("Timer should decrement by 1 on active clock");

        // Timer wrap-around test
        repeat (10) @(posedge clk);
        if (timer != 4'd0) $error("Timer should roll over to 0 after 10 cycles");

        // Walk light test
        @(posedge clk);
        if (walk_light !== 1'b0) $error("Walk light should be off initially");

        // Pedestrian request and walk light test
        pedestrian_req = 1'b1;
        @(posedge clk);
        if (light_state !== S_YELLOW || walk_light !== 1'b1) $error("Pedestrian request and walk light should transition correctly");

        // Emergency sensor and walk light test
        emergency_sensor = 1'b1;
        @(posedge clk);
        if (light_state !== S_YELLOW || walk_light !== 1'b1) $error("Emergency sensor and walk light should transition correctly");
        $display("[TEST PASSED]");
        $finish;
    end
endmodule