# Arabic AI Voice Studio — working local MVP

A local-first Arabic text-to-speech and basic audio mixing studio with an Arabic RTL interface.

## What is genuinely implemented?

- Arabic original text and separately editable vocalized text.
- Limited dictionary-based diacritization **with explicit warning**; optional CATT model adapter; user diacritics are preserved.
- Local/offline Arabic speech synthesis using **eSpeak NG**; low naturalness but actual Arabic audio output, not a mock.
- Voice variants and speed control; separate pauses after commas, sentences and paragraphs.
- Basic keyword-based style suggestion — it **does not modify emotion of the synthesized voice**.
- Five **original procedurally generated** background music/effect files; preview from browser.
- Real FFmpeg music ducking (sidechain compression) and full-length atmospheric effects.
- Genuine downloadable WAV and MP3, with progress polling and error states.
- Optional plug-in adapters for SILMA neural TTS and experimental edge-tts.
- Numbers (Latin/Arabic-Indic digits, decimals, thousands separators, `%`) are spoken as vocalized Arabic words. Counts use masculine forms and no gender agreement with the counted noun; values above 999 billion and numbers with leading zeros (phone numbers) are read digit by digit.
- A user pronunciation glossary (`word=vocalized form`) applied to diacritization and to rendering. It does not apply to words that already carry harakat, nor to CATT output.
- Effect start time in milliseconds (`effect_offset_ms`); the effect then loops until the end. Tests verify silence before the offset and real music ducking.
- Jobs are stored in SQLite (`OUTPUT_DIR/jobs.db`): they survive API restarts, unfinished jobs are marked failed after a restart, and finished jobs and their files expire after `JOB_TTL_HOURS` (default 24).

## Quick start (recommended): Docker Desktop

Requirements: Docker Desktop with Linux containers enabled, internet connection during first image build, about 2 GB of available disk space. On Windows, run from PowerShell.

```bash
# Unzip folder, and cd into it
cd arabic-ai-voice-studio
# Build and run both services
docker compose up --build
```

Open http://localhost:3000 in your browser.

Backend API documentation: http://localhost:8000/docs

Verify health: http://localhost:8000/api/health

**Security**: both services are bound to `127.0.0.1` and are intended for LOCAL DEVELOPMENT ONLY. This is not secure as a public internet app: there is no authentication, durable job queue, billing, content controls, or data retention policy.

## Alternative: run without Docker

Requires Python 3.11+, Node.js 22, FFmpeg and eSpeak NG installed (on Debian/Ubuntu `sudo apt install ffmpeg espeak-ng`).

Terminal A:

