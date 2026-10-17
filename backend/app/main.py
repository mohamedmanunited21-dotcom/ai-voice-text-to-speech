"""Local-development MVP. No authentication: never expose publicly unchanged."""
from pathlib import Path
import os
import shutil
import uuid
from concurrent.futures import ThreadPoolExecutor

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from .audio import ASSET_CATALOG, ASSETS, render
from .jobs import JobStore
from .nlp import diacritize, suggest_style
from .schemas import GenerateRequest, TextPayload
from .tts import available_voices

app = FastAPI(title="Arabic AI Voice Studio API", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=[os.getenv("FRONTEND_ORIGIN", "http://localhost:3000")], allow_credentials=False, allow_methods=["GET", "POST"], allow_headers=["Content-Type"])
DATA = Path(os.getenv("OUTPUT_DIR", "/tmp/voice-studio-outputs"))
DATA.mkdir(parents=True, exist_ok=True)
EXECUTOR = ThreadPoolExecutor(max_workers=2)
JOBS = JobStore(DATA, ttl_seconds=int(float(os.getenv("JOB_TTL_HOURS", "24")) * 3600))


@app.get("/api/health")
def health():
    return {"status": "ok", "ffmpeg": shutil.which("ffmpeg") is not None, "espeak_ng": shutil.which("espeak-ng") is not None, "voices": len(available_voices())}


@app.get("/api/voices")
def voices():
    return {"voices": available_voices()}


@app.get("/api/assets")
def assets():
    return {"assets": [{"id": x["id"], "label": x["label"], "kind": x["kind"], "license": "Project-generated audio; CC0 dedication", "origin": "procedural"} for x in ASSET_CATALOG]}


@app.get("/api/assets/{asset_id}/preview")
def preview_asset(asset_id: str):
    asset = next((x for x in ASSET_CATALOG if x["id"] == asset_id), None)
    if not asset or not (ASSETS / asset["file"]).is_file():
        raise HTTPException(404, "العنصر غير موجود")
    return FileResponse(ASSETS / asset["file"], media_type="audio/wav")


@app.post("/api/diacritize")
def diacritize_endpoint(payload: TextPayload):
    return diacritize(payload.text, payload.glossary)


@app.post("/api/style")
def style_endpoint(payload: TextPayload):
    return suggest_style(payload.text)


def _worker(job_id: str, payload: GenerateRequest):
    try:
        JOBS.update(job_id, "processing")
        result = render(payload, DATA / job_id)
        JOBS.update(job_id, "completed", duration_seconds=result["duration_seconds"], segments=result["segments"])
    except Exception as exc:
        JOBS.update(job_id, "failed", error=str(exc)[:350])


@app.post("/api/generate", status_code=202)
def generate(payload: GenerateRequest):
    if not available_voices():
        raise HTTPException(503, "لا يوجد محرك صوت مجهز. ثبّت eSpeak NG أو فعّل موصلًا آخر.")
    if payload.voice not in {v["id"] for v in available_voices()}:
        raise HTTPException(422, "الصوت المختار غير متاح")
    if payload.music_id not in ("none", "music_ambient", "music_hope") or payload.effect_id not in ("none", "rain", "wind", "birds"):
        raise HTTPException(422, "اختيار موسيقى أو مؤثر غير صالح")
    JOBS.purge_expired()
    jid = str(uuid.uuid4())
    if not JOBS.create_if_capacity(jid, limit=2):
        raise HTTPException(429, "هناك عمليتان قيد التنفيذ. حاول مجددًا بعد اكتمالهما.")
    EXECUTOR.submit(_worker, jid, payload)
    return {"job_id": jid, "status": "queued"}


@app.get("/api/jobs/{job_id}")
def get_job(job_id: uuid.UUID):
    record = JOBS.get(str(job_id))
    if not record:
        raise HTTPException(404, "العملية غير موجودة")
    return {"job_id": str(job_id), **record}


@app.get("/api/jobs/{job_id}/preview")
def preview_job(job_id: uuid.UUID):
    job = JOBS.get(str(job_id))
    if not job or job["status"] != "completed":
        raise HTTPException(404, "التسجيل غير جاهز")
    path = DATA / str(job_id) / "final.mp3"
    if not path.is_file():
        raise HTTPException(404, "التسجيل غير موجود")
    return FileResponse(path, media_type="audio/mpeg", content_disposition_type="inline")


@app.get("/api/download/{job_id}/{format}")
def download(job_id: uuid.UUID, format: str):
    if format not in ("wav", "mp3"):
        raise HTTPException(400, "الصيغة غير مدعومة")
    job = JOBS.get(str(job_id))
    if not job or job["status"] != "completed":
        raise HTTPException(404, "الملف غير جاهز")
    path = DATA / str(job_id) / f"final.{format}"
    if not path.is_file():
        raise HTTPException(404, "الملف غير موجود")
    return FileResponse(path, media_type="audio/wav" if format == "wav" else "audio/mpeg", filename=f"arabic-voice-{str(job_id)[:8]}.{format}")
