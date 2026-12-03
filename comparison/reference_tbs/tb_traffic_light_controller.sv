`timescale 1ns/1ps
module tb_traffic_light_controller;
    reg clk = 0, rst_n = 0, pedestrian_req = 0, emergency_sensor = 0;
    wire [1:0] light_state; wire walk_light; wire [3:0] timer;
    reg [1:0] m_state; reg [3:0] m_timer; reg [1:0] nxt;
    integer i, errors = 0;

    traffic_light_controller dut (.clk(clk), .rst_n(rst_n), .pedestrian_req(pedestrian_req),
        .emergency_sensor(emergency_sensor), .light_state(light_state), .walk_light(walk_light), .timer(timer));
    always #5 clk = ~clk;

    initial begin
        m_state = 0; m_timer = 0;
        for (i = 0; i < 1500; i = i + 1) begin
            @(negedge clk); rst_n = 1;
            pedestrian_req = ($random % 8) == 0;
            emergency_sensor = (i > 600) && (($random % 25) == 0);
            #1;
            if (light_state !== m_state || timer !== m_timer || walk_light !== (m_state == 0 && !emergency_sensor))
                errors = errors + 1;
            nxt = m_state;
            case (m_state)
                0: if (m_timer >= 5 && !emergency_sensor) nxt = 2;
                2: if (emergency_sensor || pedestrian_req || m_timer >= 7) nxt = 1;
                1: if (m_timer >= 2) nxt = 0;
            endcase
            @(posedge clk); #1;
            if (emergency_sensor) begin m_state = 0; m_timer = 0; end
            else if (nxt != m_state) begin m_state = nxt; m_timer = 0; end
            else m_timer = m_timer + 1;
        end
        if (errors) $fatal(1, "traffic light: %0d mismatches", errors);
        $display("[TEST PASSED] All verification checks completed successfully.");
        $finish;
    end
endmodule
