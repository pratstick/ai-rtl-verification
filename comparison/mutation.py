"""Mutation testing: does a generated testbench actually catch bugs?

A testbench that compiles and prints "[TEST PASSED]" may still check nothing.
To measure checking strength we create small single-site bugs ("mutants") in
the RTL, keep only mutants that really change the design's behaviour, and count
how many of them the testbench rejects.

    mutation score = killed mutants / valid (non-equivalent) mutants

Validity is decided automatically: each candidate mutant must compile, and a
random differential simulation (original vs. mutant, same stimulus) must show
at least one output mismatch. Mutants that never differ are dropped as
(possibly) equivalent, so they cannot unfairly lower any contender's score.

Everything here is deterministic for a given RTL file, so every contender is
scored against exactly the same mutant set.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, asdict, field
from pathlib import Path
from typing import Dict, List, Optional

from src.analyzer.rtl_parser import RTLParser, ModuleInfo
from src.simulator.iverilog_runner import IverilogRunner


# (rule id, regex, replacement). Regexes are applied to one occurrence at a time.
# `(?<![<>=!])<(?![<=])` matches a lone "<" comparison but not "<=", "<<".
MUTATION_RULES = [
    ("ADD->SUB", r"(?<![+\-])\+(?![+=:])", "-"),
    ("SUB->ADD", r"(?<![\-\[:])-(?![\-=>:])(?=\s*[\w{(])", "+"),
    ("EQ->NE", r"==", "!="),
    ("NE->EQ", r"!=", "=="),
    ("LT->LE", r"(?<![<>=!])<(?![<=])", "<="),
    ("GE->GT", r">=", ">"),
    ("GT->GE", r"(?<![<>=\-])>(?![>=])", ">="),
    ("LAND->LOR", r"&&", "||"),
    ("LOR->LAND", r"\|\|", "&&"),
    ("AND->OR", r"(?<![&])&(?![&])", "|"),
    ("OR->AND", r"(?<![|])\|(?![|])", "&"),
    ("XOR->OR", r"\^", "|"),
    ("SHL->SHR", r"<<(?!<)", ">>"),
    ("SHR->SHL", r">>(?!>)", "<<"),
    ("BIT1->0", r"1'b1", "1'b0"),
    ("BIT0->1", r"1'b0", "1'b1"),
    ("NOT-DROP", r"!(?!=)(?=\s*[\w(])", ""),
    ("COND-INVERT", r"(?<![\w!~])([A-Za-z_]\w*)(?=\s*\?)", r"!\1"),
]

MAX_MUTANTS_PER_DESIGN = 12
DIFF_CYCLES = 400
DIFF_SEEDS = (1, 7, 42)


@dataclass
class Mutant:
    mutant_id: str
    rule: str
    line_no: int
    original_line: str
    mutated_line: str
    code: str


@dataclass
class MutationResult:
    module_name: str
    valid_mutants: int
    killed: int
    score: Optional[float]
    details: List[Dict] = field(default_factory=list)

    def to_dict(self) -> Dict:
        return asdict(self)


def _strip_line_comment(line: str) -> tuple[str, str]:
    idx = line.find("//")
    if idx < 0:
        return line, ""
    return line[:idx], line[idx:]


def _is_mutable_line(code_part: str) -> bool:
    s = code_part.strip()
    if not s:
        return False
    # Do not touch declarations, parameters, directives or port lists:
    # those mutants mostly fail to compile or change the interface.
    skip_prefixes = (
        "module", "endmodule", "input", "output", "inout", "parameter",
        "localparam", "reg ", "wire ", "integer", "`", ")", "(", "#(",
        "case", "endcase", "default:", "begin", "end",
    )
    if s.startswith(skip_prefixes) and not s.startswith(("end else", "default: ")):
        return False
    if "posedge" in s or "negedge" in s:
        return False
    return True


def generate_candidates(rtl_code: str) -> List[Mutant]:
    lines = rtl_code.splitlines()
    out: List[Mutant] = []
    in_block_comment = False
    for i, line in enumerate(lines):
        if "/*" in line:
            in_block_comment = True
        if in_block_comment:
            if "*/" in line:
                in_block_comment = False
            continue
        code_part, comment = _strip_line_comment(line)
        if not _is_mutable_line(code_part):
            continue
        for rule, pattern, repl in MUTATION_RULES:
            for m in re.finditer(pattern, code_part):
                mutated_code_part = code_part[: m.start()] + m.expand(repl) + code_part[m.end():]
                if mutated_code_part == code_part:
                    continue
                new_line = mutated_code_part + comment
                new_lines = list(lines)
                new_lines[i] = new_line
                mid = f"{rule}@L{i + 1}c{m.start()}"
                out.append(Mutant(mid, rule, i + 1, line.strip(), new_line.strip(),
                                  "\n".join(new_lines) + "\n"))
    return out


def _rename_module(code: str, old: str, new: str) -> str:
    return re.sub(rf"\bmodule\s+{re.escape(old)}\b", f"module {new}", code, count=1)


def build_differential_tb(info: ModuleInfo, seed: int, cycles: int = DIFF_CYCLES) -> str:
    """Random-stimulus harness that instantiates `<name>` and `<name>__mut`
    side by side and prints DIFF when any output differs."""
    name = info.name
    ins = [p for p in info.ports if p.direction == "input"]
    outs = [p for p in info.ports if p.direction == "output"]
    clk = info.clk_signal
    rst = info.rst_signal
    rst_low = info.rst_active_low

    decl = []
    for p in ins:
        decl.append(f"    reg  [63:0] {p.name};")
    for p in outs:
        decl.append(f"    wire [63:0] o_{p.name}, m_{p.name};")
    conn_o = ", ".join([f".{p.name}({p.name})" for p in ins] + [f".{p.name}(o_{p.name})" for p in outs])
    conn_m = ", ".join([f".{p.name}({p.name})" for p in ins] + [f".{p.name}(m_{p.name})" for p in outs])
    cmp_expr = " || ".join(f"(o_{p.name} !== m_{p.name})" for p in outs) or "1'b0"

    rnd = []
    for p in ins:
        if p.name in (clk, rst):
            continue
        rnd.append(f"            {p.name} = {{$random(seed), $random(seed)}};")
    rst_on = "0" if rst_low else "1"
    rst_off = "1" if rst_low else "0"

    if clk:
        body = f"""
        {clk} = 0;
        {f'{rst} = {rst_on};' if rst else ''}
{chr(10).join(r.replace('            ', '        ') for r in rnd)}
        repeat (3) begin #5 {clk} = 1; #5 {clk} = 0; end
        {f'{rst} = {rst_off};' if rst else ''}
        for (i = 0; i < {cycles}; i = i + 1) begin
{chr(10).join(rnd)}
            {f'{rst} = (($random(seed) & 255) == 0) ? {rst_on} : {rst_off};' if rst else ''}
            #1;
            if ({cmp_expr}) begin $display("DIFF at cycle %0d", i); $finish; end
            #4 {clk} = 1; #1;
            if ({cmp_expr}) begin $display("DIFF at cycle %0d", i); $finish; end
            #4 {clk} = 0;
        end"""
    else:
        body = f"""
        for (i = 0; i < {cycles}; i = i + 1) begin
{chr(10).join(rnd)}
            #5;
            if ({cmp_expr}) begin $display("DIFF at vector %0d", i); $finish; end
        end"""
    return f"""`timescale 1ns/1ps
module diff_tb;
{chr(10).join(decl)}
    integer i;
    integer seed;
    {name} u_orig ({conn_o});
    {name}__mut u_mut ({conn_m});
    initial begin
        seed = {seed};{body}
        $display("SAME");
        $finish;
    end
endmodule
"""


def _iverilog(files: Dict[str, str], timeout: int = 20) -> tuple[bool, str]:
    iverilog = shutil.which("iverilog") or IverilogRunner().iverilog_bin
    vvp = shutil.which("vvp") or IverilogRunner().vvp_bin
    if not iverilog or not vvp:
        raise RuntimeError("Icarus Verilog (iverilog/vvp) is required for mutation testing.")
    with tempfile.TemporaryDirectory() as tmp:
        paths = []
        for fname, text in files.items():
            p = Path(tmp) / fname
            p.write_text(text, encoding="utf-8")
            paths.append(str(p))
        out = str(Path(tmp) / "a.vvp")
        c = subprocess.run([iverilog, "-g2012", "-o", out] + paths, capture_output=True, text=True, timeout=timeout)
        if c.returncode != 0:
            return False, c.stderr
        try:
            r = subprocess.run([vvp, "-n", out], capture_output=True, text=True, timeout=timeout, cwd=tmp)
        except subprocess.TimeoutExpired:
            return True, "TIMEOUT"
        return True, r.stdout + r.stderr


def build_mutant_set(rtl_code: str, max_mutants: int = MAX_MUTANTS_PER_DESIGN) -> List[Mutant]:
    """Return a deterministic set of compile-valid, behaviour-changing mutants."""
    info = RTLParser().parse(rtl_code)
    candidates = generate_candidates(rtl_code)
    # Deterministic shuffle so we spread over rules and lines rather than
    # taking the first N sites of the file.
    candidates.sort(key=lambda m: hashlib.sha1(m.mutant_id.encode()).hexdigest())
    by_rule: Dict[str, List[Mutant]] = {}
    for m in candidates:
        by_rule.setdefault(m.rule, []).append(m)
    ordered: List[Mutant] = []
    while any(by_rule.values()):
        for rule in sorted(by_rule):
            if by_rule[rule]:
                ordered.append(by_rule[rule].pop(0))

    orig_renamed = rtl_code
    chosen: List[Mutant] = []
    seen_code = set()
    for m in ordered:
        if len(chosen) >= max_mutants:
            break
        if m.code in seen_code:
            continue
        seen_code.add(m.code)
        mut_renamed = _rename_module(m.code, info.name, info.name + "__mut")
        differs = False
        for seed in DIFF_SEEDS:
            ok, out = _iverilog({
                "orig.v": orig_renamed,
                "mut.v": mut_renamed,
                "diff_tb.sv": build_differential_tb(info, seed),
            })
            if not ok:
                break
            if "DIFF" in out:
                differs = True
                break
        if differs:
            chosen.append(m)
    return chosen


def load_or_build_mutants(rtl_path: Path, cache_dir: Path) -> List[Mutant]:
    rtl_code = rtl_path.read_text(encoding="utf-8")
    digest = hashlib.sha1(rtl_code.encode()).hexdigest()[:12]
    cache = cache_dir / f"{rtl_path.stem}_{digest}.json"
    if cache.exists():
        data = json.loads(cache.read_text(encoding="utf-8"))
        return [Mutant(**d) for d in data]
    mutants = build_mutant_set(rtl_code)
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps([asdict(m) for m in mutants], indent=2), encoding="utf-8")
    return mutants


def score_testbench(module_name: str, testbench: str, mutants: List[Mutant],
                    runner: Optional[IverilogRunner] = None) -> MutationResult:
    """Run the testbench against each mutant. A mutant is killed when the
    testbench fails (assertion, error, or hang) on it."""
    runner = runner or IverilogRunner(timeout=10)
    details = []
    killed = 0
    for m in mutants:
        res = runner.run_simulation(rtl_code=m.code, testbench_code=testbench)
        if res.stage == "COMPILE":
            status = "invalid"  # testbench does not compile against mutant; ignore
        elif res.success:
            status = "survived"
        else:
            status = "killed"
            killed += 1
        details.append({"mutant": m.mutant_id, "rule": m.rule, "line": m.line_no,
                        "change": f"{m.original_line}  =>  {m.mutated_line}", "status": status})
    valid = sum(1 for d in details if d["status"] != "invalid")
    return MutationResult(module_name, valid, killed, (killed / valid) if valid else None, details)
