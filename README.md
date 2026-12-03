# AI-Assisted RTL Verification Using Local LLMs

An offline RTL-verification prototype that parses Verilog/SystemVerilog, generates a testbench with a local LLM, compiles it with Icarus Verilog, and sends diagnostics back to the model for repair.

Generated testbenches are drafts. Review them before using them for hardware sign-off.

## Features

- RTL inspection for ports, clocks, resets, FSMs, counters, handshake signals, and boundary flags.
- Priority-guided testbench and assertion prompts.
- Local Hugging Face, Ollama, and deterministic mock backends.
- Icarus Verilog compile/runtime diagnostics and feedback repair.
- Benchmark metrics: Pass@1, Pass@k, syntax validity, repair rate, and iterations.
- Local browser dashboard plus CLI tools.

## Repository layout

    configs/                  Runtime and model settings
    data/rtl_benchmarks/      Example Verilog RTL
    data/processed/           Fine-tuning JSONL data
    models/                   Local model weights
    results/                  Generated testbenches and output
    scripts/                  CLI, dashboard, setup, and smoke tests
    src/analyzer/             RTL parsing and prioritization
    src/generator/            LLM backends, prompts, and extraction
    src/simulator/            Icarus and Verilator integration
    src/feedback/             Diagnostics and repair loop
    src/evaluation/           Benchmark metrics
    tests/                    Regression tests

## Requirements

- Windows, Linux, or WSL.
- Python 3.11 recommended.
- Icarus Verilog: both iverilog and vvp on PATH.
- For local inference: NVIDIA GPU and CUDA-enabled PyTorch.

The included Qwen/Qwen2.5-Coder-1.5B-Instruct model is the default real-model choice. When models/Qwen--Qwen2.5-Coder-1.5B-Instruct exists, the app automatically uses it without a download.

A 4 GB GTX 1650 can run this model in float16, but generation is modest in speed and context capacity. Use 4-bit loading only when compatible bitsandbytes support is installed.

## Setup

Create a Python environment:

    py -3.11 -m venv .venv
    .\.venv\Scripts\Activate.ps1
    python -m ensurepip --upgrade
    python -m pip install --upgrade pip
    python -m pip install -r requirements.txt

