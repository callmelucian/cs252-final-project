# Docker Deployment & Usage Guide

This guide describes how to run and manage the frontend and backend services using Docker and Docker Compose.

---

## 1. Prerequisites

Before running the containers, ensure you have:
- [Docker Desktop](https://www.docker.com/products/docker-desktop/) installed and running.
- Docker Compose v2 (bundled by default with modern Docker Desktop).
- Minimum recommended hardware: 4 GB available RAM (for Python ML/Vision package building).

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
  - Exposes port `8000`.
  - Persists uploads, processed media, keyframes, and vector indices via host volume mounts.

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

## 5. Storage & Persistence

The `docker-compose.yml` mounts host folders under `backend/` to persist files across container restarts:

| Host Path | Container Path | Purpose |
| :--- | :--- | :--- |
| `backend/uploads/` | `/app/uploads` | Uploaded raw video files |
| `backend/media/` | `/app/media` | Processed video segments |
| `backend/keyframes/` | `/app/keyframes` | Extracted keyframe thumbnails |
| `backend/indices/` | `/app/indices` | Search & vector index caches |

These directories are ignored by git in `.gitignore` to prevent committing heavy binaries.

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
   - To pass custom configuration or API keys, create a `.env` file in the root directory; Docker Compose will read it automatically.
