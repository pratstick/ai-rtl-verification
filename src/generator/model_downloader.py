"""Model Catalog and Direct Hugging Face Weight Downloader.

Downloads open-source hardware model weights directly from Hugging Face Hub
using standard Python libraries (no C++ build dependencies required).
"""

from __future__ import annotations
import json
import os
import threading
import time
import urllib.request
from pathlib import Path
from typing import Dict, List, Optional, Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
MODELS_DIR = PROJECT_ROOT / "models"


MODEL_CATALOG = [
    {
        "id": "verigen_2b",
        "name": "VeriGen 2B",
        "repo_id": "shailja/fine-tuned-codegen-2B-Verilog",
        "parameters": "2.0 Billion",
        "category": "Pretrained Verilog (CodeGen)",
        "vram_gb": "2.5 GB (4-bit)",
        "description": "CodeGen 2B model specifically fine-tuned on Verilog GitHub repositories and textbooks. Ideal for 4GB GPUs.",
        "recommended": True,
        "files_to_download": ["config.json", "tokenizer.json", "tokenizer_config.json", "vocab.json", "merges.txt", "pytorch_model.bin"]
    },
    {
        "id": "qwen_1.5b",
        "name": "Qwen2.5-Coder 1.5B Instruct",
        "repo_id": "Qwen/Qwen2.5-Coder-1.5B-Instruct",
        "parameters": "1.54 Billion",
        "category": "Modern Code SOTA",
        "vram_gb": "1.8 GB (4-bit)",
        "description": "Top-tier compact code model with exceptional SystemVerilog and assertion syntax capabilities.",
        "recommended": True,
        "files_to_download": ["config.json", "generation_config.json", "tokenizer.json", "tokenizer_config.json", "vocab.json", "merges.txt", "model.safetensors"]
    },
    {
        "id": "codev_7b",
        "name": "CodeV-R1 7B",
        "repo_id": "IPRC-DIP/CodeV-R1-7B",
        "parameters": "7.0 Billion",
        "category": "Verilog RLVR (Reasoning)",
        "vram_gb": "5.5 GB (4-bit)",
        "description": "Verilog model trained with Reinforcement Learning from Verifiable Rewards (RLVR) and simulation feedback.",
        "recommended": False,
        "files_to_download": ["config.json", "tokenizer.json", "tokenizer_config.json", "model.safetensors"]
    },
    {
        "id": "vericoder_14b",
        "name": "VeriCoder 14B",
        "repo_id": "LLM4Code/VeriCoder_Qwen14B",
        "parameters": "14.0 Billion",
        "category": "Functionally Validated RTL",
        "vram_gb": "9.5 GB (4-bit)",
        "description": "Large-scale RTL model fine-tuned on 125,000+ functionally validated hardware verification examples.",
        "recommended": False,
        "files_to_download": ["config.json", "tokenizer.json", "tokenizer_config.json"]
    }
]


