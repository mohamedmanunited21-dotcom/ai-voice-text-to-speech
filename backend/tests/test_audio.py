"""Synthetic tone simulates TTS only inside tests; no fake voice in application."""
import shutil
import subprocess
import time
import wave
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import audio
from app.main import app
from app.schemas import GenerateRequest


def test_endpoints():
    client = TestClient(app)
    assert client.get("/api/health").status_code == 200
    result = client.post("/api/diacritize", json={"text": "مرحبا بكم"})
    assert result.status_code == 200
    assert "text" in result.json()
    assert client.post("/api/style", json={"text": "المزارع في السودان"}).status_code == 200
    assert client.get("/api/assets").status_code == 200
    assert client.post("/api/generate", json={"text": ""}).status_code == 422


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="FFmpeg not installed")
def test_pipeline_audio_mixing(monkeypatch, tmp_path: Path):
    # Replace the TTS stage *within this test only* to independently validate
    # real wave concatenation, punctuation pauses, music ducking, and MP3 encoding.
    def test_synth(text, voice, speed, dest, work):
        subprocess.run([
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
            "sine=frequency=440:duration=0.4:sample_rate=24000", "-ac", "1", str(dest)
        ], check=True)
    monkeypatch.setattr(audio, "synthesize", test_synth)
    req = GenerateRequest(text="مرحبا بكم.\n\nأهلاً بالعالم!", music_id="music_ambient", effect_id="rain", sentence_pause_ms=100, paragraph_pause_ms=320)
    output = audio.render(req, tmp_path / "outputs")
    assert output["segments"] == 2
    assert output["duration_seconds"] >= 1.1
    assert (tmp_path / "outputs" / "final.mp3").stat().st_size > 1000
    with wave.open(str(tmp_path / "outputs" / "final.wav"), "rb") as w:
        assert w.getframerate() == 24000
        assert w.getnframes() > 20000


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="FFmpeg not installed")
def test_effect_without_music(monkeypatch, tmp_path):
    def tone(text, voice, speed, dest, work):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=550:duration=0.3", str(dest)], check=True)
    monkeypatch.setattr(audio, "synthesize", tone)
    req = GenerateRequest(text="مرحبا.", music_id="none", effect_id="wind")
    assert audio.render(req, tmp_path / "effect")["duration_seconds"] > 0.2


def _read_samples(path: Path):
    import array
    with wave.open(str(path), "rb") as w:
        data = array.array("h")
        data.frombytes(w.readframes(w.getnframes()))
        return data, w.getframerate()


def _rms(samples, start_s, end_s, rate):
    window = samples[int(start_s * rate):int(end_s * rate)]
    return (sum(x * x for x in window) / max(1, len(window))) ** 0.5


def _narration(path: Path, voiced_s: float, silent_s: float):
    """voiced_s of 300 Hz tone followed by silent_s of silence, 24 kHz mono."""
    subprocess.run([
        "ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=frequency=300:duration={voiced_s}:sample_rate=24000",
        "-f", "lavfi", "-i", f"anullsrc=r=24000:cl=mono", "-filter_complex",
        f"[1:a]atrim=0:{silent_s}[s];[0:a][s]concat=n=2:v=0:a=1[o]", "-map", "[o]", "-c:a", "pcm_s16le", str(path),
    ], check=True)
    return path


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="FFmpeg not installed")
def test_music_is_really_ducked_while_voice_speaks(tmp_path: Path):
    narration = _narration(tmp_path / "n.wav", 3, 3)
    # Same filter chain (and limiter latency) in both renders; only the music level differs.
    plain, with_music = tmp_path / "plain.wav", tmp_path / "music.wav"
    audio.mix(narration, GenerateRequest(text="x", music_id="music_ambient", music_gain=0), plain)
    audio.mix(narration, GenerateRequest(text="x", music_id="music_ambient", music_gain=0.4), with_music)
    base, rate = _read_samples(plain)
    mixed, _ = _read_samples(with_music)
    music = [m - b for m, b in zip(mixed, base)]  # isolates the music contribution
    during_voice = _rms(music, 1.0, 2.8, rate)    # after the attack, still speaking
    after_voice = _rms(music, 4.5, 5.9, rate)     # after the release, narration silent
    assert after_voice > 200, "music should be audible when nobody speaks"
    assert during_voice < after_voice * 0.6, (during_voice, after_voice)


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="FFmpeg not installed")
def test_effect_starts_at_requested_offset(tmp_path: Path):
    narration = _narration(tmp_path / "n.wav", 0.1, 3.9)  # near-silent narration isolates the effect
    out = tmp_path / "o.wav"
    audio.mix(narration, GenerateRequest(text="x", effect_id="rain", effect_gain=0.4, effect_offset_ms=2000), out)
    samples, rate = _read_samples(out)
    assert _rms(samples, 0.5, 1.9, rate) < 5, "effect must be silent before the offset"
    assert _rms(samples, 2.3, 3.9, rate) > 100, "effect must be audible after the offset"


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="FFmpeg not installed")
def test_music_and_effect_together(tmp_path: Path):
    narration = _narration(tmp_path / "n.wav", 1, 1)
    out = tmp_path / "o.wav"
    audio.mix(narration, GenerateRequest(text="x", music_id="music_hope", effect_id="birds", effect_offset_ms=500), out)
    assert out.stat().st_size > 10000


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="FFmpeg not installed")
def test_api_job_lifecycle_numbers_and_glossary(monkeypatch, tmp_path: Path):
    from app import main
    spoken = []

    def fake_synth(text, voice, speed, dest, work):
        spoken.append(text)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=0.3", "-ac", "1", str(dest)], check=True)

    monkeypatch.setattr(audio, "synthesize", fake_synth)
    monkeypatch.setattr(main, "available_voices", lambda: [{"id": "espeak:ar"}])
    client = TestClient(main.app)
    posted = client.post("/api/generate", json={"text": "عام 2026 سيسم.", "glossary": {"سيسم": "سِيسَم"}, "effect_offset_ms": 100})
    assert posted.status_code == 202
    job_id = posted.json()["job_id"]
    for _ in range(100):
        state = client.get(f"/api/jobs/{job_id}").json()
        if state["status"] in ("completed", "failed"):
            break
        time.sleep(0.1)
    assert state["status"] == "completed", state
    assert state["duration_seconds"] > 0 and state["segments"] == 1
    assert "2026" not in spoken[0] and "سِيسَم" in spoken[0]
    assert client.get(f"/api/download/{job_id}/mp3").status_code == 200
    assert client.post("/api/generate", json={"text": "x", "glossary": {"": "y"}}).status_code == 422
