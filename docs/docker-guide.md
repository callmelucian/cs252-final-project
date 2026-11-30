# Docker Deployment & Usage Guide

This guide describes how to run and manage the frontend and backend services using Docker and Docker Compose.

---

## 1. Prerequisites

Before running the containers, ensure you have:
- [Docker Desktop](https://www.docker.com/products/docker-desktop/) installed and running.
- Docker Compose v2 (bundled by default with modern Docker Desktop).
- Minimum recommended hardware: 4 GB available RAM (for Python ML/Vision package building); 16 GB+ and several GB of disk for the real ML models (PaddleX cache alone is ~3–4 GB).
- Optional, for GPU acceleration: an NVIDIA GPU with the NVIDIA Container Toolkit (Docker Desktop + WSL2 on Windows). The default stack runs on CPU; see [GPU](#5-gpu-reservation).

Verify your installation:
```bash
docker --version
docker compose version
```

---

## 2. Architecture Overview

```text
                  +--------------------------+
                  |  User Browser (Port 3000)|
                  +------------+-------------+
                               |
                               v
                  +--------------------------+
                  |    Frontend (Nginx)      |
                  |     Container: 80        |
                  +------------+-------------+
                               |
         /api/*, /docs, etc.   |  (Internal Docker Network)
                               v
                  +--------------------------+
                  |    Backend (FastAPI)     |
                  |    Container: 8000       |
                  +--------------------------+
```

- **Frontend Container (`lecture_nav_frontend`)**:
  - Multi-stage build (Node.js 22 alpine builder $\rightarrow$ Alpine Nginx runner).
  - Serves static assets on port `3000` (mapped from container port `80`).
  - Automatically reverse-proxies `/api/`, `/docs`, and `/openapi.json` to the backend.
- **Backend Container (`lecture_nav_backend`)**:
  - Python 3.12-slim base image with `ffmpeg`, `libgl1`, and OpenCV system dependencies.
  - Exposes port `8000`, published on `127.0.0.1` only: the API has no authentication, so other
    machines on the network cannot reach it directly (the frontend proxies `/api` over the Docker network).
  - Runs a single uvicorn worker on purpose. Ingestion jobs run inside that process, and at startup
    every unfinished job is marked failed, so more workers (or two backends on one database) would
    fail each other's jobs.
  - Persists the SQLite database, uploads, keyframes, vector indices and the model cache via host volume mounts.
  - Media paths in SQLite are stored relative to the uploads/keyframes folders, so the same `backend/` data works both from a Windows host run and inside the container.

---

## 3. Quick Start

### 3.1 Start Services
To build and start both the backend and frontend in the background:

```bash
docker compose up -d --build
```

### 3.2 Access the Application
Once the containers are up:
- **Frontend App**: [http://localhost:3000](http://localhost:3000)
- **Backend API Direct**: [http://localhost:8000](http://localhost:8000)
- **Interactive API Docs (Swagger UI)**:
  - Through Frontend Proxy: [http://localhost:3000/docs](http://localhost:3000/docs)
  - Direct Backend: [http://localhost:8000/docs](http://localhost:8000/docs)

---

## 4. Useful Docker Commands

### Check Status & Logs
```bash
# View running containers
docker compose ps

# View combined logs in real-time
docker compose logs -f

# View backend logs only
docker compose logs -f backend

# View frontend logs only
docker compose logs -f frontend
```

### Stop Services
```bash
# Stop and remove containers and network (preserves volumes)
docker compose down

# Stop containers without removing them
docker compose stop

# Restart containers
docker compose restart
```

### Rebuilding After Changes
When modifying dependencies (`package.json`, `requirements.txt`) or Dockerfiles:
```bash
docker compose up -d --build
```

---

## 5. Storage, GPU & Configuration

### 5.1 Volumes

The `docker-compose.yml` mounts host folders under `backend/` to persist files across container restarts:

| Host Path | Container Path | Purpose |
| :--- | :--- | :--- |
| `backend/data/` | `/app/data` | SQLite database (`lecture_nav.db`), canonical `metadata/` JSON, `logs/` |
| `backend/uploads/` | `/app/uploads` | Uploaded raw video files |
| `backend/keyframes/` | `/app/keyframes` | Extracted slide keyframes (`<video_id>/<job_id>/seg_NNN.jpg`; one folder per ingestion run) |
| `backend/indices/` | `/app/indices` | Per-video FAISS + BM25 indices |
| `backend/cache/` | `/app/cache` | PaddleOCR/PaddleX model cache (`PADDLE_PDX_CACHE_HOME=/app/cache/paddlex`), so models are downloaded once |
| `backend/media/` | `/app/media` | Reserved; not used by the current code |

These directories are ignored by git in `.gitignore` to prevent committing heavy binaries.

<a id="5-gpu-reservation"></a>
### 5.2 GPU (optional)

`docker-compose.yml` runs on any machine: it reserves no GPU. To give the backend the host's NVIDIA
GPUs, add the override file `docker-compose.gpu.yml`:

```bash
docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d --build
```

It adds this reservation to the backend service:

```yaml
deploy:
  resources:
    reservations:
      devices:
        - driver: nvidia
          count: all
          capabilities: [gpu]
```

`ASR_DEVICE` and `OCR_DEVICE` default to `cuda` and fall back to CPU automatically when no usable
GPU is visible, so the same settings work with and without the override. Settings → Server Pipeline
in the UI shows the device each stage ended up on. On CPU, pick the hardware effort level per upload
to decide how many CPU threads indexing may use.

### 5.3 Environment

Compose sets the backend variables with defaults that mirror `backend/.env.example`; override any of
them in a root `.env` file or the shell (e.g. `USE_REAL_OCR=1`, `GEMINI_API_KEY=...`). Notable ones:
`USE_REAL_*` (mock stages by default), `GEMINI_MODELS` (verifier model ladder), `MAX_UPLOAD_BYTES`
(default 1 GiB; nginx's `client_max_body_size 1G` in `frontend/nginx.conf` must be raised too for
larger files), `CORS_ORIGINS` and `ENABLE_ADMIN_ENDPOINTS`. The full list is in
`adr/environment-configuration-and-secret-management.md`.

---

## 6. Troubleshooting

1. **Port Conflicts**:
   - If port `3000` or `8000` is already in use by another local service, change the published port in `docker-compose.yml`:
     ```yaml
     ports:
       - "3001:80"   # Example: map frontend to 3001
     ```
2. **Container Exit on First Build**:
   - Ensure Docker Desktop has allocated at least 4 GB of RAM in `Settings -> Resources`.
3. **Environment Files**:
   - To pass custom configuration or API keys, create a `.env` file in the root directory; Docker Compose will read it automatically for the `${VAR:-default}` substitutions in `docker-compose.yml`.
4. **`could not select device driver "nvidia"`**:
   - You started the stack with `docker-compose.gpu.yml` on a host without the NVIDIA Container Toolkit. Start it with `docker compose up` (no override); the pipeline then runs on CPU (see 5.2).
