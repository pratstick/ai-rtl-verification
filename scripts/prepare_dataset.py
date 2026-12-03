"""Prepares instruction-tuning datasets from the curated benchmarks."""

from __future__ import annotations
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.training.dataset_builder import DatasetBuilder


def main():
    builder = DatasetBuilder()
    samples = []

    bench_dir = PROJECT_ROOT / "data" / "rtl_benchmarks"

    # ALU
    alu_rtl = (bench_dir / "arithmetic" / "alu.v").read_text(encoding="utf-8")
    alu_tb = """`timescale 1ns/1ps
module tb_alu;
    reg [7:0] a, b;
    reg [3:0] opcode;
    wire [7:0] out;
    wire zero, carry, negative, overflow;

    alu dut (.a(a), .b(b), .opcode(opcode), .out(out), .zero(zero), .carry(carry), .negative(negative), .overflow(overflow));

    initial begin
        a = 8'd10; b = 8'd20; opcode = 4'b0000; #10;
        if (out !== 8'd30) $fatal(1, "ADD failed");
        a = 8'd15; b = 8'd15; opcode = 4'b0001; #10;
        if (out !== 8'd0 || zero !== 1'b1) $fatal(1, "ZERO flag failed");
        $display("[TEST PASSED] ALU verified.");
        $finish;
    end
endmodule"""
    samples.append(builder.create_generation_sample(alu_rtl, alu_tb))

    # Traffic Light Controller
    fsm_rtl = (bench_dir / "fsm" / "traffic_light_controller.v").read_text(encoding="utf-8")
    fsm_tb = """`timescale 1ns/1ps
module tb_traffic_light_controller;
    reg clk, rst_n, pedestrian_req, emergency_sensor;
    wire [1:0] light_state;
    wire walk_light;
    wire [3:0] timer;

    traffic_light_controller dut (.clk(clk), .rst_n(rst_n), .pedestrian_req(pedestrian_req), .emergency_sensor(emergency_sensor), .light_state(light_state), .walk_light(walk_light), .timer(timer));

    always #5 clk = ~clk;

    initial begin
        clk = 0; rst_n = 0; pedestrian_req = 0; emergency_sensor = 0; #20;
        rst_n = 1;
        if (light_state !== 2'b00) $fatal(1, "Reset state incorrect");
        #120;
        emergency_sensor = 1; #20;
        if (light_state !== 2'b00) $fatal(1, "Emergency did not force RED");
        emergency_sensor = 0; #50;
        $display("[TEST PASSED] Traffic light FSM verified.");
        $finish;
    end
endmodule"""
    samples.append(builder.create_generation_sample(fsm_rtl, fsm_tb))

    # Synchronous FIFO
    fifo_rtl = (bench_dir / "storage" / "sync_fifo.v").read_text(encoding="utf-8")
    fifo_tb = """`timescale 1ns/1ps
module tb_sync_fifo;
    reg clk, rst_n, wr_en, rd_en;
    reg [7:0] wr_data;
    wire [7:0] rd_data;
    wire full, empty;
    wire [4:0] fifo_count;

    sync_fifo #(.DATA_WIDTH(8), .FIFO_DEPTH(16)) dut (.clk(clk), .rst_n(rst_n), .wr_en(wr_en), .wr_data(wr_data), .rd_en(rd_en), .rd_data(rd_data), .full(full), .empty(empty), .fifo_count(fifo_count));

    always #5 clk = ~clk;

    initial begin
        clk = 0; rst_n = 0; wr_en = 0; rd_en = 0; wr_data = 0; #20;
        rst_n = 1;
        if (!empty || full) $fatal(1, "Initial empty/full flags incorrect");
        @(posedge clk); wr_en = 1; wr_data = 8'hAA;
        @(posedge clk); wr_en = 0;
        @(posedge clk); rd_en = 1;
        @(posedge clk);
        if (rd_data !== 8'hAA) $fatal(1, "Read data mismatch");
        rd_en = 0; #20;
        $display("[TEST PASSED] Sync FIFO verified.");
        $finish;
    end
endmodule"""
    samples.append(builder.create_generation_sample(fifo_rtl, fifo_tb))

    # Add feedback repair training pair
    buggy_alu_tb = alu_tb.replace("wire zero, carry", "wire carry")
    error_msg = "error: zero is not a valid l-value in tb_alu."
    samples.append(builder.create_feedback_sample(
        rtl_code=alu_rtl,
        buggy_code=buggy_alu_tb,
        fixed_code=alu_tb,
        stage="COMPILE",
        error_message=error_msg,
        iteration=1
    ))

    # Export datasets
    train_out = PROJECT_ROOT / "data" / "processed" / "train.jsonl"
    val_out = PROJECT_ROOT / "data" / "processed" / "val.jsonl"

    builder.export_jsonl(samples[:3], train_out)
    builder.export_jsonl(samples[3:], val_out)
    print("Dataset preparation complete!")


if __name__ == "__main__":
    main()
