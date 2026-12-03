"""Multi-backend LLM loader supporting Pretrained Verilog models, Transformers, Ollama, and Mock mode."""

from __future__ import annotations
import re
import importlib.util
from abc import ABC, abstractmethod
from typing import Optional, Dict, Any


class BaseLLMBackend(ABC):
    """Abstract interface for local code LLM backends."""

    @abstractmethod
    def generate(self, prompt: str, system_prompt: Optional[str] = None) -> str:
        """Generates a text completion given prompt and system instructions."""
        pass


_LOADED_MODELS: Dict[str, Any] = {}
_LOADED_TOKENIZERS: Dict[str, Any] = {}


class HFLocalBackend(BaseLLMBackend):
    """Local HuggingFace Transformers backend with GPU acceleration and model caching."""

    def __init__(
        self,
        model_id: str = "Qwen/Qwen2.5-Coder-1.5B-Instruct",
        quantization: str = "none",
        device: str = "auto",
        max_new_tokens: int = 1024,
        temperature: float = 0.0,
        repetition_penalty: float = 1.05,
        top_p: float = 0.95
    ):
        self.model_id = model_id
        self.quantization = quantization
        self.max_new_tokens = max_new_tokens
        self.temperature = temperature
        self.repetition_penalty = repetition_penalty
        self.top_p = top_p
        self._model = None
        self._tokenizer = None
        self.device = device
        self._calls = 0

    def _resolve_model_path(self) -> str:
        from pathlib import Path
        # Check if model_id is a direct folder path
        if Path(self.model_id).exists() and (Path(self.model_id) / "config.json").exists():
            return str(Path(self.model_id).resolve())

        # Check in project models/ directory
        project_root = Path(__file__).resolve().parent.parent.parent
        cand1 = project_root / "models" / self.model_id.replace("/", "--")
        if cand1.exists() and (cand1 / "config.json").exists():
            return str(cand1.resolve())

        cand2 = project_root / "models" / self.model_id
        if cand2.exists() and (cand2 / "config.json").exists():
            return str(cand2.resolve())

        return self.model_id

    def _lazy_load(self):
        if self._model is not None:
            return

        resolved_path = self._resolve_model_path()
        if resolved_path in _LOADED_MODELS and resolved_path in _LOADED_TOKENIZERS:
            self._model = _LOADED_MODELS[resolved_path]
            self._tokenizer = _LOADED_TOKENIZERS[resolved_path]
            return

        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        print(f"Loading local open-source model from: {resolved_path}...")
        self._tokenizer = AutoTokenizer.from_pretrained(
            resolved_path,
            trust_remote_code=True
        )

        quant_kwargs = {}
        if self.quantization == "4bit":
            if importlib.util.find_spec("bitsandbytes") is not None:
                from transformers import BitsAndBytesConfig
                quant_kwargs["quantization_config"] = BitsAndBytesConfig(
                    load_in_4bit=True,
                    bnb_4bit_compute_dtype=torch.float16,
                    bnb_4bit_quant_type="nf4"
                )
            else:
                print("BitsAndBytes is not installed; using float16 instead of requested 4-bit loading.")
        elif self.quantization == "8bit":
            if importlib.util.find_spec("bitsandbytes") is not None:
                from transformers import BitsAndBytesConfig
                quant_kwargs["quantization_config"] = BitsAndBytesConfig(
                    load_in_8bit=True
                )
            else:
                print("BitsAndBytes is not installed; using float16 instead of requested 8-bit loading.")

        target_device = "cuda" if torch.cuda.is_available() else "cpu"
        if self.device != "auto":
            target_device = self.device

        # Force safetensors loader to bypass torch.load CVE-2025-32434
        # restriction on torch < 2.6.  All project models ship as .safetensors.
        from pathlib import Path as _P
        has_safetensors = any(_P(resolved_path).glob("*.safetensors")) if _P(resolved_path).is_dir() else False

        if _P(resolved_path).is_dir() and not has_safetensors and not any(_P(resolved_path).glob("*.bin")):
            raise RuntimeError(
                f"No model weights found in {resolved_path}. Download them first "
                f"(dashboard Models tab, or: huggingface-cli download {self.model_id} --local-dir {resolved_path}), "
                "or use the Ollama backend."
            )
        if not has_safetensors and _P(resolved_path).is_dir():
            from packaging.version import Version
            if Version(torch.__version__.split("+")[0]) < Version("2.6"):
                raise RuntimeError(
                    f"{resolved_path} only has .bin weights, which transformers refuses to load with "
                    f"torch {torch.__version__} (CVE-2025-32434). Upgrade to torch>=2.6 or use a safetensors model."
                )

        has_accelerate = importlib.util.find_spec("accelerate") is not None
        if quant_kwargs and not has_accelerate:
            print("accelerate is not installed; quantized loading needs it, using float16 instead.")
            quant_kwargs = {}
        load_kwargs = dict(trust_remote_code=True, use_safetensors=has_safetensors, **quant_kwargs)
        dtype = torch.float16 if target_device.startswith("cuda") else torch.float32
        if has_accelerate:
            load_kwargs["device_map"] = target_device
        self._model = AutoModelForCausalLM.from_pretrained(resolved_path, dtype=dtype, **load_kwargs) \
            if _transformers_version() >= (4, 56) else \
            AutoModelForCausalLM.from_pretrained(resolved_path, torch_dtype=dtype, **load_kwargs)
        if not has_accelerate:
            self._model.to(target_device)
        self._model.eval()

        _LOADED_MODELS[resolved_path] = self._model
        _LOADED_TOKENIZERS[resolved_path] = self._tokenizer

    def generate(self, prompt: str, system_prompt: Optional[str] = None) -> str:
        self._lazy_load()
        import torch

        full_prompt = prompt
        if system_prompt:
            # Check if tokenizer supports chat templates
            if hasattr(self._tokenizer, "apply_chat_template") and self._tokenizer.chat_template:
                messages = [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": prompt}
                ]
                full_prompt = self._tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
            else:
                # Completion-only models (e.g. VeriGen/CodeGen) have no chat
                # template: end the prompt with an open code fence so the model
                # continues with code instead of prose.
                full_prompt = f"/* {system_prompt} */\n\n{prompt}\n```systemverilog\n"

        input_device = next(self._model.parameters()).device
        inputs = self._tokenizer(full_prompt, return_tensors="pt").to(input_device)
        # First attempt is greedy (deterministic, reproducible Pass@1); repair
        # attempts sample a little so the model can escape its earlier mistake.
        temperature = self.temperature if self._calls == 0 else max(self.temperature, 0.3)
        self._calls += 1
        gen_kwargs = {
            "max_new_tokens": self.max_new_tokens,
            "repetition_penalty": self.repetition_penalty,
            "pad_token_id": self._tokenizer.pad_token_id or self._tokenizer.eos_token_id,
            "stopping_criteria": _endmodule_stopping_criteria(self._tokenizer, inputs["input_ids"].shape[1]),
        }
        if temperature > 0:
            gen_kwargs.update(do_sample=True, temperature=temperature, top_p=self.top_p)
        else:
            gen_kwargs["do_sample"] = False

        with torch.inference_mode():
            outputs = self._model.generate(
                **inputs,
                **gen_kwargs
            )

        gen_tokens = outputs[0][inputs["input_ids"].shape[1]:]
        return self._tokenizer.decode(gen_tokens, skip_special_tokens=True)


