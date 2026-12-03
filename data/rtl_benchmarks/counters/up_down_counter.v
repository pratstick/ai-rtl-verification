// Parameterized Up/Down Counter with Synchronous Load, Enable, and Terminal Count
module up_down_counter #(
    parameter WIDTH = 8
)(
    input  wire             clk,
    input  wire             rst_n,
    input  wire             enable,
    input  wire             up_down, // 1: Count Up, 0: Count Down
    input  wire             load,
    input  wire [WIDTH-1:0] load_data,
    output reg  [WIDTH-1:0] count,
    output wire             terminal_count
);

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            count <= {WIDTH{1'b0}};
        end else if (load) begin
            count <= load_data;
        end else if (enable) begin
            if (up_down)
                count <= count + 1'b1;
            else
                count <= count - 1'b1;
        end
    end

    // Terminal count flag: max value when counting up, 0 when counting down
    assign terminal_count = enable && (
        (up_down && (count == {WIDTH{1'b1}})) ||
        (!up_down && (count == {WIDTH{1'b0}}))
    );

endmodule
