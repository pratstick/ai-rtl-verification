"""Test real neural inference using local Qwen2.5-Coder-1.5B weights on GPU."""

import argparse
import time
from pathlib import Path
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

parser = argparse.ArgumentParser(description="Run a real local Qwen inference smoke test.")
parser.add_argument("--model-path", default="models/Qwen--Qwen2.5-Coder-1.5B-Instruct")
parser.add_argument("--max-new-tokens", type=int, default=128)
parser.add_argument("--output", type=Path, help="Optional file for generated output.")
args = parser.parse_args()

model_path = args.model_path

if not torch.cuda.is_available():
    raise SystemExit("CUDA GPU is required for this float16 smoke test. Install a CUDA-enabled PyTorch build.")

print("1. Loading Tokenizer...")
tokenizer = AutoTokenizer.from_pretrained(model_path)

print("2. Loading Model into GPU VRAM (float16)...")
model = AutoModelForCausalLM.from_pretrained(
    model_path,
    torch_dtype=torch.float16,
    device_map="cuda",
    use_safetensors=True
)
print(f"Model loaded successfully on device: {model.device}")

prompt = """Write a complete, self-checking SystemVerilog testbench module `tb_alu` for an 8-bit ALU module:
module alu (
    input  wire [7:0] a, b,
    input  wire [3:0] opcode,
    output reg  [7:0] out,
    output wire       zero
);
Apply stimulus for addition and subtraction, check outputs, and print '[TEST PASSED]'.
"""

messages = [
    {"role": "system", "content": "You are a professional ASIC / RTL verification engineer. Return only Verilog/SystemVerilog code inside markdown code blocks."},
    {"role": "user", "content": prompt}
]

formatted_prompt = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
inputs = tokenizer(formatted_prompt, return_tensors="pt").to(model.device)

print("\n3. Running Neural Inference on GPU (GTX 1650)...")
t0 = time.time()
with torch.no_grad():
    outputs = model.generate(
        **inputs,
        max_new_tokens=args.max_new_tokens,
        temperature=0.2,
        do_sample=True,
        pad_token_id=tokenizer.eos_token_id
    )
elapsed = time.time() - t0

new_tokens = outputs[0][inputs.input_ids.shape[1]:]
generated_code = tokenizer.decode(new_tokens, skip_special_tokens=True)

print(f"\n[DONE] Generated {len(new_tokens)} tokens in {elapsed:.2f} seconds ({len(new_tokens)/elapsed:.1f} tokens/sec)!")
print("\n=== GENERATED SYSTEMVERILOG OUTPUT ===")
print(generated_code)

if args.output:
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(generated_code, encoding="utf-8")
    print(f"\nSaved generated output to: {args.output}")
