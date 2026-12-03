"""Professional local web server providing a browser UI and REST API for RTL verification."""

from __future__ import annotations
import http.server
import json
import os
import socketserver
import sys
from pathlib import Path
from urllib.parse import urlparse

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.analyzer.rtl_parser import RTLParser
from src.analyzer.prioritizer import RTLPrioritizer
from src.generator.model_loader import get_model_backend
from src.simulator.iverilog_runner import IverilogRunner
from src.feedback.feedback_loop import FeedbackLoop

PORT = 8000
UI_HTML_PATH = PROJECT_ROOT / "src" / "ui" / "index.html"


def _hf_weights_present(model_id: str) -> bool:
    from src.generator.model_loader import HFLocalBackend
    path = Path(HFLocalBackend(model_id=model_id)._resolve_model_path())
    return path.is_dir() and any(f.suffix in (".safetensors", ".bin") for f in path.glob("*"))


class RTLVerificationHandler(http.server.SimpleHTTPRequestHandler):
    """Custom request handler with REST API endpoints."""

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path in ("/", "/index.html"):
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            if UI_HTML_PATH.exists():
                self.wfile.write(UI_HTML_PATH.read_bytes())
            else:
                self.wfile.write(b"<h1>UI file not found.</h1>")
            return

        elif parsed.path == "/api/status":
            sim = IverilogRunner()
            has_torch = False
            has_cuda = False
            gpu_name = "N/A"
            try:
                import torch
                has_torch = True
                has_cuda = torch.cuda.is_available()
                if has_cuda:
                    gpu_name = torch.cuda.get_device_name(0)
            except ImportError:
                pass

            from src.simulator.verilator_runner import VerilatorRunner
            from src.generator.model_loader import OllamaBackend
            ollama = OllamaBackend()
            self._send_json(200, {
                "verilator_available": VerilatorRunner().is_available(),
                "ollama_ready": ollama.is_available(),
                "ollama_model": ollama.model_name,
                "simulator_available": sim.is_available(),
                "iverilog_path": sim.iverilog_bin or "Not Found",
                "python_version": sys.version.split()[0],
                "torch_available": has_torch,
                "cuda_available": has_cuda,
                "gpu_device_name": gpu_name,
                "project_root": str(PROJECT_ROOT)
            })
            return

        elif parsed.path == "/api/demo_cache":
            from src import demo_cache
            self._send_json(200, demo_cache.summary())
            return

        elif parsed.path == "/api/models":
            from src.generator.model_downloader import DownloadManager
            dm = DownloadManager()
            self._send_json(200, dm.get_catalog_status())
            return

        elif parsed.path == "/api/models/download_status":
            from src.generator.model_downloader import DownloadManager
            dm = DownloadManager()
            self._send_json(200, dm.progress)
            return

        elif parsed.path == "/api/benchmarks":
            bench_dir = PROJECT_ROOT / "data" / "rtl_benchmarks"
            benchmarks = {}
            if bench_dir.exists():
                for f in sorted(list(bench_dir.glob("**/*.v")) + list(bench_dir.glob("**/*.sv"))):
                    cat = f.parent.name
                    benchmarks[f.stem] = {
                        "name": f.name,
                        "category": cat,
                        "code": f.read_text(encoding="utf-8"),
                    }
            self._send_json(200, benchmarks)
            return

        self._send_json(404, {"error": "Not Found"})

    def do_POST(self):
        parsed = urlparse(self.path)
        content_len = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(content_len).decode("utf-8") if content_len > 0 else ""
        try:
            data = json.loads(body) if body else {}
        except Exception as e:
            self._send_json(400, {"error": f"Invalid JSON payload: {e}"})
            return

        if parsed.path == "/api/models/download":
            model_id = str(data.get("model_id", ""))
            from src.generator.model_downloader import DownloadManager
            dm = DownloadManager()
            started = dm.start_download(model_id)
            self._send_json(200, {"started": started, "model_id": model_id})
            return

        elif parsed.path == "/api/analyze":
            rtl_code = str(data.get("rtl_code", ""))
            try:
                parser = RTLParser()
                mod_info = parser.parse(rtl_code)
                prioritizer = RTLPrioritizer()
                spec = prioritizer.analyze(mod_info)

                res = {
                    "module_name": mod_info.name,
                    "has_clock": mod_info.has_clock,
                    "clk_signal": mod_info.clk_signal,
                    "rst_signal": mod_info.rst_signal,
                    "rst_active_low": mod_info.rst_active_low,
                    "criticality_score": spec.overall_priority_score,
                    "ports": [{"name": p.name, "direction": p.direction, "width": p.width} for p in mod_info.ports],
                    "targets": [
                        {
                            "category": t.category,
                            "name": t.target_name,
                            "score": t.priority_score,
                            "description": t.description,
                            "checks": t.recommended_assertions
                        } for t in spec.targets
                    ],
                    "guidelines": spec.guidelines
                }
                self._send_json(200, res)
            except Exception as exc:
                self._send_json(500, {"error": f"RTL analysis failed: {exc}"})
            return

        elif parsed.path == "/api/verify":
            rtl_code = str(data.get("rtl_code", ""))
            demo_repair = bool(data.get("demo_repair", False))
            use_real_model = bool(data.get("use_real_model", False))
            # "backend" may be "mock", "hf" or "ollama"; older UIs only send use_real_model.
            backend_name = str(data.get("backend") or ("hf" if use_real_model else "mock")).lower()
            if backend_name not in ("mock", "hf", "ollama"):
                backend_name = "mock"
            model_id = str(data.get("model_id") or "Qwen/Qwen2.5-Coder-1.5B-Instruct")
            if backend_name == "hf" and not data.get("backend"):
                # "Local LLM" in the dashboard: prefer Ollama when it has the
                # model (about 10x faster than Transformers fp16 on a GTX 1650);
                # fall back to the default Ollama Qwen model for unmapped ids.
                from src.generator.model_loader import OllamaBackend
                if OllamaBackend(model_name=model_id).is_available():
                    backend_name = "ollama"
                elif not _hf_weights_present(model_id) and OllamaBackend().is_available():
                    backend_name, model_id = "ollama", "qwen2.5-coder:1.5b"
            prefer_cache = bool(data.get("prefer_cache", False))
            if backend_name != "mock" and prefer_cache:
                from src import demo_cache
                hit = demo_cache.load(rtl_code)
                if hit:
                    hit["cached"] = True
                    self._send_json(200, hit)
                    return

            try:
                max_retries = max(0, min(5, int(data.get("max_retries", 2))))
            except (ValueError, TypeError):
                max_retries = 2

            try:
                max_new_tokens = int(data.get("max_new_tokens", 1024) or 1024)
            except (ValueError, TypeError):
                max_new_tokens = 1024

            try:
                repetition_penalty = float(data.get("repetition_penalty", 1.05) or 1.05)
            except (ValueError, TypeError):
                repetition_penalty = 1.05

            try:
                coverage_target = float(data.get("coverage_target", 0) or 0)
            except (ValueError, TypeError):
                coverage_target = 0.0

            try:
                if backend_name == "mock":
                    backend = get_model_backend(backend_type="mock", simulate_repair=demo_repair)
                else:
                    print(f"[UI API] Running local {backend_name} inference with model: {model_id}")
                    backend = get_model_backend(
                        backend_type=backend_name,
                        model_id=model_id,
                        max_new_tokens=max_new_tokens,
                        repetition_penalty=repetition_penalty
                    )
                use_real_model = backend_name != "mock"

                sim = IverilogRunner()
                loop = FeedbackLoop(model_backend=backend, simulator_runner=sim,
                                    max_retries=max_retries, coverage_target=coverage_target)
                outcome = loop.run(rtl_code)

                from src.demo_cache import outcome_to_dict
                res = outcome_to_dict(outcome, backend_name, model_id)
                if backend_name != "mock":
                    from src import demo_cache
                    res["cache_updated"] = demo_cache.save(rtl_code, res, model_id)
                self._send_json(200, res)
            except Exception as exc:
                self._send_json(500, {"error": f"Verification execution error: {exc}"})
            return

        self._send_json(404, {"error": "Endpoint not found"})

    def _send_json(self, status: int, data: any):
        out = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(out)