def _reply_complete(text: str) -> bool:
    """True once a reply holds a finished testbench or a closed code block."""
    tb = re.search(r"\bmodule\s+(?:tb_\w+|\w+_tb)\b", text)
    if tb and re.search(r"\bendmodule\b", text[tb.end():]):
        return True
    return text.count("```") >= 2


def _transformers_version() -> tuple:
    import transformers
    try:
        return tuple(int(x) for x in transformers.__version__.split(".")[:2])
    except ValueError:
        return (4, 0)


def _endmodule_stopping_criteria(tokenizer, prompt_len: int):
    """Stop generation once a testbench module has been closed.

    Without this the model keeps writing explanations or extra modules until
    max_new_tokens, which on a 4 GB GPU is most of the runtime.
    """
    from transformers import StoppingCriteria, StoppingCriteriaList

    class _StopAfterTestbench(StoppingCriteria):
        def __init__(self):
            self.checked = 0

        def __call__(self, input_ids, scores, **kwargs):
            n = input_ids.shape[1] - prompt_len
            if n - self.checked < 8:
                return False
            self.checked = n
            text = tokenizer.decode(input_ids[0][prompt_len:], skip_special_tokens=True)
            return _reply_complete(text)

    return StoppingCriteriaList([_StopAfterTestbench()])


