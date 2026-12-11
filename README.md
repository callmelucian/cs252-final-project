# cs252-final-project

Official repository for the CS252 final project: prompt-guided navigation in lecture videos.
Upload lecture videos, let the backend segment them into slides (OCR, speech, figures,
embeddings), then search across the checked videos in natural language and jump to the
matching moments.

## Requirements

- **Python 3.12** for the backend. The Docker image uses `python:3.12-slim`, and the ML
  pins in `backend/requirements-ml.txt` (`paddlepaddle`, `paddleocr`, `av`) do not install
  on newer versions — create your local virtualenv with 3.12, not 3.13/3.14.
- Node.js 20+ for the frontend.
- Optional: an NVIDIA GPU (ASR/OCR fall back to CPU automatically) and a Gemini API key
  for verification.

## Run locally

```bash
# backend (from the repo root)
python3.12 -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r backend/requirements-base.txt             # + backend/requirements-ml.txt for real models
cp backend/.env.example backend/.env                     # USE_REAL_*=0 runs the light mock stages
cd backend && uvicorn main:app --reload --port 8000

# frontend (second terminal)
cd frontend && npm ci && npm run dev                     # http://localhost:5173, proxies /api to :8000
```

## Review a lecture

- Select **Lecture outline** from Search or Video Preview. **Review chapter** on a
  search result opens the chapter around that timestamp.
- The outline starts when opened for a video and shows progress in its panel.
  You can continue searching while the outline is built. It uses saved OCR text
  and timed ASR on CPU in the existing backend environment.
- Jump to a chapter or key moment from the outline. Signed-in users can adjust
  chapter titles and start times, merge chapters, and use **Add to notebook** to
  save selected moments in an existing or new notebook.

The outline needs no extra packages, model weights, or API keys. An already
processed video with usable OCR or ASR can be reviewed without uploading it again.
For newly processed lectures on CPU, set `ASR_DEVICE=cpu` and `OCR_DEVICE=cpu` in
`backend/.env`. The **AI model → None** setting also keeps the separate Notebook
study-note feature offline.

## Run with Docker Compose

```bash
docker compose up --build   # frontend on http://localhost:3000, backend on :8000 (CPU)

# with an NVIDIA GPU + NVIDIA Container Toolkit:
docker compose -f docker-compose.yml -f docker-compose.gpu.yml up --build
```

See `docs/docker-guide.md` for volumes, GPU use and environment overrides.

## Optional: chart processor

The team's `chart_processor/` adds chart/figure detection (and, with a vision-language model,
chart reading) to the figure stage, so chart content becomes searchable:

```bash
pip install -r backend/requirements-chart.txt            # local; Docker: INSTALL_CHART_PROCESSOR=1
USE_CHART_PROCESSOR=1                                    # in backend/.env (or the root .env for Docker)
CHART_EXTRACTOR_MODEL=none                               # or qwen2-vl / smol-vlm / deplot (weights in the HF cache)
```

Settings → Server Pipeline in the UI shows which engine every stage runs (real or mock).

## Tests

```bash
python -m pytest                          # backend, from the repo root (Python 3.12)
cd frontend && npx tsc --noEmit           # frontend type check (strict)
```

## Documentation

- `docs/api-documentation.md` — REST API reference
- `docs/high-level-architecture.md` — components and data flow
- `docs/pipeline-integration-guide.md`, `docs/pipeline-models-and-hyperparameters.md` — ingestion/retrieval pipeline
- `adr/` — architecture decision records
- `AGENT.md` — working agreement for AI agents and the AI-usage logging rules (`ai-usage/`)
