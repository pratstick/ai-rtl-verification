`timescale 1ns/1ps
module tb_traffic_light_controller;
    reg clk;
    reg rst_n;
    reg pedestrian_req;
    reg emergency_sensor;
    wire [1:0] light_state;
    wire walk_light;
    wire [3:0] timer;

    traffic_light_controller dut (
        .clk(clk), .rst_n(rst_n),
        .pedestrian_req(pedestrian_req),
        .emergency_sensor(emergency_sensor),
        .light_state(light_state),
        .walk_light(walk_light),
        .timer(timer)
    );

    always #5 clk = ~clk;

    initial begin
        clk = 0; rst_n = 0;
        pedestrian_req = 0; emergency_sensor = 0;
        #20;
        rst_n = 1;

        // Verify reset behavior (RED light)
        if (light_state !== 2'b00) $fatal(1, "Reset state incorrect");

        // Advance clock until GREEN
        #80;
        pedestrian_req = 1;
        #40;
        pedestrian_req = 0;

        // Emergency override test
        #30;
        emergency_sensor = 1;
        #20;
        if (light_state !== 2'b00) $fatal(1, "Emergency did not force RED");
        emergency_sensor = 0;
        #50;

        $display("[TEST PASSED] Traffic light FSM verification passed.");
        $finish;
    end
endmodule