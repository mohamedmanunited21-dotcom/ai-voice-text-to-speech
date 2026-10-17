"""Live smoke test: requires *running* local services and a real eSpeak NG backend."""
import json
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

BASE = "http://localhost:8000"


def fetch(path, data=None):
    payload = json.dumps(data, ensure_ascii=False).encode("utf-8") if data is not None else None
    req = Request(BASE + path, data=payload, headers={"Content-Type": "application/json"} if data is not None else {})
    with urlopen(req, timeout=20) as result:
        return json.loads(result.read().decode("utf-8"))


def main():
    health = fetch("/api/health")
    print("Health:", health)
    if not (health["ffmpeg"] and health["espeak_ng"]):
        raise SystemExit("Backend is missing FFmpeg or eSpeak NG")
    job = fetch("/api/generate", {"text": "مرحبًا بكم في استوديو الصوت العربي. هذه تجربة صوتية حقيقية.", "voice": "espeak:ar", "music_id": "music_ambient", "effect_id": "birds"})
    print("Job:", job["job_id"])
    for i in range(80):
        state = fetch("/api/jobs/" + job["job_id"])
        if state["status"] == "completed":
            print("OK: real speech render is available, duration:", state["duration_seconds"])
            for ext, magic in [("wav", b"RIFF"), ("mp3", None)]:
                with urlopen(BASE+"/api/download/"+job["job_id"]+"/"+ext, timeout=30) as resp:
                    data = resp.read()
                if len(data) < 1000 or (magic and not data.startswith(magic)):
                    raise SystemExit("Invalid output " + ext)
                print(ext, "bytes:", len(data))
            return
        if state["status"] == "failed":
            raise SystemExit("FAILED: " + str(state.get("error")))
        time.sleep(1)
    raise SystemExit("Timed out waiting for real speech")


if __name__ == "__main__":
    main()