```bash
cd backend
python -m venv .venv
source .venv/bin/activate       # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Terminal B:

```bash
cd frontend
npm install
npm run dev
```

Go to http://localhost:3000. A local eSpeak NG installation is **required** for default voice options.

## Optional neural SILMA mode (advanced)

SILMA's official documentation: https://huggingface.co/silma-ai/silma-tts

SILMA is **not bundled** because neural model dependencies/weights are large, and a legitimate reference voice recording is required. On a suitably provisioned machine, install the model package and configure:

```bash
pip install silma-tts
export ENABLE_SILMA_TTS=1
export SILMA_REF_FILE=/absolute/path/to/consented-arabic-reference.wav
export SILMA_REF_TEXT='النسخ الدقيق لما قيل في التسجيل المرجعي.'
```

The file must be a voice reference you own or have explicit permission to use. The app lists the neural voice only when the optional module and reference are available. This adapter has **not** been integration-tested in the distributed lightweight setup; consult the SILMA documentation for reference format/hardware.

If testing with Docker, customize the backend image and mount the reference file deliberately; the default Docker image does not install SILMA.

## Optional context-aware tashkeel (advanced)

```bash
pip install catt-tashkeel
export DIACRITIZER=catt
```

CATT may require model downloads according to its README: https://github.com/abjadai/catt . The default remains the **limited** small dictionary. This adapter is optional and not verified in the default Docker build. Previously vocalized paragraphs are preserved.

## Optional experimental online voice testing (NOT commercial production)

The third-party `edge-tts` Python package can be installed explicitly (`pip install edge-tts`), and enabled by `ENABLE_EDGE_TTS=1`. It uses an online consumer voice service, can break without notice, and does **not** provide a commercial TTS service agreement. Use an officially licensed provider for a commercial public site. Do not confuse the unrelated edge-tts.com website with Microsoft's official paid Azure Speech terms.

## External TTS server (OpenAI-compatible)

Any server that implements `POST {EXTERNAL_TTS_URL}/v1/audio/speech` with the OpenAI request shape (`model`, `input`, `voice`, `response_format`, `speed`) can be used as a voice, so a better neural engine can be swapped in without changing this app.

```bash
export EXTERNAL_TTS_URL=http://127.0.0.1:3900     # empty = disabled
export EXTERNAL_TTS_VOICES=voice1,voice2          # one entry per voice shown in the UI
export EXTERNAL_TTS_MODEL=tts-1                   # optional
export EXTERNAL_TTS_API_KEY=...                   # optional bearer token
```

- Voices appear as `external:<name>`. The server is not contacted until you generate audio.
- Arabic diacritics are removed from the text sent to the server (neural models usually read unvocalized text more naturally). Set `EXTERNAL_TTS_KEEP_HARAKAT=1` to send them.
- Errors from the server (HTTP errors, non-audio replies, unreachable host) are shown as readable job failures.
- From Docker, use `http://host.docker.internal:PORT` for a server running on your PC.
- Tested only against a local fake server that follows this request shape. It has **not** been tested against VoiceStudio or any real product: check that the engine you choose accepts this request and speaks Arabic well, and respect its license and terms. If you point the app at a third-party cloud service, your text is sent to it.

## Rendering behavior

Each punctuation-delimited sentence or clause (when punctuation is followed by whitespace) and each paragraph is rendered individually, concatenated with the chosen silence length, then music is automatically ducked beneath narration using FFmpeg `sidechaincompress`. Effects repeat as a low-level ambience over the whole recording; event-level placement/multitrack editing is a later milestone.

Changing the waveform in the interface is **not** supported yet. The timeline-looking strip is an illustrative indicator rather than an actual editor.

## Run tests

```bash
cd backend
pip install pytest httpx
python ../scripts/generate_assets.py  # only if assets are missing
pytest -q
```

Tests use synthesized **test tones in place of TTS** to verify the audio mixing/FFmpeg pipeline in isolation. They do not constitute a quality benchmark of real Arabic speech.

## Architecture

```text
Browser / Next.js (Arabic RTL)
         |
         v
FastAPI REST endpoints — health, diacritization, direction, voices, assets, jobs
         |
         +--> limited diacritization (+ optional CATT)
         +--> keyword-based style recommendation
         +--> TTS provider (local eSpeak NG by default)
         +--> sentence/paragraph silence stitching
         +--> FFmpeg narration + ducked music + optional ambient effects
         +--> /api/download/{job_id}/wav or mp3
```

Jobs execute in a bounded local thread pool; their state is kept in SQLite under OUTPUT_DIR and expires after `JOB_TTL_HOURS`. There are no stored user accounts/projects at this stage. Do not expose publicly without hardening.

## Known limitations / next engineering milestones

1. Improve naturalness using consented SILMA voices or a paid official API and conduct actual Arabic listening benchmarks.
2. Expand the diacritizer, correct number/date normalization, and add manual pronunciation dictionary.
3. Add true semantic intent/SSML/voice direction only for providers which support the requested control.
4. Add precise word-to-sound timestamp alignment and individually positioned sound effects.
5. Add a real multitrack waveform editor, project persistence, auth, rate limiting, maintenance tasks, and audit logs.
6. Proper license metadata and allowed-use checking for third-party libraries before new tracks are distributed.

The app is an MVP, not a feature-complete professional DAW or commercial TTS SaaS.

## Package security note (October 2026)

The frontend specifies Next.js 15.5.28 to include October 2026 security fixes and React 19.1.7. See https://github.com/vercel/next.js/releases for future patched versions, and run `npm audit` before any deployment.

The installed eSpeak NG CLI is GPLv3-or-later; comply with relevant license obligations if redistributing binary images. See https://github.com/espeak-ng/espeak-ng .
