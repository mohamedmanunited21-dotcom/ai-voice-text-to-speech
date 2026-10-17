# Build context is the repository root (see docker-compose.yml).
FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends espeak-ng ffmpeg && rm -rf /var/lib/apt/lists/*
WORKDIR /srv
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/app ./app
# The sample music/effects are generated at build time; WAV files are not stored in git.
COPY scripts/generate_assets.py /tmp/generate_assets.py
RUN ASSET_DIR=/srv/assets python /tmp/generate_assets.py && rm /tmp/generate_assets.py
ENV PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