def warm_up_ollama(model: str = "qwen2.5-coder:1.5b") -> None:
    """Start Ollama if needed and load the model into GPU memory, so the first
    dashboard run doesn't pay the model-load time."""
    import json as _json
    import shutil
    import subprocess
    import time as _time
    import urllib.request
    from src.generator.model_loader import OllamaBackend

    backend = OllamaBackend(model_name=model)
    try:
        urllib.request.urlopen(backend.base_url + "/api/tags", timeout=2)
    except Exception:
        exe = shutil.which("ollama")
        if not exe:
            print("[warm-up] Ollama not installed; Local LLM will use Transformers.")
            return
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        subprocess.Popen([exe, "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
        _time.sleep(3)
    if not backend.is_available():
        print(f"[warm-up] Ollama model {model} not pulled. Run: ollama pull {model}")
        return
    try:
        req = urllib.request.Request(
            backend.base_url + "/api/generate",
            data=_json.dumps({"model": model, "prompt": "", "keep_alive": "60m"}).encode(),
            headers={"Content-Type": "application/json"},
        )
        t0 = _time.time()
        urllib.request.urlopen(req, timeout=120).read()
        print(f"[warm-up] {model} loaded in {_time.time() - t0:.1f}s and kept in memory for 60 min.")
    except Exception as exc:
        print(f"[warm-up] could not preload {model}: {exc}")


def main():
    os.chdir(str(PROJECT_ROOT))
    import threading
    threading.Thread(target=warm_up_ollama, daemon=True).start()
    # Import torch in the background so the first /api/status call is instant.
    threading.Thread(target=lambda: __import__("importlib").util.find_spec("torch") and __import__("torch"),
                     daemon=True).start()
    handler = RTLVerificationHandler
    HOST = "127.0.0.1"
    # Allow address reuse
    # Threaded server: a long model generation must not freeze /api/status,
    # download progress polling, or a second browser tab.
    http.server.ThreadingHTTPServer.allow_reuse_address = True
    http.server.ThreadingHTTPServer.daemon_threads = True
    try:
        with http.server.ThreadingHTTPServer((HOST, PORT), handler) as httpd:
            url = f"http://{HOST}:{PORT}"
            print("=" * 65)
            print(f" Professional RTL Verification Web Dashboard")
            print(f" Server running at: {url}")
            print("=" * 65)
            httpd.serve_forever()
    except OSError as e:
        print(f"Port {PORT} already bound or error: {e}")


if __name__ == "__main__":
    main()
