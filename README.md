# 🎬 AI Video Pipeline

> Enter a topic → click Generate → get a narrated, stock-media short video.

A portfolio-ready MVP that chains **Gemini AI → ElevenLabs → Pexels → MoviePy**
into a single web app. Built with FastAPI (Python) and vanilla JS.
Works fully in **mock mode** (no API keys needed) to demo the UI and pipeline.

---

## Architecture

```mermaid
flowchart TD
    A["🌐 Browser\nlocalhost:8000"] -->|"POST /api/generate-video"| B["⚡ FastAPI"]
    B -->|"Create job"| C[("🗃 SQLite\nvideo_pipeline.db")]
    B -->|"Run in thread"| D["🔄 Pipeline Worker"]

    D -->|"status: scripting"| C
    D -->|"Generate script JSON"| E["🤖 Gemini AI\ngemini-1.5-flash"]
    E -->|"title + scenes"| D

    D -->|"status: audio"| C
    D -->|"Text-to-speech"| F["🎙 ElevenLabs API"]
    F -->|"MP3 voiceover"| D

    D -->|"status: media"| C
    D -->|"Search stock clips"| G["📹 Pexels API"]
    G -->|"MP4 / JPG files"| D

    D -->|"status: rendering"| C
    D -->|"Compose video"| H["🎬 MoviePy"]
    H -->|"MP4 output"| I["📁 /outputs/"]

    D -->|"status: completed"| C
    A -->|"Poll every 2 s"| B
    A -->|"Stream video"| I

    style A fill:#5b8dee,color:#fff
    style B fill:#7c3aed,color:#fff
    style D fill:#059669,color:#fff
    style E fill:#d97706,color:#fff
    style F fill:#db2777,color:#fff
    style G fill:#dc2626,color:#fff
    style H fill:#0891b2,color:#fff
    style C fill:#374151,color:#fff
    style I fill:#374151,color:#fff
```

---

## Project structure

```
ai-video-pipeline/
├── app/
│   ├── main.py                  # FastAPI routes + pipeline runner
│   ├── config.py                # Environment variable loader
│   ├── database.py              # SQLAlchemy / SQLite setup
│   ├── models.py                # DB model + Pydantic schemas
│   └── services/
│       ├── gemini_service.py    # Script generation (Gemini)
│       ├── elevenlabs_service.py# Voiceover (ElevenLabs TTS)
│       ├── pexels_service.py    # Stock media download (Pexels)
│       ├── renderer_service.py  # Video rendering (MoviePy + swap interface)
│       └── cost_service.py      # Per-video cost estimator
│   └── static/
│       ├── index.html           # Single-page frontend
│       ├── styles.css           # Dark-theme stylesheet
│       └── app.js               # Polling, progress UI, video player
├── outputs/                     # Generated MP3 / MP4 / image files
├── requirements.txt
├── .env.example                 # Copy → .env and fill in your keys
└── README.md
```

---

## Required API keys

| Service | Purpose | Free tier | Get key |
|---------|---------|-----------|---------|
| **Google Gemini** | Script + scene generation | Yes (generous) | [aistudio.google.com](https://aistudio.google.com/app/apikey) |
| **ElevenLabs** | Text-to-speech voiceover | 10 k chars/mo | [elevenlabs.io](https://elevenlabs.io) → Settings → API Key |
| **Pexels** | Stock video / photo search | Free (unlimited) | [pexels.com/api](https://www.pexels.com/api/) |

> **No keys?** Set `MOCK_MODE=true` in `.env` and the pipeline still runs
> end-to-end — Gemini returns a sample script, audio is skipped, and the
> renderer uses solid-colour backgrounds. Great for demos.

---

## Setup

### 1. Clone / download the project

```bash
cd ~/ai-video-pipeline
```

### 2. Create a Python virtual environment

```bash
python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

> **Note:** `imageio-ffmpeg` bundles FFmpeg automatically — no system install needed.

### 4. Configure environment variables

```bash
cp .env.example .env
# Open .env and paste your API keys
```

Minimum viable `.env` (mock mode — no keys required):

```env
MOCK_MODE=true
```

Full `.env` with real API keys:

```env
MOCK_MODE=false
GEMINI_API_KEY=AIza...
ELEVENLABS_API_KEY=sk_...
PEXELS_API_KEY=...
```

### 5. Run the app

```bash
uvicorn app.main:app --reload --port 8000
```

Open **http://localhost:8000** in your browser.

---

## Using the app

1. Type a topic in the text area (e.g. *"The science of black holes"*)
2. Choose tone, duration, and voice
3. Click **Generate Video**
4. Watch the 5-step pipeline progress bar update in real time
5. The generated script appears while rendering continues
6. Preview and **download your MP4** when done

---

## Sample prompts to test

| Topic | Tone | Duration |
|-------|------|----------|
| `The future of remote work` | Inspiring | 60 s |
| `How neural networks learn` | Educational | 90 s |
| `Why sleep matters for performance` | Informative | 60 s |
| `The rise of electric vehicles` | Dramatic | 60 s |
| `Daily habits of top CEOs` | Casual | 30 s |

---

## Cost estimates per video

| Component | Cost |
|-----------|------|
| Gemini (script) | ~$0.001 |
| ElevenLabs (voiceover) | ~$0.22 |
| Infrastructure (local/Lambda) | ~$0.017 |
| Video render (local MoviePy) | $0.00 |
| Video render (Creatomate/Shotstack) | $6.40 – $12.80 |
| **Total (local render)** | **~$0.24** |
| **Total (cloud render)** | **~$6.64 – $13.04** |

---

## Swapping the renderer

`renderer_service.py` exposes a `BaseRenderer` abstract class with one method:

```python
def render(script_data, audio_path, media_files, job_id, total_duration) -> str:
    ...  # return path to output MP4
```

To add a cloud renderer:

1. Create `app/services/creatomate_renderer.py` that extends `BaseRenderer`
2. Add `elif renderer_type == "creatomate": return CreatomateRenderer()` in `get_renderer()`
3. Set `RENDERER=creatomate` in `.env`

No other code changes needed.

---

## API reference

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/api/generate-video` | Start a new job |
| `GET`  | `/api/jobs` | List recent jobs |
| `GET`  | `/api/jobs/{job_id}` | Get job status + paths |
| `GET`  | `/outputs/{filename}` | Stream a generated file |

Interactive docs: **http://localhost:8000/docs**

---

## Future improvements

### Cloud infrastructure
- **AWS Lambda** — run the pipeline serverlessly (use container image for MoviePy)
- **AWS Step Functions** — orchestrate each pipeline stage independently
- **AWS SQS** — decouple job submission from processing for scale
- **DynamoDB** — replace SQLite for multi-region job storage
- **S3** — store outputs; set `USE_S3=true` + AWS credentials in `.env`

### Better rendering
- **Creatomate** — professional template-based rendering via API
- **Shotstack** — timeline-based cloud rendering, great for captions
- **Runway Gen-3** — AI-generated video clips instead of stock footage
- **Google Veo** — Gemini-native video generation for each scene

### Distribution
- **Auto-post to LinkedIn** — via LinkedIn API after render
- **Auto-post to TikTok** — via TikTok for Developers API
- **Auto-post to YouTube** — via YouTube Data API v3
- **Scheduling** — add a `publish_at` field and use APScheduler

### Quality
- **Per-scene TTS** — call ElevenLabs once per scene for tighter sync
- **Whisper captions** — auto-generate burn-in subtitles from the audio
- **B-roll matching** — use a vision model to score which Pexels clip best matches the scene
- **Music bed** — add background music from Epidemic Sound or Pixabay