Install a CUDA PyTorch build from the [official PyTorch installer](https://pytorch.org/get-started/locally/), then verify it:

    .\.venv\Scripts\python.exe -c "import torch; print(torch.__version__); print(torch.cuda.is_available()); print(torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'No CUDA GPU')"

For requested 4-bit loading, install a platform-compatible bitsandbytes build. If it is unavailable, the model loader reports that fact and uses float16 instead.

### Icarus on Windows

Run the repository helper:

    powershell -ExecutionPolicy Bypass -File scripts\setup_simulators.ps1

Or install Icarus through MSYS2 and add its ucrt64\bin directory to PATH. Confirm both executables:

    iverilog -V
    vvp -V

## Quick start

Run the deterministic pipeline without a neural model:

    .\.venv\Scripts\python.exe scripts\run_verification.py --rtl data\rtl_benchmarks\arithmetic\alu.v --backend mock

Run the local Qwen model:

    .\.venv\Scripts\python.exe scripts\run_verification.py --rtl data\rtl_benchmarks\arithmetic\alu.v --backend hf --model-id Qwen/Qwen2.5-Coder-1.5B-Instruct --quantization none --max-retries 1

Results are written to results/tb_<module>.sv unless overridden:

    .\.venv\Scripts\python.exe scripts\run_verification.py --rtl path\to\design.v --backend hf --output-tb results\my_testbench.sv

## Fastest local setup: Ollama

Ollama runs a 4-bit GGUF build of the same Qwen2.5-Coder model through llama.cpp. On a 4 GB GTX 1650 it is several times faster than Transformers float16 and needs no PyTorch or CUDA setup.

    winget install Ollama.Ollama
    ollama pull qwen2.5-coder:1.5b
    .\.venv\Scripts\python.exe scripts\run_verification.py --rtl data\rtl_benchmarks\arithmetic\alu.v --backend ollama
    .\.venv\Scripts\python.exe scripts\run_benchmark.py --backend ollama --max-retries 3

On a GTX 1650, Ollama measured 76-90 tokens/s versus about 8 tokens/s for Transformers float16 (this card's fp16 throughput is several times lower than its fp32). `qwen2.5-coder:3b` (about 1.9 GB) also fits in 4 GB and writes noticeably better testbenches.

The Hugging Face id `Qwen/Qwen2.5-Coder-1.5B-Instruct` is mapped to the Ollama tag automatically, so `--model-id` works for both backends. In the dashboard, "Local LLM" uses Ollama automatically when the Hugging Face weights are not on disk.

## How a run works

1. The RTL parser finds ports, clock, reset polarity, FSMs, counters and handshakes.
2. A deterministic, compile-ready testbench skeleton is built: declarations, DUT instance, the DUT's own constants (opcodes, state names), and clock and reset only when the DUT has them. The model writes only the stimulus and check statements, which are spliced into the skeleton. A 1.5B model can no longer break declarations, invent clocks for combinational logic, or misspell ports, and replies are a third as long.
3. Output post-processing strips Markdown, normalises `timescale`, rewrites C-style `0xFF` literals, and removes any re-definition of the DUT the model wrote. Generation stops as soon as the code block closes.
4. Pre-simulation checks reject truncated output, testbenches that never instantiate the DUT, and testbenches with no self-checks.
5. Icarus (or Verilator with `--simulator verilator`) compiles and runs it. `$error`, `ERROR:`, `FAIL` and `mismatch` lines count as failures even though Icarus exits with status 0.
6. Failures are diagnosed and fed back for repair. The first attempt is greedy (reproducible Pass@1); repairs sample at temperature 0.3.
7. Toggle coverage of the DUT is measured from a VCD dump and reported per run. `--coverage-target 80` spends one extra iteration asking the model to exercise untoggled signals and keeps the better passing testbench.

## Dashboard

Start the local dashboard (one-click on Windows):

    start_ui.bat

Or via command line:

    .\.venv\Scripts\python.exe scripts\run_ui.py

Open [http://localhost:8000](http://localhost:8000). It supports RTL analysis, benchmarks, model status, mock feedback demonstrations, and local-model generation.

## Real-model smoke test

Validate tokenizer loading, GPU model loading, and real generation before a full run:

    .\.venv\Scripts\python.exe scripts\test_inference.py --max-new-tokens 128 --output results\qwen_smoke_output.sv

The command reports the model device, speed, and generated output. This verifies inference plumbing, not functional correctness of the output.

## Benchmarks and tests

Each benchmark run writes a per-design JSON report to results/benchmark_<backend>.json (pass, iterations, time, toggle coverage).

Run the benchmark plumbing check:

    .\.venv\Scripts\python.exe scripts\run_benchmark.py --backend mock --max-retries 1

The mock backend deliberately starts with one repairable error. Its metrics prove feedback-loop plumbing, not real-model quality.

Run regression tests:

    .\.venv\Scripts\python.exe tests\run_all_tests.py

Or:

    .\.venv\Scripts\python.exe -m pytest tests -v

## CLI reference

| Option | Purpose |
| --- | --- |
| --rtl PATH | Required .v or .sv design file. |
| --backend mock\|hf\|ollama | Generation backend. |
| --model-id ID | Hugging Face model ID or local directory. |
| --quantization 4bit\|8bit\|none | HF loading mode (default none; float16 is fastest for 1.5B). |
| --max-retries N | Repair attempts after initial generation. |
| --simulator iverilog\|verilator | Simulator for compile/run (Verilator 5 needs --binary support). |
| --coverage-target PCT | Extra coverage-closure iteration when toggle coverage is below PCT. |
| --max-new-tokens N | Generation limit (default 1024; generation stops early at `endmodule`). |
| --ollama-url URL | Ollama server (default http://127.0.0.1:11434). |
| --output-tb PATH | Output path for final testbench. |

## Fine-tuning

Prepare the supplied data and validate QLoRA setup:

    .\.venv\Scripts\python.exe scripts\prepare_dataset.py
    .\.venv\Scripts\python.exe src\training\finetune_lora.py --train-file data\processed\train.jsonl --dry-run

Full training needs additional VRAM and compatible PEFT/bitsandbytes dependencies. Run dry mode first.

## Troubleshooting

| Symptom | Resolution |
| --- | --- |
| Icarus binaries not found | Install Icarus; place iverilog and vvp on PATH. |
| CUDA GPU is required | Install CUDA-enabled PyTorch and rerun the GPU check. |
| BitsAndBytes is not installed | Install it or use --quantization none. |
| GPU out of memory | Use supported 4-bit loading, reduce generated tokens, close GPU applications, or select a smaller model. |
| Model tries to download | Use the local Qwen ID with its models directory present, or pass a local --model-id path. |
| Weak testbench checks | Improve prompts and add design-specific assertions; always review generated code. |

## Validation status

Measured on the project PC (GTX 1650 4 GB, Icarus 13, Ollama 0.40, 3 repair iterations, 6 bundled designs), December 2026:

| Model (Ollama) | Designs verified | Syntax validity | Speed | Benchmark time |
| --- | --- | --- | --- | --- |
| qwen2.5-coder:1.5b | 2/6 (alu, sync_fifo) | 33% | 76-90 tok/s | 284 s |
| qwen2.5-coder:3b | 1/6 (sync_fifo) | 33% | fast, fully on GPU | 383 s |
| qwen2.5-coder:7b | 0/6 | 50% | 7.7 tok/s (58% on CPU) | 1875 s |
| Before the fixes (HF 1.5B, alu only) | 0/1 | 0% | ~8 tok/s | 381 s for one design |

After the fixes, the remaining failures are almost all runtime failures: the testbench compiles and runs, but the model expected the wrong value or checked on the wrong clock cycle. Models this small cannot reliably derive cycle-accurate expectations for FSMs, counters and UARTs. Passing testbenches are often thin (1-4 checks), so the benchmark reports the number of checks and the toggle coverage next to every pass. Generated testbenches are drafts; review them before relying on them.

## License

Released under the MIT License. See LICENSE.
