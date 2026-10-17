"""Honest TTS adapters: local eSpeak NG, optional SILMA, online demo Edge, and an external OpenAI-compatible server."""
import asyncio
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

HARAKAT = re.compile(r"[\u064b-\u0652\u0670]")

ESPEAK_VOICES = [
    {"id": "espeak:ar", "label": "عربي أساسي (محلي)", "provider": "espeak", "natural": False},
    {"id": "espeak:ar+m3", "label": "عربي — طبقة صوت منخفضة (محلي)", "provider": "espeak", "natural": False},
    {"id": "espeak:ar+f3", "label": "عربي — طبقة صوت مرتفعة (محلي)", "provider": "espeak", "natural": False},
]
EDGE_VOICES = [
    {"id": "edge:ar-SA-ZariyahNeural", "label": "السعودية — زارية (اتصال تجريبي)", "provider": "edge", "natural": True},
    {"id": "edge:ar-EG-SalmaNeural", "label": "مصر — سلمى (اتصال تجريبي)", "provider": "edge", "natural": True},
]
SILMA_VOICES = [{"id": "silma:reference", "label": "SILMA — صوت مرجعي مرخص", "provider": "silma", "natural": True}]


def _external_base() -> str | None:
    """EXTERNAL_TTS_URL must be an http(s) URL; anything else disables the provider."""
    url = os.getenv("EXTERNAL_TTS_URL", "").strip().rstrip("/")
    parsed = urlparse(url)
    return url if parsed.scheme in ("http", "https") and parsed.netloc else None


def _external_voices() -> list[dict]:
    if not _external_base():
        return []
    names = [v.strip() for v in os.getenv("EXTERNAL_TTS_VOICES", "default").split(",") if v.strip()]
    return [{"id": f"external:{n}", "label": f"خادم خارجي — {n}", "provider": "external", "natural": True} for n in names]


def _synthesize_external(text: str, voice: str, speed: float, wav_path: Path) -> None:
    """POST {EXTERNAL_TTS_URL}/v1/audio/speech (OpenAI-compatible); the reply bytes are saved as-is.

    The file keeps a .wav name even if the server returns mp3: FFmpeg detects the real format.
    """
    if os.getenv("EXTERNAL_TTS_KEEP_HARAKAT") != "1":
        text = HARAKAT.sub("", text)  # neural models read unvocalized Arabic more naturally
    payload = {
        "model": os.getenv("EXTERNAL_TTS_MODEL", "tts-1"), "input": text, "voice": voice,
        "response_format": "wav", "speed": round(min(4.0, max(0.25, speed)), 2),
    }
    headers = {"Content-Type": "application/json"}
    if os.getenv("EXTERNAL_TTS_API_KEY"):
        headers["Authorization"] = f"Bearer {os.environ['EXTERNAL_TTS_API_KEY']}"
    request = Request(f"{_external_base()}/v1/audio/speech", data=json.dumps(payload, ensure_ascii=False).encode("utf-8"), headers=headers, method="POST")
    try:
        with urlopen(request, timeout=float(os.getenv("EXTERNAL_TTS_TIMEOUT", "120"))) as response:
            content_type = response.headers.get("Content-Type", "")
            body = response.read()
    except HTTPError as exc:
        detail = exc.read(300).decode("utf-8", "replace")
        raise RuntimeError(f"الخادم الخارجي رفض الطلب (HTTP {exc.code}): {detail}") from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise RuntimeError(f"تعذر الاتصال بالخادم الخارجي ({type(exc).__name__}). تحقق من EXTERNAL_TTS_URL وأن الخادم يعمل.") from exc
    if "json" in content_type.lower() or "text" in content_type.lower():
        raise RuntimeError(f"الخادم الخارجي لم يُرجع صوتًا: {body[:300].decode('utf-8', 'replace')}")
    wav_path.write_bytes(body)


def available_voices() -> list[dict]:
    voices = ESPEAK_VOICES.copy() if shutil.which("espeak-ng") else []
    if os.getenv("ENABLE_EDGE_TTS") == "1":
        try:
            import edge_tts  # noqa: F401
            voices += EDGE_VOICES
        except ImportError:
            pass
    if os.getenv("ENABLE_SILMA_TTS") == "1" and os.getenv("SILMA_REF_FILE"):
        try:
            import silma_tts  # noqa: F401
            if Path(os.environ["SILMA_REF_FILE"]).is_file() and os.getenv("SILMA_REF_TEXT"):
                voices += SILMA_VOICES
        except ImportError:
            pass
    return voices + _external_voices()


def synthesize(text: str, voice_id: str, speed: float, wav_path: Path, work: Path) -> None:
    if voice_id not in {v["id"] for v in available_voices()}:
        raise ValueError("الصوت غير متاح على هذا الخادم. راجع قائمة الأصوات وإعداداتها.")
    if voice_id.startswith("espeak:"):
        source = work / "tts_input.txt"
        source.write_text(text, encoding="utf-8")
        subprocess.run(
            ["espeak-ng", "-v", voice_id.split(":", 1)[1], "-s", str(int(155 * speed)), "-b", "1", "-f", str(source), "-w", str(wav_path)],
            check=True, capture_output=True, text=True, timeout=120,
        )
    elif voice_id.startswith("external:"):
        _synthesize_external(text, voice_id.split(":", 1)[1], speed, wav_path)
    elif voice_id.startswith("edge:"):
        import edge_tts
        output = work / "speech.mp3"
        rate = round((speed - 1) * 100)
        asyncio.run(edge_tts.Communicate(text, voice=voice_id[5:], rate=f"{rate:+d}%").save(str(output)))
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(output), "-ac", "1", "-ar", "24000", str(wav_path)], check=True, timeout=120)
    elif voice_id == "silma:reference":
        # Explicit consent for the supplied reference is required in deployment policy.
        from silma_tts.api import SilmaTTS
        model = SilmaTTS()
        model.infer(ref_file=os.environ["SILMA_REF_FILE"], ref_text=os.environ["SILMA_REF_TEXT"], gen_text=text, file_wave=str(wav_path), speed=speed)
    if not wav_path.exists() or wav_path.stat().st_size < 100:
        raise RuntimeError("لم يتم توليد ملف صوت صالح")
