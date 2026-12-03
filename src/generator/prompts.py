"""Prompt engineering templates for RTL verification and feedback-guided repair."""

import re
from typing import Optional
from ..analyzer.prioritizer import VerificationSpec
from ..analyzer.rtl_parser import RTLParser


SYSTEM_PROMPT = """You are an expert RTL verification engineer. You write compact, self-checking
Verilog/SystemVerilog testbenches that compile and run on Icarus Verilog (iverilog -g2012).

Rules:
1. Output exactly ONE module named `tb_<dut_name>` (use `module`/`endmodule`, never `program`).
   Never re-write or re-declare the DUT module itself; it is compiled separately.
2. Instantiate the DUT once, named `dut`, connecting every port by name.
3. Drive DUT inputs from `reg`/`logic` variables; connect DUT outputs to `wire`/`logic`.
   Never assign to a DUT output from the testbench.
4. Only create a clock or reset if the DUT has those ports. A purely combinational DUT
   gets NO clock and NO reset: apply inputs, wait `#10;`, then check outputs.
5. Use one `initial` block for stimulus and checks. Advance time with `#` delays or
   `@(posedge clk);` / `repeat (N) @(posedge clk);`.
6. Check results with immediate checks: `if (out !== expected) $error("...");`
   Do not use `property`, `assert property`, `$monitor`, classes, or randomize().
7. Write numbers in Verilog form: 8'hFF, 4'b0101, 8'd200. Never C-style 0xFF.
8. You are given a ready-made skeleton. Reply with ONLY the statements that replace its TODO
   line (no module, no declarations, no `initial begin`), at most 40 lines, in one
   ```systemverilog block and nothing else.
9. Use only the signal and constant names declared in the skeleton. Never assign to a DUT
   output, the clock, or declare new variables."""


def _header_parameters(rtl_code: str) -> list:
    """Return [(name, default)] for parameters declared in the module header #( ... )."""
    clean = RTLParser().clean_comments(rtl_code)
    m = re.search(r"\bmodule\s+[A-Za-z_]\w*\s*#\s*\(", clean)
    if not m:
        return []
    i, depth = m.end() - 1, 0
    for j in range(i, len(clean)):
        if clean[j] == "(":
            depth += 1
        elif clean[j] == ")":
            depth -= 1
            if depth == 0:
                region = clean[i + 1:j]
                break
    else:
        return []
    return [
        (pm.group(1), pm.group(2).strip())
        for pm in re.finditer(r"\bparameter\s+(?:\w+\s+)?(?:\[[^\]]+\]\s*)?([A-Za-z_]\w*)\s*=\s*([^,]+)", region)
    ]


def _body_localparams(rtl_code: str, exclude: set) -> list:
    """Return [(name, value)] for localparams declared inside the DUT body.

    Models keep using the DUT's opcode/state names (OP_ADD, S_IDLE) in the
    testbench, where they are undeclared.  Copying them in makes that correct.
    """
    clean = RTLParser().clean_comments(rtl_code)
    out = []
    for m in re.finditer(r"\blocalparam\b([^;]*);", clean):
        decl = re.sub(r"^\s*(?:integer|int|logic|reg|bit)?\s*(?:signed\s*)?(?:\[[^\]]*\]\s*)?", "", m.group(1))
        depth, part, parts = 0, "", []
        for ch in decl:
            if ch in "({[":
                depth += 1
            elif ch in ")}]":
                depth -= 1
            if ch == "," and depth == 0:
                parts.append(part); part = ""
            else:
                part += ch
        parts.append(part)
        for item in parts:
            km = re.match(r"\s*([A-Za-z_]\w*)\s*=\s*(.+?)\s*$", item, re.S)
            if km and km.group(1) not in exclude:
                out.append((km.group(1), " ".join(km.group(2).split())))
    return out


TODO_MARKER = "        // TODO: stimulus and self-checks go here"


