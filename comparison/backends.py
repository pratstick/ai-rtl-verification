"""Chatbot / cloud-LLM backends for the baseline comparison.

All backends implement the project's `BaseLLMBackend.generate()` interface, so
a cloud chatbot goes through exactly the same prompts, code extraction,
Icarus simulation and feedback-repair loop as the local model.

Only the Python standard library is used (urllib), so no extra packages are
needed. API keys are read from environment variables and are never written to
disk or to result files.

Supported providers
-------------------
openai     OpenAI Responses API (ChatGPT models)       key: OPENAI_API_KEY
anthropic  Anthropic Messages API (Claude models)       key: ANTHROPIC_API_KEY
gemini     Google Gemini generateContent API            key: GEMINI_API_KEY
compat     Any OpenAI-compatible /chat/completions API  key: env var you name
           (DeepSeek, Groq, Mistral, OpenRouter, a local llama.cpp/vLLM server...)
manual     No API: you paste each prompt into the chatbot's web page yourself
           and save its answer to a file (see ManualBackend).
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Dict, Optional

from src.generator.model_loader import BaseLLMBackend


class ManualResponsePending(RuntimeError):
    """Raised when a manual-paste response has not been provided yet."""


def _post_json(url: str, payload: Dict, headers: Dict[str, str], timeout: int = 180) -> Dict:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json", **headers})
    last_err: Optional[Exception] = None
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", errors="replace")[:500]
            # Retry rate limits and transient server errors with backoff.
            if e.code in (429, 500, 502, 503, 504, 529) and attempt < 3:
                time.sleep(2 ** attempt * 3)
                last_err = RuntimeError(f"HTTP {e.code}: {body}")
                continue
            raise RuntimeError(f"HTTP {e.code} from {url.split('?')[0]}: {body}") from None
        except urllib.error.URLError as e:
            last_err = e
            if attempt < 3:
                time.sleep(2 ** attempt * 2)
                continue
    raise RuntimeError(f"Request to {url.split('?')[0]} failed: {last_err}")


def _require_key(env_var: str) -> str:
    key = os.environ.get(env_var, "").strip()
    if not key:
        raise RuntimeError(
            f"Environment variable {env_var} is not set. Set it in your shell "
            f"(never in a file you share), or use the 'manual' provider instead."
        )
    return key


class CloudBackend(BaseLLMBackend):
    """Common base: remembers token usage of the last call for reporting."""

    provider = "cloud"

    def __init__(self, model: str, max_tokens: int = 2048, temperature: Optional[float] = 0.2):
        self.model = model
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.last_usage: Dict[str, int] = {}


class OpenAIBackend(CloudBackend):
    """OpenAI Responses API (the API behind ChatGPT models)."""

    provider = "openai"

    def __init__(self, model: str, api_key_env: str = "OPENAI_API_KEY",
                 base_url: str = "https://api.openai.com/v1", **kw):
        super().__init__(model, **kw)
        self.api_key_env = api_key_env
        self.base_url = base_url.rstrip("/")

    def generate(self, prompt: str, system_prompt: Optional[str] = None) -> str:
        key = _require_key(self.api_key_env)
        payload = {"model": self.model, "input": prompt, "max_output_tokens": self.max_tokens}
        if system_prompt:
            payload["instructions"] = system_prompt
        res = _post_json(f"{self.base_url}/responses", payload, {"Authorization": f"Bearer {key}"})
        texts = []
        for item in res.get("output", []):
            for part in item.get("content", []) or []:
                if part.get("type") in ("output_text", "text"):
                    texts.append(part.get("text", ""))
        usage = res.get("usage", {}) or {}
        self.last_usage = {"input_tokens": usage.get("input_tokens", 0),
                           "output_tokens": usage.get("output_tokens", 0)}
        return "\n".join(texts) or res.get("output_text", "")


class OpenAICompatBackend(CloudBackend):
    """Any OpenAI-compatible /chat/completions endpoint."""

    provider = "compat"

    def __init__(self, model: str, base_url: str, api_key_env: str = "", **kw):
        super().__init__(model, **kw)
        self.base_url = base_url.rstrip("/")
        self.api_key_env = api_key_env

    def generate(self, prompt: str, system_prompt: Optional[str] = None) -> str:
        headers = {}
        if self.api_key_env:
            headers["Authorization"] = f"Bearer {_require_key(self.api_key_env)}"
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})
        payload = {"model": self.model, "messages": messages, "max_tokens": self.max_tokens}
        if self.temperature is not None:
            payload["temperature"] = self.temperature
        res = _post_json(f"{self.base_url}/chat/completions", payload, headers)
        usage = res.get("usage", {}) or {}
        self.last_usage = {"input_tokens": usage.get("prompt_tokens", 0),
                           "output_tokens": usage.get("completion_tokens", 0)}
        return res["choices"][0]["message"]["content"] or ""


class AnthropicBackend(CloudBackend):
    """Anthropic Messages API (Claude models)."""

    provider = "anthropic"

    def __init__(self, model: str, api_key_env: str = "ANTHROPIC_API_KEY", **kw):
        super().__init__(model, **kw)
        self.api_key_env = api_key_env

    def generate(self, prompt: str, system_prompt: Optional[str] = None) -> str:
        key = _require_key(self.api_key_env)
        payload = {"model": self.model, "max_tokens": self.max_tokens,
                   "messages": [{"role": "user", "content": prompt}]}
        if system_prompt:
            payload["system"] = system_prompt
        res = _post_json("https://api.anthropic.com/v1/messages", payload,
                         {"x-api-key": key, "anthropic-version": "2023-06-01"})
        usage = res.get("usage", {}) or {}
        self.last_usage = {"input_tokens": usage.get("input_tokens", 0),
                           "output_tokens": usage.get("output_tokens", 0)}
        return "".join(b.get("text", "") for b in res.get("content", []) if b.get("type") == "text")


class GeminiBackend(CloudBackend):
    """Google Gemini generateContent API."""

    provider = "gemini"

    def __init__(self, model: str, api_key_env: str = "GEMINI_API_KEY", **kw):
        super().__init__(model, **kw)
        self.api_key_env = api_key_env

    def generate(self, prompt: str, system_prompt: Optional[str] = None) -> str:
        key = _require_key(self.api_key_env)
        payload = {"contents": [{"role": "user", "parts": [{"text": prompt}]}],
                   "generationConfig": {"maxOutputTokens": self.max_tokens}}
        if system_prompt:
            payload["systemInstruction"] = {"parts": [{"text": system_prompt}]}
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        res = _post_json(url, payload, {"x-goog-api-key": key})
        usage = res.get("usageMetadata", {}) or {}
        self.last_usage = {"input_tokens": usage.get("promptTokenCount", 0),
                           "output_tokens": usage.get("candidatesTokenCount", 0)}
        cands = res.get("candidates") or []
        if not cands:
            raise RuntimeError(f"Gemini returned no candidates: {json.dumps(res)[:300]}")
        return "".join(p.get("text", "") for p in cands[0].get("content", {}).get("parts", []))


class ManualBackend(BaseLLMBackend):
    """Copy-paste mode for chatbots used through their web page (ChatGPT, Gemini,
    Claude.ai, Copilot...) when you have no API key.

    For every model call the harness writes `<dir>/call_NN_prompt.md`.
    Paste that whole file into a NEW chat, copy the full answer, and save it
    as `<dir>/call_NN_response.md`. Then run the same command again; the run
    continues from where it stopped.

    Optional: put a first line like `latency_s: 14.2` in the response file
    (seconds from pressing Send until the answer finished) to record latency.

    With interactive=True the prompt is shown in the terminal and the answer
    is pasted back there (finish with a line containing only END).
    """

    provider = "manual"

    def __init__(self, workdir: Path, interactive: bool = False):
        self.workdir = Path(workdir)
        self.interactive = interactive
        self.call_index = 0
        self.last_usage: Dict[str, int] = {}
        self.last_reported_latency: Optional[float] = None

    def set_workdir(self, workdir: Path) -> None:
        self.workdir = Path(workdir)
        self.call_index = 0

    def generate(self, prompt: str, system_prompt: Optional[str] = None) -> str:
        self.call_index += 1
        self.workdir.mkdir(parents=True, exist_ok=True)
        p_file = self.workdir / f"call_{self.call_index:02d}_prompt.md"
        r_file = self.workdir / f"call_{self.call_index:02d}_response.md"
        full = (f"{system_prompt}\n\n---\n\n{prompt}" if system_prompt else prompt)
        if not p_file.exists() or p_file.read_text(encoding="utf-8") != full:
            p_file.write_text(full, encoding="utf-8")
            if r_file.exists():
                # The prompt changed (e.g. earlier answer edited): old answer is stale.
                r_file.rename(r_file.with_suffix(".stale.md"))

        if not r_file.exists() and self.interactive:
            print("\n" + "=" * 70)
            print(f"PASTE THIS PROMPT INTO A NEW CHAT  ({p_file})")
            print("=" * 70)
            print(full)
            print("=" * 70)
            print("Paste the chatbot's full answer below, then a line with only END:")
            lines = []
            while True:
                try:
                    line = input()
                except EOFError:
                    break
                if line.strip() == "END":
                    break
                lines.append(line)
            r_file.write_text("\n".join(lines), encoding="utf-8")

        if not r_file.exists():
            raise ManualResponsePending(str(r_file))

        text = r_file.read_text(encoding="utf-8")
        self.last_reported_latency = None
        first, _, rest = text.partition("\n")
        if first.lower().startswith("latency_s:"):
            try:
                self.last_reported_latency = float(first.split(":", 1)[1])
            except ValueError:
                pass
            text = rest
        return text


class FileBackend(BaseLLMBackend):
    """Returns pre-written testbenches from a folder (tb_<module>.sv).

    Used for the hand-written reference row, and for scoring testbenches that
    were produced elsewhere (for example a chatbot conversation you saved)."""

    provider = "files"

    def __init__(self, folder: Path):
        self.folder = Path(folder)
        self.last_usage: Dict[str, int] = {}

    def generate(self, prompt: str, system_prompt: Optional[str] = None) -> str:
        import re
        m = re.search(r"### (?:RTL Source Code|RTL Design Under Test):\s*```verilog\s*([\s\S]*?)```", prompt)
        src = m.group(1) if m else prompt
        mod = re.search(r"\bmodule\s+([A-Za-z_]\w*)", src)
        f = self.folder / f"tb_{mod.group(1) if mod else 'dut'}.sv"
        if not f.exists():
            raise RuntimeError(f"No reference testbench at {f}")
        return "```systemverilog\n" + f.read_text(encoding="utf-8") + "\n```"


def build_backend(spec: Dict, manual_root: Path, interactive: bool = False) -> BaseLLMBackend:
    """Create a backend from one contender entry of contenders.yaml."""
    provider = spec["provider"].lower()
    common = {k: spec[k] for k in ("max_tokens", "temperature") if k in spec}
    if provider == "openai":
        return OpenAIBackend(spec["model"], api_key_env=spec.get("api_key_env", "OPENAI_API_KEY"), **common)
    if provider == "anthropic":
        return AnthropicBackend(spec["model"], api_key_env=spec.get("api_key_env", "ANTHROPIC_API_KEY"), **common)
    if provider == "gemini":
        return GeminiBackend(spec["model"], api_key_env=spec.get("api_key_env", "GEMINI_API_KEY"), **common)
    if provider == "compat":
        return OpenAICompatBackend(spec["model"], base_url=spec["base_url"],
                                   api_key_env=spec.get("api_key_env", ""), **common)
    if provider == "files":
        folder = Path(spec["folder"])
        if not folder.is_absolute():
            folder = Path(__file__).resolve().parent.parent / folder
        return FileBackend(folder)
    if provider == "manual":
        return ManualBackend(manual_root / spec["name"], interactive=interactive)

    # Local backends come from the project's own factory.
    from src.generator.model_loader import get_model_backend
    if provider in ("hf", "local"):
        return get_model_backend("hf", model_id=spec.get("model", "Qwen/Qwen2.5-Coder-1.5B-Instruct"),
                                 quantization=spec.get("quantization", "none"))
    if provider == "ollama":
        return get_model_backend("ollama", model_name=spec.get("model", "qwen2.5-coder:1.5b"))
    if provider == "mock":
        return get_model_backend("mock")
    raise ValueError(f"Unknown provider '{provider}' in contender '{spec.get('name')}'")
