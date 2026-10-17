import json
import shutil
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from app import tts

SEEN: list[dict] = []


def _tone(path: Path):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=0.3", "-ac", "1", str(path)], check=True)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        SEEN.append({"path": self.path, "auth": self.headers.get("Authorization"), "body": body})
        if body["input"] == "fail":
            self.send_response(401); self.send_header("Content-Type", "application/json"); self.end_headers()
            self.wfile.write(b'{"error":"bad key"}'); return
        if body["input"] == "json":
            self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers()
            self.wfile.write(b'{"oops":true}'); return
        tmp = Path(self.server.tmpdir) / "t.wav"
        _tone(tmp)
        data = tmp.read_bytes()
        self.send_response(200); self.send_header("Content-Type", "audio/wav"); self.end_headers()
        self.wfile.write(data)


@pytest.fixture
def server(tmp_path, monkeypatch):
    SEEN.clear()
    httpd = HTTPServer(("127.0.0.1", 0), Handler)
    httpd.tmpdir = str(tmp_path)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    monkeypatch.setenv("EXTERNAL_TTS_URL", f"http://127.0.0.1:{httpd.server_port}/")
    monkeypatch.setenv("EXTERNAL_TTS_VOICES", "ar-voice, second")
    yield httpd
    httpd.shutdown()


def test_voices_listed_only_when_url_is_valid(monkeypatch):
    monkeypatch.delenv("EXTERNAL_TTS_URL", raising=False)
    assert not any(v["provider"] == "external" for v in tts.available_voices())
    monkeypatch.setenv("EXTERNAL_TTS_URL", "file:///etc/passwd")
    assert not any(v["provider"] == "external" for v in tts.available_voices())
    monkeypatch.setenv("EXTERNAL_TTS_URL", "http://127.0.0.1:9")
    monkeypatch.setenv("EXTERNAL_TTS_VOICES", "a, b")
    assert [v["id"] for v in tts.available_voices() if v["provider"] == "external"] == ["external:a", "external:b"]


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="FFmpeg not installed")
def test_synthesize_sends_openai_request_and_strips_harakat(server, tmp_path, monkeypatch):
    monkeypatch.setenv("EXTERNAL_TTS_API_KEY", "secret")
    monkeypatch.setenv("EXTERNAL_TTS_MODEL", "my-model")
    out = tmp_path / "out.wav"
    tts.synthesize("مَرْحَبًا بِكُمْ", "external:ar-voice", 1.2, out, tmp_path)
    assert out.stat().st_size > 1000
    sent = SEEN[0]
    assert sent["path"] == "/v1/audio/speech" and sent["auth"] == "Bearer secret"
    assert sent["body"] == {"model": "my-model", "input": "مرحبا بكم", "voice": "ar-voice", "response_format": "wav", "speed": 1.2}


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="FFmpeg not installed")
def test_keep_harakat_option(server, tmp_path, monkeypatch):
    monkeypatch.setenv("EXTERNAL_TTS_KEEP_HARAKAT", "1")
    tts.synthesize("مَرْحَبًا", "external:second", 1.0, tmp_path / "o.wav", tmp_path)
    assert SEEN[0]["body"]["input"] == "مَرْحَبًا"


def test_server_errors_become_readable_failures(server, tmp_path):
    with pytest.raises(RuntimeError, match="HTTP 401"):
        tts.synthesize("fail", "external:ar-voice", 1.0, tmp_path / "o.wav", tmp_path)
    with pytest.raises(RuntimeError, match="لم يُرجع صوتًا"):
        tts.synthesize("json", "external:ar-voice", 1.0, tmp_path / "o.wav", tmp_path)


def test_unreachable_server(tmp_path, monkeypatch):
    monkeypatch.setenv("EXTERNAL_TTS_URL", "http://127.0.0.1:9")
    monkeypatch.setenv("EXTERNAL_TTS_VOICES", "x")
    monkeypatch.setenv("EXTERNAL_TTS_TIMEOUT", "3")
    with pytest.raises(RuntimeError, match="تعذر الاتصال"):
        tts.synthesize("مرحبا", "external:x", 1.0, tmp_path / "o.wav", tmp_path)