# Hugging Face IDs mapped to their Ollama library tags, so the same --model-id works for both.
OLLAMA_TAGS = {
    "qwen/qwen2.5-coder-1.5b-instruct": "qwen2.5-coder:1.5b",
    "qwen/qwen2.5-coder-3b-instruct": "qwen2.5-coder:3b",
    "qwen/qwen2.5-coder-7b-instruct": "qwen2.5-coder:7b",
}


class OllamaBackend(BaseLLMBackend):
    """Local Ollama REST API backend (llama.cpp, quantised GGUF; fast on 4 GB GPUs and CPUs)."""

    def __init__(
        self,
        model_name: str = "qwen2.5-coder:1.5b",
        base_url: str = "http://localhost:11434",
        max_new_tokens: int = 1024,
        temperature: float = 0.0,
        top_p: float = 0.95,
        repetition_penalty: float = 1.05,
        num_ctx: int = 8192,
        timeout: int = 600,
    ):
        self.model_name = OLLAMA_TAGS.get(model_name.lower(), model_name)
        self.base_url = base_url.rstrip("/")
        self.max_new_tokens = max_new_tokens
        self.temperature = temperature
        self.top_p = top_p
        self.repetition_penalty = repetition_penalty
        # Ollama's default context (2048 tokens on many versions) silently drops
        # the start of long repair prompts, i.e. the RTL itself.
        self.num_ctx = num_ctx
        self.timeout = timeout
        self._calls = 0

    def _post(self, path: str, payload: dict, timeout: int):
        import json
        import urllib.request
        req = urllib.request.Request(
            f"{self.base_url}{path}",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def is_available(self) -> bool:
        import json
        import urllib.request
        try:
            with urllib.request.urlopen(f"{self.base_url}/api/tags", timeout=3) as resp:
                tags = json.loads(resp.read().decode("utf-8"))
        except Exception:
            return False
        names = {m.get("name", "") for m in tags.get("models", [])}
        return self.model_name in names or f"{self.model_name}:latest" in names

    def generate(self, prompt: str, system_prompt: Optional[str] = None) -> str:
        import urllib.error
        temperature = self.temperature if self._calls == 0 else max(self.temperature, 0.3)
        self._calls += 1
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})
        payload = {
            "model": self.model_name,
            "messages": messages,
            "stream": False,
            "keep_alive": "30m",
            "options": {
                "temperature": temperature,
                "top_p": self.top_p,
                "repeat_penalty": self.repetition_penalty,
                "num_predict": self.max_new_tokens,
                "num_ctx": self.num_ctx,
                "seed": 42,
            },
        }
        payload["stream"] = True
        try:
            return self._stream_chat(payload)
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")
            if e.code == 404:
                raise RuntimeError(
                    f"Ollama model '{self.model_name}' is not installed. Run: ollama pull {self.model_name}"
                ) from e
            raise RuntimeError(f"Ollama request failed ({e.code}): {body}") from e
        except Exception as e:
            raise RuntimeError(
                f"Ollama request failed: {e}. Start it with 'ollama serve' (or the Ollama app) "
                f"and pull the model with 'ollama pull {self.model_name}'."
            ) from e

    def _stream_chat(self, payload: dict) -> str:
        """Stream tokens and hang up as soon as the reply is complete.

        Small models often keep writing explanations after the code block;
        closing the connection stops Ollama generating them.
        """
        import json
        import urllib.request
        req = urllib.request.Request(
            f"{self.base_url}/api/chat",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        text = ""
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            for raw in resp:
                if not raw.strip():
                    continue
                chunk = json.loads(raw.decode("utf-8"))
                if chunk.get("error"):
                    raise RuntimeError(chunk["error"])
                text += chunk.get("message", {}).get("content", "")
                if chunk.get("done") or _reply_complete(text):
                    break
        return text


class MockBackend(BaseLLMBackend):
    """Deterministic, template-driven mock generator for offline verification and testing.

    Can simulate initial syntax/logic bugs on iteration 1 and resolve them on feedback.
    """

    def __init__(self, simulate_repair_on_feedback: bool = False):
        self.simulate_repair = simulate_repair_on_feedback

    def generate(self, prompt: str, system_prompt: Optional[str] = None) -> str:
        is_feedback = "The previously generated testbench failed" in prompt

        # In feedback prompts the previous testbench appears before the RTL, so
        # parsing the first `module` token can accidentally target `tb_<dut>`.
        # Prefer the labelled RTL source block for a stable DUT identity.
        rtl_code = self._extract_rtl_source(prompt)
        if rtl_code:
            from ..analyzer.rtl_parser import RTLParser
            mod_name = RTLParser().parse(rtl_code).name
        else:
            mod_match = re.search(r"module\s+([A-Za-z_][A-Za-z0-9_]*)", prompt)
            mod_name = mod_match.group(1) if mod_match else "dut"

        # If feedback iteration, always return the clean working version
        if is_feedback or not self.simulate_repair:
            return self._generate_clean_testbench(mod_name, prompt)
        else:
            # Generate testbench with an authentic verification bug to demonstrate feedback loop
            return self._generate_buggy_testbench(mod_name, prompt)

    @staticmethod
    def _extract_rtl_source(prompt: str) -> str:
        """Return the labelled DUT source block from an initial or feedback prompt."""
        match = re.search(
            r"### (?:RTL Source Code|RTL Design Under Test):\s*```verilog\s*([\s\S]*?)```",
            prompt,
            flags=re.IGNORECASE,
        )
        return match.group(1).strip() if match else ""

    def _generate_clean_testbench(self, mod_name: str, prompt: str) -> str:
        """Returns syntactically valid and passing testbench for known benchmarks."""
        if mod_name == "alu":
            return """```systemverilog
`timescale 1ns/1ps
module tb_alu;
    reg [7:0] a, b;
    reg [3:0] opcode;
    wire [7:0] out;
    wire zero, carry, negative, overflow;

    alu dut (
        .a(a), .b(b), .opcode(opcode),
        .out(out), .zero(zero), .carry(carry),
        .negative(negative), .overflow(overflow)
    );

    initial begin
        $dumpfile("alu.vcd");
        $dumpvars(0, tb_alu);

        // Test 1: ADD
        a = 8'd10; b = 8'd20; opcode = 4'b0000; #10;
        if (out !== 8'd30 || zero !== 1'b0) $fatal(1, "ADD failed");

        // Test 2: SUB
        a = 8'd50; b = 8'd20; opcode = 4'b0001; #10;
        if (out !== 8'd30) $fatal(1, "SUB failed");

        // Test 3: ZERO flag check
        a = 8'd15; b = 8'd15; opcode = 4'b0001; #10;
        if (out !== 8'd0 || zero !== 1'b1) $fatal(1, "ZERO flag failed");

        // Test 4: Bitwise AND
        a = 8'hAA; b = 8'h0F; opcode = 4'b0010; #10;
        if (out !== 8'h0A) $fatal(1, "AND failed");

        $display("[TEST PASSED] All ALU verification checks passed.");
        $finish;
    end
endmodule
```"""
        elif mod_name == "traffic_light_controller":
            return """```systemverilog
`timescale 1ns/1ps
module tb_traffic_light_controller;
    reg clk;
    reg rst_n;
    reg pedestrian_req;
    reg emergency_sensor;
    wire [1:0] light_state;
    wire walk_light;
    wire [3:0] timer;

    traffic_light_controller dut (
        .clk(clk), .rst_n(rst_n),
        .pedestrian_req(pedestrian_req),
        .emergency_sensor(emergency_sensor),
        .light_state(light_state),
        .walk_light(walk_light),
        .timer(timer)
    );

    always #5 clk = ~clk;

    initial begin
        clk = 0; rst_n = 0;
        pedestrian_req = 0; emergency_sensor = 0;
        #20;
        rst_n = 1;

        // Verify reset behavior (RED light)
        if (light_state !== 2'b00) $fatal(1, "Reset state incorrect");

        // Advance clock until GREEN
        #80;
        pedestrian_req = 1;
        #40;
        pedestrian_req = 0;

        // Emergency override test
        #30;
        emergency_sensor = 1;
        #20;
        if (light_state !== 2'b00) $fatal(1, "Emergency did not force RED");
        emergency_sensor = 0;
        #50;

        $display("[TEST PASSED] Traffic light FSM verification passed.");
        $finish;
    end
endmodule
```"""
        elif mod_name == "sync_fifo":
            return """```systemverilog
`timescale 1ns/1ps
module tb_sync_fifo;
    reg clk, rst_n, wr_en, rd_en;
    reg [7:0] wr_data;
    wire [7:0] rd_data;
    wire full, empty;
    wire [4:0] fifo_count;

    sync_fifo #(.DATA_WIDTH(8), .FIFO_DEPTH(16)) dut (
        .clk(clk), .rst_n(rst_n),
        .wr_en(wr_en), .wr_data(wr_data),
        .rd_en(rd_en), .rd_data(rd_data),
        .full(full), .empty(empty),
        .fifo_count(fifo_count)
    );

    always #5 clk = ~clk;

    initial begin
        clk = 0; rst_n = 0; wr_en = 0; rd_en = 0; wr_data = 8'h00;
        #20;
        rst_n = 1;

        // Check initial empty
        if (!empty || full) $fatal(1, "Initial empty/full flags incorrect");

        // Write 4 items
        @(posedge clk);
        wr_en = 1; wr_data = 8'h11;
        @(posedge clk); wr_data = 8'h22;
        @(posedge clk); wr_data = 8'h33;
        @(posedge clk); wr_data = 8'h44;
        @(posedge clk);
        wr_en = 0;
        #10;

        // Read items and verify
        @(posedge clk);
        rd_en = 1;
        @(posedge clk);
        if (rd_data !== 8'h11) $fatal(1, "Read mismatch 1");
        @(posedge clk);
        if (rd_data !== 8'h22) $fatal(1, "Read mismatch 2");
        @(posedge clk);
        rd_en = 0;
        #20;

        $display("[TEST PASSED] Synchronous FIFO verification passed.");
        $finish;
    end
endmodule
```"""
        else:
            return self._generate_generic_smoke_testbench(mod_name, prompt)

    def _generate_generic_smoke_testbench(self, mod_name: str, prompt: str) -> str:
        """Build a compile-ready DUT smoke test for modules without a custom template."""
        from ..analyzer.rtl_parser import RTLParser

        module = RTLParser().parse(self._extract_rtl_source(prompt))
        declarations = []
        connections = []
        initializers = []
        for port in module.ports:
            # Parameterized widths are not visible in the testbench scope.  A
            # wider vector still connects safely and avoids undeclared symbols.
            width = f" [{port.width}]" if port.is_vector and re.fullmatch(r"[0-9_:+\-\s]+", port.width) else " [31:0]" if port.is_vector else ""
            signal_type = "logic" if port.direction == "input" else "wire"
            declarations.append(f"    {signal_type}{width} {port.name};")
            connections.append(f"        .{port.name}({port.name})")
            if port.direction == "input" and port.name not in {module.clk_signal, module.rst_signal}:
                initializers.append(f"        {port.name} = '0;")

        clock_block = ""
        if module.clk_signal:
            clock_block = f"\n    always #5 {module.clk_signal} = ~{module.clk_signal};\n"

        reset_setup = ""
        if module.rst_signal:
            asserted = "1'b0" if module.rst_active_low else "1'b1"
            released = "1'b1" if module.rst_active_low else "1'b0"
            reset_setup = f"        {module.rst_signal} = {asserted};\n        #20;\n        {module.rst_signal} = {released};\n"

        checks = []
        for port in module.ports:
            if port.direction == "output":
                checks.append(
                    f"        if (^({port.name}) === 1'bx) $error(\"{port.name} is X after reset\");"
                )
        checks_text = "\n".join(checks)

        declarations_text = "\n".join(declarations)
        connections_text = ",\n".join(connections)
        initializers_text = "\n".join(initializers)
        clock_initializer = f"        {module.clk_signal} = 1'b0;" if module.clk_signal else ""

        return f"""```systemverilog
`timescale 1ns/1ps
module tb_{mod_name};
{declarations_text}

    {mod_name} dut (
{connections_text}
    );
{clock_block}

    initial begin
{initializers_text}
{clock_initializer}
{reset_setup}
        #100;
{checks_text}
        $display("[TEST PASSED] Smoke test completed for {mod_name}.");
        $finish;
    end
endmodule
```"""

    def _generate_buggy_testbench(self, mod_name: str, prompt: str) -> str:
        """Generates a testbench with a deterministic compile error for repair demos."""
        clean = self._generate_clean_testbench(mod_name, prompt)
        # An undeclared assignment reliably fails in both Icarus and Verilator;
        # unlike a missing semicolon after a delay, it cannot be parsed as a
        # delayed procedural assignment on the next line.
        return clean.replace(
            "$display(",
            "this_is_undeclared = 1'b0;\n        $display(",
            1,
        )


def get_model_backend(backend_type: str = "mock", **kwargs) -> BaseLLMBackend:
    """Factory for model backends."""
    backend_lower = backend_type.lower()
    if backend_lower in ("mock", "test", "demo"):
        return MockBackend(simulate_repair_on_feedback=kwargs.get("simulate_repair", True))
    elif backend_lower in ("hf", "huggingface", "transformers", "local", "real", "gpu"):
        model_id = kwargs.get("model_id", "Qwen/Qwen2.5-Coder-1.5B-Instruct")
        quantization = kwargs.get("quantization") or "none"
        max_new_tokens = kwargs.get("max_new_tokens") or 1024
        temperature = kwargs.get("temperature", 0.0)
        repetition_penalty = kwargs.get("repetition_penalty") or 1.05
        top_p = kwargs.get("top_p", 0.95)
        device = kwargs.get("device", "auto")
        return HFLocalBackend(
            model_id=model_id,
            quantization=quantization,
            device=device,
            max_new_tokens=max_new_tokens,
            temperature=temperature,
            repetition_penalty=repetition_penalty,
            top_p=top_p
        )
    elif backend_lower in ("ollama",):
        model_name = kwargs.get("model_name") or kwargs.get("model_id") or "qwen2.5-coder:1.5b"
        return OllamaBackend(
            model_name=model_name,
            base_url=kwargs.get("base_url") or "http://localhost:11434",
            max_new_tokens=kwargs.get("max_new_tokens") or 1024,
            temperature=kwargs.get("temperature", 0.0),
            repetition_penalty=kwargs.get("repetition_penalty") or 1.05,
        )
    else:
        raise ValueError(f"Unknown backend type: {backend_type}. Choose 'mock', 'hf'/'local', or 'ollama'.")

