# Demo script (about 8 minutes)

Everything runs on this laptop: no internet, no cloud API. Every number on screen
comes from a real run. Replays are labelled "Replayed saved run" with the time
and model of the original run.

## The day before

1. Open a terminal in `H:\Major project` and make sure Ollama is running (the
   Ollama tray icon, or `ollama serve`).
2. Seed the replay cache with real runs of every benchmark (about 5 to 10 minutes):

   ```
   .venv\Scripts\python.exe scripts\prepare_demo.py --attempts 3
   ```

   The last lines list which designs verified. Use one of those for the live
   run in step 5 (in our runs: `alu`, `sync_fifo` or `sequence_detector_1011`).
3. Run the tests once: `.venv\Scripts\python.exe tests\run_all_tests.py` (49 pass).

## On the day

1. **Start.** Double-click `start_ui.bat`. The browser opens at
   http://127.0.0.1:8000. The status bar at the bottom turns green for
   Icarus Verilog and for Ollama once the model is loaded on the GPU (a few
   seconds). Pick light or dark mode with the button at the top right.

2. **The input.** Click `alu.v` in the left panel. The right panel shows the
   static analysis: ports, clock and reset detection, and the verification
   priority the prompt is built from.

3. **Baseline.** Choose *Template baseline* and press *Run verification*. A
   rule-based testbench passes in well under a second. Say: it compiles, but it
   only checks for X values, which is why we need a model that understands the design.

4. **The feedback loop.** Choose *Repair-loop demo* and run. Iteration 1 fails
   to compile on purpose; the *Iterations* tab shows the real Icarus error, the
   diagnosis, and iteration 2 passing after the error was fed back. This is the
   core idea of the project, shown in about one second.

5. **The local LLM, live.** Choose *Local LLM*, untick *Replay saved run*, pick
   a design that verified in step 2 and run. Qwen2.5-Coder 1.5B writes the
   testbench through Ollama on the GTX 1650 (about 80 tokens per second, 10 to 40
   seconds per design), Icarus compiles and simulates it, and failures go back to
   the model. The banner says "Live run with ...". Open the *Testbench* tab to
   show the generated code and its self-checks.

6. **Instant replay.** Tick *Replay saved run* and run another design. The
   recorded result of the best real run appears at once, labelled as a replay
   with its date and model. Use this whenever time is short or a live run fails;
   say clearly that it is a recorded run.

7. **Coverage.** The result header shows toggle coverage, measured from the VCD
   of the DUT (Icarus has no built-in coverage, so the project computes it).

8. **Comparison with ChatGPT and others.** Open
   `results\comparison\comparison_report.html`. It compares the local model
   with cloud chatbots on the same prompts, simulator and retry budget, including
   bug detection by mutation testing, latency, privacy and cost.

## If something goes wrong

| Symptom | Fix |
|---|---|
| Status bar says "Ollama starting…" for more than a minute | Start Ollama from the Start menu, then reload the page. |
| A live run fails | That is a real result: show the error and the repair attempts, then tick *Replay saved run*. |
| Port 8000 is busy | Close the other dashboard window, then run `start_ui.bat` again. |
| "Icarus Verilog not found" | `start_ui.bat` adds `C:\msys64\ucrt64\bin` to PATH; run it from the project folder. |

## What to say about results

The 1.5B model verifies 1 to 2 of the 6 benchmarks per run end to end without
help. The remaining failures are wrong expected values or check timing, not
tool errors: every testbench it produces compiles after at most a few repairs.
This is the honest baseline that fine-tuning (future work) should raise.
