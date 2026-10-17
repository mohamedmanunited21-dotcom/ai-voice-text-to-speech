from pathlib import Path
import subprocess
import tempfile
import wave

from .schemas import GenerateRequest
from .nlp import apply_glossary, normalize_numbers, split_passages
from .tts import synthesize

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
ASSET_CATALOG = [
    {"id": "music_ambient", "label": "خلفية سينمائية هادئة", "kind": "music", "file": "music_ambient.wav"},
    {"id": "music_hope", "label": "خلفية تفاؤل هادئة", "kind": "music", "file": "music_hope.wav"},
    {"id": "rain", "label": "صوت مطر", "kind": "effect", "file": "rain.wav"},
    {"id": "wind", "label": "رياح خفيفة", "kind": "effect", "file": "wind.wav"},
    {"id": "birds", "label": "زقزقة اصطناعية", "kind": "effect", "file": "birds.wav"},
]
ASSET_MAP = {a["id"]: a for a in ASSET_CATALOG}


def run(cmd: list[str], timeout: int = 120) -> None:
    process = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if process.returncode != 0:
        raise RuntimeError(f"فشلت معالجة FFmpeg: {process.stderr[-900:]}")


def normalize_audio(src: Path, dst: Path) -> None:
    run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(src), "-ac", "1", "-ar", "24000", "-c:a", "pcm_s16le", str(dst)])


def make_silence(path: Path, milliseconds: int) -> None:
    count = int(24000 * milliseconds / 1000)
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(24000)
        wav.writeframes(b"\0\0" * count)


def concat_audio(pieces: list[Path], dst: Path) -> None:
    # Generate ffconcat file within controlled temp directory (never user supplied paths).
    concat_file = dst.parent / "concat.txt"
    concat_file.write_text("ffconcat version 1.0\n" + "".join(f"file '{p.name}'\n" for p in pieces), encoding="utf-8")
    run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "1", "-i", str(concat_file), "-c:a", "pcm_s16le", str(dst)])


def mix(narration: Path, req: GenerateRequest, output: Path) -> None:
    music = ASSET_MAP.get(req.music_id) if req.music_id != "none" else None
    effect = ASSET_MAP.get(req.effect_id) if req.effect_id != "none" else None
    if req.music_id != "none" and (music is None or music["kind"] != "music"):
        raise ValueError("موسيقى غير معروفة")
    if req.effect_id != "none" and (effect is None or effect["kind"] != "effect"):
        raise ValueError("مؤثر غير معروف")
    if not music and not effect:
        normalize_audio(narration, output)
        return
    command = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(narration)]
    filters = ["[0:a]aformat=sample_rates=24000:channel_layouts=mono,asplit=2[voice][key]" if music else "[0:a]aformat=sample_rates=24000:channel_layouts=mono[voice]"]
    streams = ["[voice]"]
    idx = 1
    if music:
        command += ["-stream_loop", "-1", "-i", str(ASSETS / music["file"])]
        filters.append(f"[{idx}:a]aformat=sample_rates=24000:channel_layouts=mono,volume={req.music_gain}[bg]")
        filters.append("[bg][key]sidechaincompress=threshold=0.015:ratio=12:attack=20:release=450[ducked]")
        streams.append("[ducked]")
        idx += 1
    if effect:
        command += ["-stream_loop", "-1", "-i", str(ASSETS / effect["file"])]
        delay = f"adelay={req.effect_offset_ms}:all=1," if req.effect_offset_ms else ""
        filters.append(f"[{idx}:a]aformat=sample_rates=24000:channel_layouts=mono,{delay}volume={req.effect_gain}[fx]")
        streams.append("[fx]")
    filters.append("".join(streams) + f"amix=inputs={len(streams)}:duration=first:dropout_transition=0:normalize=0,alimiter=limit=0.95[out]")
    command += ["-filter_complex", ";".join(filters), "-map", "[out]", "-c:a", "pcm_s16le", "-ar", "24000", "-ac", "1", "-shortest", str(output)]
    run(command, timeout=180)


def render(req: GenerateRequest, out_folder: Path) -> dict:
    out_folder.mkdir(parents=True, exist_ok=True)
    passages = split_passages(apply_glossary(normalize_numbers(req.text), req.glossary))
    if not passages:
        raise ValueError("النص فارغ")
    if len(passages) > 35:
        raise ValueError("قسّم النص إلى مشاريع أصغر (35 مقطعًا بحد أقصى)")
    with tempfile.TemporaryDirectory(prefix="voice-render-") as td:
        temp = Path(td)
        pieces = []
        for i, (text, pause_kind) in enumerate(passages):
            raw = temp / f"raw{i:03}.wav"
            normalized = temp / f"v{i:03}.wav"
            synthesize(text, req.voice, req.speed, raw, temp)
            normalize_audio(raw, normalized)
            pieces.append(normalized)
            ms = {"paragraph": req.paragraph_pause_ms, "sentence": req.sentence_pause_ms, "comma": req.comma_pause_ms}.get(pause_kind, 0)
            if ms:
                silence = temp / f"s{i:03}.wav"
                make_silence(silence, ms)
                pieces.append(silence)
        narration = temp / "narration.wav"
        concat_audio(pieces, narration)
        wav = out_folder / "final.wav"
        mix(narration, req, wav)
        run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(wav), "-codec:a", "libmp3lame", "-b:a", "192k", str(out_folder / "final.mp3")])
        with wave.open(str(wav), "rb") as f:
            duration = round(f.getnframes() / f.getframerate(), 2)
        return {"duration_seconds": duration, "segments": len(passages)}
