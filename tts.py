"""Honest TTS adapters: local eSpeak NG, optional SILMA and online demo Edge."""
import asyncio
import os
from pathlib import Path
import shutil
import subprocess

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
    return voices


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