def build_testbench_skeleton(rtl_code: str) -> str:
    """Deterministic, compile-ready testbench frame: declarations, DUT instance, clock, reset.

    Small local models make most of their mistakes here (wrong widths, invented
    clock ports on combinational logic, misspelt port names).  Giving them a
    correct frame lets the model spend its tokens on stimulus and checks.
    """
    mod = RTLParser().parse(rtl_code)
    params = _header_parameters(rtl_code)
    lines = ["`timescale 1ns/1ps", f"module tb_{mod.name};"]
    for name, value in params:
        lines.append(f"    localparam {name} = {value};")
    body_consts = _body_localparams(rtl_code, {n for n, _ in params} | {p.name for p in mod.ports})
    if body_consts:
        lines.append("    // Constants copied from the DUT so checks can use their names")
        for name, value in body_consts:
            lines.append(f"    localparam {name} = {value};")
    for port in mod.ports:
        width = f" [{port.width}]" if port.is_vector else ""
        kind = "reg " if port.direction == "input" else "wire"
        lines.append(f"    {kind}{width} {port.name};")
    lines.append("")
    param_map = ""
    if params:
        param_map = " #(" + ", ".join(f".{n}({n})" for n, _ in params) + ")"
    conns = ",\n".join(f"        .{p.name}({p.name})" for p in mod.ports)
    lines.append(f"    {mod.name}{param_map} dut (\n{conns}\n    );")
    lines.append("")
    if mod.clk_signal:
        lines.append(f"    always #5 {mod.clk_signal} = ~{mod.clk_signal};")
        lines.append("")
    lines.append("    initial begin")
    inits = []
    for port in mod.ports:
        if port.direction != "input":
            continue
        if port.name == mod.clk_signal:
            inits.append(f"        {port.name} = 1'b0;")
        elif port.name == mod.rst_signal:
            inits.append(f"        {port.name} = 1'b{0 if mod.rst_active_low else 1};  // assert reset")
        else:
            inits.append(f"        {port.name} = 0;")
    lines.extend(inits)
    if mod.rst_signal and mod.clk_signal:
        lines.append(f"        repeat (3) @(posedge {mod.clk_signal});")
        lines.append(f"        {mod.rst_signal} = 1'b{1 if mod.rst_active_low else 0};  // release reset")
        lines.append(f"        @(posedge {mod.clk_signal});")
    elif mod.rst_signal:
        lines.append("        #20;")
        lines.append(f"        {mod.rst_signal} = 1'b{1 if mod.rst_active_low else 0};  // release reset")
    else:
        lines.append("        #10;")
    lines.append(TODO_MARKER)
    lines.append('        $display("[TEST PASSED]");')
    lines.append("        $finish;")
    lines.append("    end")
    lines.append("endmodule")
    return "\n".join(lines)


def build_initial_prompt(rtl_code: str, spec: VerificationSpec) -> str:
    """Builds the first-generation prompt: RTL, a correct skeleton, and prioritised targets."""
    mod_info = RTLParser().parse(rtl_code)
    if mod_info.clk_signal:
        timing = (
            f"The DUT is sequential: clock `{mod_info.clk_signal}`"
            + (f", reset `{mod_info.rst_signal}` (active-{'low' if mod_info.rst_active_low else 'high'})" if mod_info.rst_signal else ", no reset port")
            + ". Change inputs away from the active clock edge and check outputs after `@(posedge "
            + mod_info.clk_signal + "); #1;`."
        )
    else:
        timing = "The DUT is purely combinational: do NOT add a clock or reset. Apply inputs, wait #10, then check."

    in_names = [p.name for p in mod_info.ports if p.direction == "input" and p.name not in (mod_info.clk_signal, mod_info.rst_signal)]
    out_names = [p.name for p in mod_info.ports if p.direction == "output"]
    ins = ", ".join(in_names) or "none"
    out = out_names[0] if out_names else "out"
    wait = f"wait with `@(posedge {mod_info.clk_signal}); #1;` (or `repeat (N) @(posedge {mod_info.clk_signal}); #1;`)" if mod_info.clk_signal else "wait `#10;`"

    targets = []
    for t in spec.targets[:4]:
        checks = "; ".join(t.recommended_assertions[:2])
        targets.append(f"- {t.target_name}: {t.description}" + (f" Checks: {checks}." if checks else ""))
    targets_text = "\n".join(targets) if targets else "- Exercise every opcode/mode and the boundary values of each input."

    return f"""Write a self-checking testbench for the RTL module `{mod_info.name}` below.

### RTL Source Code:
```verilog
{rtl_code.strip()}
```

{timing}

### Verification targets (highest priority first):
{targets_text}

### Testbench skeleton (already correct; it will be used as-is):
```systemverilog
{build_testbench_skeleton(rtl_code)}
```

Reply with ONLY the stimulus and check statements that replace the TODO line. Each test case is: drive some of the inputs ({ins}), {wait}, then `if ({out} !== <expected>) $error("<what was tested>: got %0d", {out});` with <expected> worked out from the RTL. Cover each target above. At most 40 lines.
"""