class DownloadManager:
    """Manages downloading and progress tracking for local model weights."""

    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._init_manager()
        return cls._instance

    def _init_manager(self):
        self.active_download = None
        self.progress: Dict[str, Any] = {
            "is_downloading": False,
            "model_id": "",
            "repo_id": "",
            "current_file": "",
            "file_index": 0,
            "total_files": 0,
            "downloaded_bytes": 0,
            "total_bytes": 0,
            "percent": 0.0,
            "status_message": "Idle",
            "error": None
        }

    def get_catalog_status(self) -> List[Dict[str, Any]]:
        """Returns catalog list enriched with local download status and disk sizes."""
        MODELS_DIR.mkdir(parents=True, exist_ok=True)
        enriched = []
        for m in MODEL_CATALOG:
            item = dict(m)
            folder_name = m["repo_id"].replace("/", "--")
            target_path = MODELS_DIR / folder_name

            is_downloaded = False
            total_size_mb = 0.0

            if target_path.exists():
                files = list(target_path.glob("**/*"))
                size_bytes = sum(f.stat().st_size for f in files if f.is_file())
                total_size_mb = round(size_bytes / (1024 * 1024), 2)
                # Needs config.json AND real weights; a folder holding only
                # tokenizer/config files (or a .part from an interrupted
                # download) is not a usable model.
                has_weights = any(
                    f.suffix in (".safetensors", ".bin") and f.stat().st_size > 10_000_000
                    for f in files if f.is_file()
                )
                if (target_path / "config.json").exists() and has_weights:
                    is_downloaded = True

            item["is_downloaded"] = is_downloaded
            item["has_weights"] = is_downloaded
            item["local_size_mb"] = total_size_mb
            item["local_path"] = str(target_path)
            item["is_currently_downloading"] = (
                self.progress["is_downloading"] and self.progress["model_id"] == m["id"]
            )
            enriched.append(item)
        return enriched

    def start_download(self, model_id: str) -> bool:
        """Starts background download for a model if not already downloading."""
        if self.progress["is_downloading"]:
            return False

        model_info = next((m for m in MODEL_CATALOG if m["id"] == model_id), None)
        if not model_info:
            return False

        thread = threading.Thread(
            target=self._download_worker,
            args=(model_info,),
            daemon=True
        )
        thread.start()
        return True

    def _download_worker(self, model_info: Dict[str, Any]):
        repo_id = model_info["repo_id"]
        folder_name = repo_id.replace("/", "--")
        target_dir = MODELS_DIR / folder_name
        target_dir.mkdir(parents=True, exist_ok=True)

        self.progress.update({
            "is_downloading": True,
            "model_id": model_info["id"],
            "repo_id": repo_id,
            "current_file": "Querying model metadata...",
            "file_index": 0,
            "total_files": 0,
            "downloaded_bytes": 0,
            "total_bytes": 0,
            "percent": 0.0,
            "status_message": f"Connecting to Hugging Face Hub for {model_info['name']}...",
            "error": None
        })

        try:
            # 1. Fetch model repo metadata from Hugging Face REST API
            api_url = f"https://huggingface.co/api/models/{repo_id}"
            req = urllib.request.Request(api_url, headers={"User-Agent": "HF-ModelDownloader-PEC/1.0"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = json.loads(resp.read().decode("utf-8"))

            siblings = [s.get("rfilename") for s in data.get("siblings", [])]
            # Prioritize required configs and tokenizer files first, followed by model weights
            essential_exts = [".json", ".txt", ".md"]
            weight_exts = [".safetensors", ".bin"]

            # Filter download list
            to_download = [f for f in siblings if any(f.endswith(ext) for ext in essential_exts)]
            weights = [f for f in siblings if any(f.endswith(ext) for ext in weight_exts)]

            # Download every weight shard (sharded models such as VeriGen ship
            # pytorch_model-0000N-of-0000M.bin), preferring safetensors when a
            # repo provides both formats.
            safetensors = [f for f in weights if f.endswith(".safetensors")]
            weights = safetensors or weights
            full_queue = to_download + weights
            self.progress["total_files"] = len(full_queue)

            for idx, rfilename in enumerate(full_queue, 1):
                self.progress["file_index"] = idx
                self.progress["current_file"] = rfilename
                self.progress["status_message"] = f"Downloading [{idx}/{len(full_queue)}] {rfilename}..."

                file_dest = (target_dir / rfilename).resolve()
                if not file_dest.is_relative_to(target_dir.resolve()):
                    raise ValueError(f"Unsafe file path detected in download payload: {rfilename}")
                file_dest.parent.mkdir(parents=True, exist_ok=True)

                download_url = f"https://huggingface.co/{repo_id}/resolve/main/{rfilename}"
                self._stream_download_file(download_url, file_dest)

                self.progress["percent"] = round((idx / len(full_queue)) * 100.0, 1)

            self.progress.update({
                "is_downloading": False,
                "current_file": "Finished",
                "percent": 100.0,
                "status_message": f"Model {model_info['name']} downloaded successfully to {target_dir}.",
                "error": None
            })

        except Exception as e:
            self.progress.update({
                "is_downloading": False,
                "status_message": f"Download failed: {str(e)}",
                "error": str(e)
            })

    def _stream_download_file(self, url: str, dest_path: Path):
        """Downloads a single file in 64KB chunks with progress logging."""
        req = urllib.request.Request(url, headers={"User-Agent": "HF-ModelDownloader-PEC/1.0"})
        part_path = dest_path.with_name(dest_path.name + ".part")
        with urllib.request.urlopen(req, timeout=60) as response, open(part_path, "wb") as out_file:
            total_size = int(response.headers.get("content-length", 0))
            downloaded = 0
            chunk_size = 64 * 1024

            while True:
                chunk = response.read(chunk_size)
                if not chunk:
                    break
                out_file.write(chunk)
                downloaded += len(chunk)
                if total_size > 0:
                    pct = round((downloaded / total_size) * 100.0, 1)
                    dl_mb = round(downloaded / (1024 * 1024), 2)
                    tot_mb = round(total_size / (1024 * 1024), 2)
                    self.progress["status_message"] = f"Downloading {dest_path.name} ({dl_mb}MB / {tot_mb}MB - {pct}%)"
        os.replace(part_path, dest_path)  # only complete files get the real name
