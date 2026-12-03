"""Unit tests for Web UI server endpoints and security."""

from pathlib import Path
from io import BytesIO
from unittest.mock import MagicMock
from scripts.run_ui import RTLVerificationHandler


class DummyRequest:
    def __init__(self, raw_request: bytes = b"GET /configs/config.yaml HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n"):
        self.raw_request = raw_request
        self.sent_bytes = BytesIO()

    def makefile(self, mode: str = "r", *args, **kwargs):
        if "b" in mode and "r" in mode:
            return BytesIO(self.raw_request)
        elif "w" in mode or "b" in mode:
            return self.sent_bytes
        return BytesIO(self.raw_request)

    def sendall(self, b):
        self.sent_bytes.write(b)


def test_ui_handler_blocks_arbitrary_file_read():
    """Verify that arbitrary project files are not served via GET."""
    req = DummyRequest()
    mock_server = MagicMock()
    mock_server.server_name = "127.0.0.1"
    mock_server.server_port = 8000

    handler = RTLVerificationHandler(req, ("127.0.0.1", 12345), mock_server)
    output = req.sent_bytes.getvalue().decode("utf-8")
    assert "404 Not Found" in output or '"error": "Not Found"' in output
    assert "project_name:" not in output


def test_model_downloader_blocks_path_traversal(monkeypatch=None):
    """Verify that path traversal in model payload is rejected."""
    import json
    import urllib.request
    from src.generator.model_downloader import DownloadManager

    dm = DownloadManager()

    fake_api_response = json.dumps({
        "siblings": [
            {"rfilename": "config.json"},
            {"rfilename": "../../evil.txt"}
        ]
    }).encode("utf-8")

    class FakeUrlResponse(BytesIO):
        headers = {"content-length": "0"}

    class FakeUrlopen:
        def __init__(self, *args, **kwargs):
            pass
        def __enter__(self):
            return FakeUrlResponse(fake_api_response)
        def __exit__(self, *args):
            pass

    import tempfile
    import src.generator.model_downloader as md
    orig_models_dir = md.MODELS_DIR
    md.MODELS_DIR = Path(tempfile.mkdtemp())  # never write test fixtures into the real models/ folder

    orig_urlopen = urllib.request.urlopen
    if monkeypatch:
        monkeypatch.setattr(urllib.request, "urlopen", FakeUrlopen)
    else:
        urllib.request.urlopen = FakeUrlopen

    try:
        model_info = {
            "id": "test_traversal",
            "name": "Test Traversal",
            "repo_id": "test/traversal"
        }
        dm._download_worker(model_info)
        assert dm.progress["error"] is not None
        assert "Unsafe file path detected" in dm.progress["error"]
    finally:
        urllib.request.urlopen = orig_urlopen
        md.MODELS_DIR = orig_models_dir


def test_ui_handler_handles_invalid_json_post():
    """Verify that invalid JSON payloads in POST return 400 error cleanly."""
    bad_json = b"{not: valid json}"
    raw = (
        b"POST /api/analyze HTTP/1.1\r\n"
        b"Host: 127.0.0.1\r\n"
        b"Content-Length: " + str(len(bad_json)).encode() + b"\r\n\r\n" + bad_json
    )
    req = DummyRequest(raw)
    mock_server = MagicMock()
    mock_server.server_name = "127.0.0.1"
    mock_server.server_port = 8000

    handler = RTLVerificationHandler(req, ("127.0.0.1", 12345), mock_server)
    output = req.sent_bytes.getvalue().decode("utf-8")
    assert "400 Bad Request" in output or "Invalid JSON payload" in output


def test_ui_html_syntax_and_sva_compliance():
    """Verify index.html has no unsupported SVA syntax or duplicate active-model-tag IDs."""
    import re
    html_path = Path(__file__).resolve().parent.parent / "src" / "ui" / "index.html"
    assert html_path.exists()
    content = html_path.read_text(encoding="utf-8")
    # Verify no duplicate active-model-tag ID
    ids = re.findall(r'id=["\']active-model-tag["\']', content)
    assert len(ids) == 1
    # Verify generateVerifiedTB does not emit unsupported assert property
    assert "assert property" not in content