def build_feedback_prompt(
    rtl_code: str,
    previous_code: str,
    stage: str,
    error_message: str,
    iteration: int
) -> str:
    """Builds feedback-guided repair prompt with previous code and compiler/simulator diagnostics."""
    is_truncated = stage == "GENERATION" or "truncated" in error_message.lower()
    code_block = build_testbench_skeleton(rtl_code) if (is_truncated or not previous_code.strip()) else previous_code
    # Quote the lines the diagnostic points at, instead of numbering the whole
    # listing (small models copy line-number prefixes back into their reply).
    src_lines = previous_code.splitlines()
    cited = []
    for n in sorted({int(x) for x in re.findall(r"tb\.sv:(\d+)", error_message)})[:5]:
        if 1 <= n <= len(src_lines):
            cited.append(f"line {n}: {src_lines[n - 1].strip()}")
    if cited and not is_truncated:
        error_message = error_message + "\n\nOffending lines:\n" + "\n".join(cited)
    instructions = """### Instructions for Correction:
1. Read the diagnostic and the offending lines above.
2. The skeleton parts (declarations, DUT instance, clock, reset) are generated automatically and are correct.
3. Reply with ONLY the corrected stimulus and check statements that go where the skeleton's TODO line is:
   no `module`, no declarations, no `initial begin`, at most 40 lines, in one ```systemverilog block.
4. Use Verilog numbers (8'hFF, 4'b0101), never 0xFF. Only use signals and constants declared in the skeleton.
5. If an expected value was wrong, recompute it from the RTL instead of deleting the check."""

    if len(error_message) > 1500:
        error_message = error_message[:1500] + "\n... (further diagnostics truncated)"

    return f"""The previously generated testbench failed during the **{stage}** stage in iteration {iteration}.

### Simulator Diagnostic Error:
```text
{error_message}
```

### Previous Testbench:
```systemverilog
{code_block}
```

### RTL Design Under Test:
```verilog
{rtl_code}
```

{instructions}
"""


def build_coverage_prompt(rtl_code: str, passing_code: str, coverage: dict, target: float) -> str:
    """Asks the model to extend a passing testbench to toggle signals it never exercised."""
    missing = ", ".join(coverage.get("untoggled_signals", [])[:15]) or "none listed"
    return f"""The testbench below compiles and passes, but toggle coverage of the DUT is only {coverage.get('toggle_coverage_percent', 0):.1f}% (target {target:.0f}%).
These DUT signals never toggled both 0->1 and 1->0: {missing}.

### RTL Design Under Test:
```verilog
{rtl_code.strip()}
```

### Passing testbench:
```systemverilog
{passing_code}
```

Extend the stimulus so those signals toggle (e.g. drive inputs to all-ones and back to zero, walk through every opcode/state, fill and drain).
Reply with ONLY the full list of stimulus and check statements for the TODO position (the existing ones plus new ones, with expected values derived from the RTL), at most 60 lines, in one ```systemverilog block.
"""
