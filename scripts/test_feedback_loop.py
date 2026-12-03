import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.generator.model_loader import get_model_backend
from src.simulator.iverilog_runner import IverilogRunner
from src.feedback.feedback_loop import FeedbackLoop

# Sample 8-bit ALU RTL
alu_rtl = """module alu (
    input  wire [7:0] a,
    input  wire [7:0] b,
    input  wire [3:0] opcode,
    output reg  [7:0] out,
    output wire       zero
);
    assign zero = (out == 8'b0);

    always @(*) begin
        case (opcode)
            4'b0000: out = a + b;
            4'b0001: out = a - b;
            4'b0010: out = a & b;
            4'b0011: out = a | b;
            4'b0100: out = a ^ b;
            default: out = 8'b0;
        endcase
    end
endmodule
"""

print("[1] Initializing HFLocalBackend (Qwen2.5-Coder-1.5B-Instruct on GTX 1650)...")
backend = get_model_backend(backend_type="real", model_id="Qwen/Qwen2.5-Coder-1.5B-Instruct")

print("[2] Initializing Icarus Verilog runner...")
sim = IverilogRunner()
print(f"Simulator available: {sim.is_available()} ({sim.iverilog_bin})")

print("[3] Running closed-loop verification...")
t0 = time.time()
loop = FeedbackLoop(model_backend=backend, simulator_runner=sim, max_retries=1)
outcome = loop.run(alu_rtl)
elapsed = time.time() - t0

print("\n" + "="*50)
print(f"Outcome: {'PASSED' if outcome.success else 'FAILED'}")
print(f"Total iterations: {outcome.total_iterations}")
print(f"Total time: {elapsed:.2f}s")
for h in outcome.history:
    print(f" - Iteration {h.iteration}: Stage={h.stage}, Success={h.success}, Gen Time={h.gen_duration:.2f}s, Sim Time={h.sim_duration:.2f}s")
    if h.error_message:
        print(f"   Error: {h.error_message[:200]}...")
print("="*50)
