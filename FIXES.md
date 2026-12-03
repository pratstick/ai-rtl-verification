# Fixes and changes (December 2026)

The original files are backed up in `_backup_before_fix/` on the project PC.

## Bugs that made results wrong
- **Failing tests counted as passes.** Icarus prints `$error` as `ERROR: ...` but exits with status 0. The runner only looked for `$fatal`/"assertion failed", so testbenches that reported errors were marked PASSED. Now `ERROR`, `FATAL`, `FAIL`, `mismatch` and "test failed" lines are all failures.
- **Vacuous testbenches passed.** A testbench with no checks, or one that never instantiated the DUT, could pass. Both are rejected before simulation now.
- **The prompt told the model to add a clock and reset to every design,** including the purely combinational ALU. Clock and reset now appear only when the DUT has them.
- **Repair success was 100% when nothing needed repair.** It's now shown as n/a.
- **The dashboard's `max_retries: 0` became 2** (`int(x or 2)`).

## Pipeline robustness (from real-model runs on the GTX 1650)
- **Testbench skeleton.** The pipeline generates declarations, the DUT instance, the DUT's own constants (opcodes, state names), clock and reset itself. The model writes only the stimulus and check statements, which are spliced in. This removed every port, width and declaration error.
- **Post-processing of model output:** strips any rewritten copy of the DUT, C-style `0xFF` and invalid `3'b003` literals, copied line-number prefixes, nested `initial begin`, `always` blocks, declarations, and assignments to DUT outputs or the clock.
- **Truncation is detected**, not hidden behind the skeleton's `endmodule`, and gets its own diagnostic.
- **Repair prompts quote the offending source lines** and are capped in length. The console shows the real compiler error.
- **Greedy first attempt** (reproducible Pass@1); repairs sample at temperature 0.3.

## Speed and local running
- **Ollama backend rewritten:** chat API, 8192-token context (the default dropped the RTL from long repair prompts), temperature/top-p/num_predict passed through, 10-minute timeout instead of 60 s, streaming with early stop once the code block closes, and clear "run `ollama pull ...`" errors. HF ids map to Ollama tags. On the GTX 1650 it's about 10x faster than Transformers fp16.
- **HF backend:** stops at `endmodule`/closing fence, repetition penalty 1.15 → 1.05 (the old value damaged code), float16 by default, works without `accelerate`, clear errors for missing weights and for `.bin` weights on torch < 2.6.
- **Dashboard server is multi-threaded,** so a long generation no longer freezes status and download polling. "Local LLM" falls back to Ollama when HF weights aren't on disk.
- **Model downloader** fetches every weight shard (VeriGen has two), writes `.part` files and renames them on completion, and only marks a model downloaded when real weights are present.

## New features
- **Toggle coverage** of the DUT, measured from a VCD dump. It works with Icarus on Windows and Linux and is reported per run and in the benchmark. `--coverage-target` adds one coverage-closure iteration.
- **Verilator simulation** (`--simulator verilator`) as well as linting.
- **CLI options:** `--backend ollama`, `--max-new-tokens`, `--temperature`, `--simulator`, `--coverage-target`, `--ollama-url`, `--report`.
- **Benchmark JSON report** per design (pass, iterations, time, coverage, number of checks, last error), with the final testbenches saved next to it.

## Tests
- 37 pipeline tests (up from 26). New tests run the whole loop against a fake local Ollama server using realistic small-model mistakes. `tests/run_all_tests.py` discovers tests automatically and uses pytest.
- A test no longer writes a `models/test--traversal` fixture into the real models folder.
