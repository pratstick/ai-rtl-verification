# Baseline comparison: local LLM vs. ChatGPT, Claude, Gemini

This folder adds the baseline comparison planned for week 8 of the synopsis. It
runs the project's local model and standard cloud chatbots on the same RTL
benchmarks, under identical conditions, and writes a report.

All files here are new; nothing in `src/` was changed.

| File | Purpose |
|---|---|
| `contenders.yaml` | Who is compared (local Qwen, Ollama, ChatGPT, Claude, Gemini, DeepSeek, web versions). Edit model ids here. |
| `backends.py` | API clients (standard library only) and the copy-paste "manual" mode. |
| `mutation.py` | Bug-detection scoring (mutation testing). |
| `runner.py` | Runs a contender through the project's own `FeedbackLoop`. |
| `report.py` | Builds `results/comparison/COMPARISON_REPORT.md` and `comparison_report.html`. |
| `reference_tbs/` | Hand-written golden-model testbenches, used as the upper-bound row. |
| `../scripts/run_comparison.py` | Command-line entry point. |
| `../tests/test_comparison.py` | Tests for this harness. |

## What is compared, and how

Every contender gets the same system prompt and prompt (`src/generator/prompts.py`),
the same Icarus Verilog simulator and the same retry budget (default 3). When a
testbench fails to compile or run, the error goes back to the model for repair.
So the chatbots get the project's feedback loop too, and the comparison measures
the model, not the tooling.

Metrics: Pass@1, Pass@k, syntax validity (SVR), repair rate and average
iterations (the project's existing metrics), plus:

- **Bug detection (mutation score).** For each design the harness creates small
  single-line bugs (`+` to `-`, `==` to `!=`, inverted conditions, stuck bits...).
  A random differential simulation keeps only bugs that really change the outputs.
  A testbench "catches" a bug if it fails on the buggy design. This is the
  important one: a testbench can print `[TEST PASSED]` while checking nothing.
  The hand-written reference testbenches catch 60/60, so every counted bug is catchable.
- **Latency** per model call, measured on the machine that ran it.
- **Privacy / offline / cost**, from `contenders.yaml`.

## Running it (Windows, from the project folder)

Icarus Verilog (`iverilog`, `vvp`) must be on PATH, as for the rest of the project.

```powershell
# 1. Local model (offline, uses your GPU) + the two reference rows
.\.venv\Scripts\python.exe scripts\run_comparison.py --contenders local-qwen-1.5b,template-mock,reference-tb

# Same through Ollama, if you use it:  ollama pull qwen2.5-coder:1.5b
.\.venv\Scripts\python.exe scripts\run_comparison.py --contenders local-ollama
```

### Cloud chatbots with an API key

Put the key in an environment variable for the current terminal only. Never put
keys in files. Responses are cached under `results/comparison/responses/`, so
rebuilding the report does not call (or bill) the API again; use `--fresh` to re-query.

```powershell
$env:OPENAI_API_KEY = "sk-..."        # ChatGPT
$env:ANTHROPIC_API_KEY = "sk-ant-..." # Claude
$env:GEMINI_API_KEY = "..."           # Gemini (has a free tier in Google AI Studio)
.\.venv\Scripts\python.exe scripts\run_comparison.py --contenders chatgpt-api,claude-api,gemini-api
```

Model ids change often. Check them before a run and edit `contenders.yaml`.

### Chatbot websites without an API key (copy-paste)

```powershell
.\.venv\Scripts\python.exe scripts\run_comparison.py --contenders chatgpt-web
```

1. The script writes `results\comparison\manual\chatgpt-web\<design>\call_01_prompt.md` for each design.
2. Open a **new chat** for each file, paste the whole file, and send.
3. Save the full answer as `call_01_response.md` next to the prompt.
   Optionally add a first line `latency_s: 14` (seconds until the answer finished).
4. Run the same command again. Designs that fail get a `call_02_prompt.md` with
   the simulator error; repeat until nothing is waiting.

`--interactive` does the same in the terminal: it prints each prompt and you
paste the answer back, ending with a line `END`. Use `gemini-web` and
`claude-web` the same way.

### Other commands

```powershell
.\.venv\Scripts\python.exe scripts\run_comparison.py --list-contenders
.\.venv\Scripts\python.exe scripts\run_comparison.py --list-mutants      # show the bug set
.\.venv\Scripts\python.exe scripts\run_comparison.py --report-only       # rebuild report
.\.venv\Scripts\python.exe -m pytest tests\test_comparison.py -v
```

Each contender's raw results go to `results/comparison/runs/<name>.json` and its
final testbenches to `results/comparison/testbenches/<name>/`.

## Fairness notes for the report

- Use the same `--max-retries` for every contender (the default is 3).
- Local Qwen samples at temperature 0.2, so results vary a little between runs;
  report the run you used or average several.
- Web chatbots may use hidden system prompts, tools or longer context than the API;
  say which you used.
- Latency for the local model depends on the GPU (GTX 1650 here); cloud latency
  depends on load and network. Quote both with the date of the run.
