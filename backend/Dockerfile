FROM python:3.12-slim

# Prevent Python from writing pyc files and buffer stdout/stderr
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# Install system dependencies first (changes rarely, stays cached across tooling/code edits)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    ffmpeg \
    libgl1 \
    libglib2.0-0 \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy standalone uv binary from official Astral distribution
# Pinned for reproducible builds; bump deliberately.
COPY --from=ghcr.io/astral-sh/uv:0.13.5 /uv /bin/uv

# Application runtime environment variables
ENV PYTHONPATH=/app
ENV UV_SYSTEM_PYTHON=1
ENV UV_LINK_MODE=copy
ENV LD_LIBRARY_PATH="/usr/local/lib/python3.12/site-packages/nvidia/cublas/lib:/usr/local/lib/python3.12/site-packages/nvidia/cudnn/lib:/usr/local/lib/python3.12/site-packages/torch/lib:${LD_LIBRARY_PATH}"
ENV PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK=True

WORKDIR /app

# Install python dependencies using uv with BuildKit persistent cache mount
COPY requirements*.txt /app/
RUN --mount=type=cache,target=/root/.cache/uv \
    uv pip install -r requirements.txt

# Optional chart_processor dependencies (docker compose build --build-arg INSTALL_CHART_PROCESSOR=1,
# or INSTALL_CHART_PROCESSOR=1 in the root .env). The package itself is mounted by docker-compose.yml.
ARG INSTALL_CHART_PROCESSOR=0
RUN --mount=type=cache,target=/root/.cache/uv \
    if [ "$INSTALL_CHART_PROCESSOR" = "1" ]; then uv pip install -r requirements-chart.txt; fi

# Copy application source code
COPY . /app

EXPOSE 8000

# Keep a single worker process: ingestion jobs run as in-process background tasks, and at
# startup fail_interrupted_jobs() marks every unfinished job as failed. With --workers > 1
# (or two backends sharing one database) a restarting worker would fail the others' jobs.
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
