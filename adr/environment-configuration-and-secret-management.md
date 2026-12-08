# ADR: Environment Configuration, Public Safe Flags, and Secret Management

## Status

Accepted

## Context

The CS252 project (**"Prompt-Guided Navigation in Lecture Videos"**) features a modular, dual-pipeline backend with multiple configurable subsystems:
* **Storage & Persistence**: Directory paths for raw video binaries, keyframes, FAISS indices, metadata JSONs, SQLite database, and logs.
* **Logging & Observability**: Centralized log levels and log directory targets.
* **Pipeline Orchestration**: Dynamic switches enabling fast mock engines (for CI and automated tests) versus real machine learning models.
* **Model Hyperparameters & Hardware**: Thresholds, model weights, compute targets (`cpu` vs. `cuda`), and language codes.
* **External Cloud Services**: Third-party multimodal VLM verification via Google Gemini API keys.

Prior to this decision, environment variables were read individually across distinct modules via `os.getenv` with local defaults. However:
1. Developers lacked a centralized, documented reference (`.env.example`) specifying all supported flags, types, default values, and valid options.
2. Local development environments required manual shell variable exports because `.env` files were not loaded automatically into `os.environ`.
3. The boundary between **safe public configurations** (paths, log levels, model names, hyperparameters) and **sensitive private secrets** (API keys) was not formally codified, creating potential risks of accidental credential leaks or configuration drift.
4. Container deployments (`docker-compose.yml`) did not expose pipeline flags for runtime parameterization.

---

### Computational Thinking Analysis

#### 1. Decomposition
We decompose the project's configuration space into five functional tiers based on operational responsibility and sensitivity:
* **Tier 1: Server & Runtime Infrastructure**:
  * `HOST`: Network interface binding (default: `0.0.0.0`).
  * `PORT`: Server port (default: `8000`).
  * `PYTHONUNBUFFERED`: Standard stream flushing behavior (set to `1` for real-time log streaming).
* **Tier 2: Storage Paths & Database Coordinates**:
  * `DATA_DIR`: Root storage path (default: `backend/data`).
  * `UPLOADS_DIR`: Uploaded video storage (default: `backend/uploads`).
  * `KEYFRAMES_DIR`: Extracted slide keyframe thumbnails (default: `backend/keyframes`).
  * `INDICES_DIR`: FAISS vector and BM25 index storage (default: `backend/indices`).
  * `METADATA_DIR`: Canonical metadata JSON documents (default: `backend/data/metadata`).
  * `DATABASE_URL`: SQLAlchemy connection URI (default: `sqlite:///data/lecture_nav.db`).
* **Tier 3: Observability & Logging**:
  * `LOG_LEVEL`: Structured log severity threshold (`DEBUG`, `INFO`, `WARNING`, `ERROR`, default: `INFO`).
  * `LOGS_DIR`: Rotating log directory (default: `backend/data/logs`).
* **Tier 4: Pipeline Stage Toggles & Model Hyperparameters**:
  * `USE_REAL_SEGMENTER`, `USE_REAL_ASR`, `USE_REAL_OCR`, `USE_REAL_EMBEDDER`, `USE_REAL_VERIFIER`: Boolean flags (`0` / `1`) controlling mock vs. real engine injection.
  * `SEGMENTER_THRESHOLD`: Scene cut detection sensitivity (default: `8.0`).
  * `ASR_MODEL`: Faster-Whisper weight variant (default: `distil-small.en` when `ASR_LANGUAGE=en`, otherwise multilingual `small`).
  * `ASR_DEVICE`: ASR inference device (`cuda` or `cpu`, default: `cuda` with automatic CPU fallback).
  * `ASR_BEAM_SIZE`, `ASR_VAD_FILTER`, `ASR_LANGUAGE`: decoding settings (defaults `1`, `1`, `en`).
  * `OCR_DEVICE`: OCR compute target (`cuda` or `cpu`, default: `cuda` with automatic CPU fallback).
  * `OCR_FORMULA_MODEL`: LaTeX formula detection variant (`S` or `L`, default: `S`).
  * `OCR_REUSE_MAX_HAMMING`, `PADDLE_PDX_CACHE_HOME`, `EMBEDDER_MODEL`, `EMBEDDING_DIM`: see the table below.
  * `FFMPEG`: Optional path override for the FFmpeg binary.
* **Tier 4b: Retrieval & Verification Tuning**: `RANKER_DENSE_MIN_COSINE`, `SEARCH_VERIFY_BATCH_SIZE`, `SEARCH_MAX_VERIFY_ROUNDS`, `GEMINI_MODELS`, `GEMINI_MODEL`, `GEMINI_TIMEOUT_S`, `GEMINI_LADDER_BUDGET_S`, `GEMINI_BUSY_COOLDOWN_S`, `STUDY_NOTE_TIMEOUT_S`, `STUDY_NOTE_MAX_IMAGES`, `STUDY_NOTE_LADDER_BUDGET_S`.
* **Tier 4c: API Safety & AuthN/AuthZ**: `CORS_ORIGINS`, `ENABLE_ADMIN_ENDPOINTS`, `MAX_UPLOAD_BYTES`, `ADMIN_USERNAME`, `ALLOW_REGISTRATION`, `ALLOW_USER_UPLOADS`, `SESSION_TTL_HOURS`, `SESSION_REMEMBER_DAYS`, `COOKIE_SECURE`.
* **Tier 4d: Frontend (Vite build time)**: `VITE_USE_MOCK`.
* **Tier 5: External Cloud Credentials & Secrets (SENSITIVE)**:
  * `GEMINI_API_KEY` / `GOOGLE_API_KEY`: API key for Google Gemini Flash multimodal verifier.
  * `ADMIN_PASSWORD`: Initial admin password used on first boot when `users` is empty (auto-generated if omitted).

#### 2. Pattern Recognition
* **The 12-Factor App (Factor III - Config)**: Configuration that varies across deploys is strictly decoupled from code and read from the environment.
* **Public Template Pattern (`.env.example`)**: A sanitized, well-commented template containing all safe defaults is tracked in version control, providing immediate developer onboarding (`cp .env.example .env`).
* **Secret Isolation Pattern**: Real environment files (`.env`, `.env.*`) are ignored by `.gitignore` (with explicit unignore exception `!.env.example`), preventing accidental commits of private credentials to Git.
* **Fail-Safe Defaults Pattern**: Every environment access in code provides an operational, zero-config default fallback (`os.getenv("KEY", default_value)`). The application runs out of the box without requiring manual `.env` file creation.
* **Graceful Cloud Degradation Pattern**: When optional cloud credentials (`GEMINI_API_KEY`) are omitted or unavailable, dependent stages automatically degrade to local offline equivalents (`PerceptualVisualVerifier`) rather than failing requests. Notebook study notes degrade to a model-free outline of the saved moments, flagged with `ai_generated: false` and a `warning`.

#### 3. Abstraction
* **Unified Environment Loader**: Both `backend/app/core/database.py` and `backend/main.py` encapsulate `dotenv.load_dotenv()`, resolving `.env` from either `backend/.env` or repository root `.env` without polluting business logic.
* **Polymorphic Dependency Injection**: Orchestrator factories (`get_default_*_stage()`) read stage toggles (`USE_REAL_*`) to instantiate either test doubles or production ML models while exposing identical abstract interfaces (`BaseVisualSegmenter`, `BaseASREngine`, etc.).

#### 4. Algorithm / Systematic Decision Design
We define a deterministic, 3-level configuration resolution hierarchy:
1. **Level 1 (Highest Precedence) - Process Environment**: Explicit shell environment variables, CLI arguments, or Docker Compose runtime variables.
2. **Level 2 (Intermediate) - Local Environment File (`.env`)**: Variables defined in `.env` (loaded without overriding Level 1 via `load_dotenv(override=False)`).
3. **Level 3 (Baseline Default) - Code Fallbacks**: Default values passed directly to `os.getenv("KEY", default)`.

---

## Decision

We implement the following configuration and secret management architecture:

### 1. Classification of Public vs. Secret Configuration Flags

| Variable Name | Category | Classification | Default Value | Description |
| :--- | :--- | :--- | :--- | :--- |
| `HOST` | Runtime | **Safe / Public** | `0.0.0.0` | Server bind host |
| `PORT` | Runtime | **Safe / Public** | `8000` | Server port |
| `PYTHONUNBUFFERED` | Runtime | **Safe / Public** | `1` | Real-time unbuffered stdout/stderr |
| `LOG_LEVEL` | Observability | **Safe / Public** | `INFO` | Application log level |
| `DATA_DIR` | Storage | **Safe / Public** | `data` | Base directory for app data |
| `UPLOADS_DIR` | Storage | **Safe / Public** | `uploads` | Directory for raw uploaded videos |
| `KEYFRAMES_DIR` | Storage | **Safe / Public** | `keyframes` | Directory for extracted slide images |
| `INDICES_DIR` | Storage | **Safe / Public** | `indices` | Directory for FAISS and BM25 indices |
| `METADATA_DIR` | Storage | **Safe / Public** | `data/metadata` | Directory for slide metadata JSONs |
| `LOGS_DIR` | Storage | **Safe / Public** | `data/logs` | Centralized rotating log files |
| `DATABASE_URL` | Storage | **Safe / Public** | `sqlite:///data/lecture_nav.db` | SQLAlchemy SQLite database URL |
| `USE_REAL_SEGMENTER` | Pipeline Toggle | **Safe / Public** | `0` | PySceneDetect slide cut segmentation |
| `USE_REAL_ASR` | Pipeline Toggle | **Safe / Public** | `0` | Faster-Whisper speech-to-text |
| `USE_REAL_OCR` | Pipeline Toggle | **Safe / Public** | `0` | PP-StructureV3 OCR + formulas + figure detector |
| `USE_REAL_EMBEDDER` | Pipeline Toggle | **Safe / Public** | `0` | SigLIP 2 multimodal embedder (768-d); also preloads the model at startup |
| `USE_REAL_VERIFIER` | Pipeline Toggle | **Safe / Public** | `0` | FastVLMVerifier / PerceptualVerifier |
| `USE_CHART_PROCESSOR` | Pipeline Toggle | **Safe / Public** | `0` | Add the team chart_processor (DocLayNet layout detection) to the figure stage |
| `CHART_EXTRACTOR_MODEL` | Hyperparameter | **Safe / Public** | `none` | `none` / `qwen2-vl` / `smol-vlm` / `deplot`: read detected charts into searchable text |
| `CHART_DEVICE` | Hyperparameter | **Safe / Public** | `cpu` | Device for chart_processor models |
| `CHART_MIN_CONFIDENCE` | Hyperparameter | **Safe / Public** | `0.20` | Minimum layout confidence for a figure region |
| `CHART_PROCESSOR_SRC` / `CHART_LAYOUT_WEIGHTS` | Paths | **Safe / Public** | repo `chart_processor/src`, `chart_processor/models/yolov8n_doclaynet.pt` | Where the package and its layout weights are |
| `SEGMENTER_BACKEND` | Hyperparameter | **Safe / Public** | `fast` | Segmenter implementation: `fast` (1-pass low-res grid diff) or `pyscenedetect` |
| `SEGMENTER_THRESHOLD` | Hyperparameter | **Safe / Public** | `8.0` | Slide scene change threshold |
| `SEGMENTER_SAMPLE_FPS` | Hyperparameter | **Safe / Public** | `2.0` | Frame sampling rate (fps) for `FastVisualSegmenter` |
| `ASR_MODEL` | Hyperparameter | **Safe / Public** | `distil-small.en` (`en`) / `small` | faster-whisper model; unset picks `distil-small.en` for `ASR_LANGUAGE=en`, else multilingual `small` (`*.en` variants are English-only) |
| `ASR_CONDITION_ON_PREVIOUS_TEXT` | Hyperparameter | **Safe / Public** | off for `distil-*`, else on | Prompt each 30 s window with the previous text; Distil-Whisper skips passages with it on |
| `ASR_DEVICE` | Compute Target | **Safe / Public** | `cuda` | ASR device (`cuda` / `cpu`); falls back to CPU when CUDA is unusable |
| `ASR_BEAM_SIZE` | Hyperparameter | **Safe / Public** | `1` | Beam size (1 = greedy) |
| `ASR_VAD_FILTER` | Hyperparameter | **Safe / Public** | `1` | Silero VAD skips silence |
| `ASR_LANGUAGE` | Hyperparameter | **Safe / Public** | `en` | Spoken audio transcription language |
| `OCR_DEVICE` | Compute Target | **Safe / Public** | `cuda` | OCR device (`cuda` / `cpu`); falls back to CPU when Paddle has no CUDA |
| `OCR_FORMULA_MODEL` | Hyperparameter | **Safe / Public** | `S` | `PP-FormulaNet_plus-S` / `-L` |
| `OCR_MAX_SIDE` | Hyperparameter | **Safe / Public** | `1280` | Keyframes are resized in memory for OCR to fit this long side and 9/16 of it on the short side (`1280` = 720p; `0` disables) |
| `OCR_TABLE_RECOGNITION` | Hyperparameter | **Safe / Public** | `0` | Enable PP-StructureV3 table structure sub-model (`1` populates `table_data`; `0` keeps flat text) |
| `OCR_REGION_DETECTION` | Hyperparameter | **Safe / Public** | `0` | Enable PP-StructureV3 region detection sub-model |
| `OCR_TEXT_TIER` | Hyperparameter | **Safe / Public** | `tiny` (CPU) / `small` (CUDA) | PP-OCRv6 text det/rec tier (`tiny`, `small`, `medium`) |
| `OCR_LAYOUT_MODEL` | Hyperparameter | **Safe / Public** | `PP-DocLayout_plus-L` | Layout model for PP-StructureV3 (`-S`/`-M` optional overrides) |
| `OCR_DIFF_MAX_RATIO` | Hyperparameter | **Safe / Public** | `0.18` | Max changed pixel ratio for incremental crop OCR on consecutive slides (`0` disables) |
| `OCR_REUSE_MAX_HAMMING` | Hyperparameter | **Safe / Public** | `4` | Max dHash distance for a slide to reuse the previous slide's OCR (negative disables) |
| `PADDLE_PDX_CACHE_HOME` | Path | **Safe / Public** | PaddleX default (`cache/paddlex` in the template, `/app/cache/paddlex` in Docker) | PaddleOCR/PaddleX model download cache (read by PaddleX) |
| `EMBEDDER_MODEL` | Hyperparameter | **Safe / Public** | `google/siglip2-base-patch16-224` | SigLIP 2 checkpoint |
| `EMBEDDING_DIM` | Informational | **Safe / Public** | `768` | Documents the index dimension; not read by the code (the dimension comes from the embedder) |
| `FFMPEG` | Path Override | **Safe / Public** | `None` (System PATH) | Path to external FFmpeg binary (keyframe grabbing; OpenCV fallback) |
| `INGESTION_MAX_CONCURRENT_JOBS` | Compute Budget | **Safe / Public** | `1` | Ingestion jobs that run at once; later jobs wait as `queued` (ingestion has its own thread pool, so search is not blocked) |
| `PRELOAD_INGESTION_MODELS` | Compute Budget | **Safe / Public** | `1` | Load the real OCR and ASR models in the background at server start, with the default effort level's thread budget; `0` loads them on the first upload |
| `RANKER_DENSE_MIN_COSINE` | Retrieval | **Safe / Public** | `0.60` | Dense cosine that alone passes the relevance gate |
| `SEARCH_VERIFY_BATCH_SIZE` | Retrieval | **Safe / Public** | `10` | Candidates per verification request (never fewer than `max_results`) |
| `SEARCH_MAX_VERIFY_ROUNDS` | Retrieval | **Safe / Public** | `2` | Verification rounds when a batch yields no hit |
| `GEMINI_MODELS` | Verifier | **Safe / Public** | `gemini-3.5-flash-lite,gemini-3.1-flash-lite,gemini-2.5-flash,gemini-3.5-flash` | Model ladder (= `DEFAULT_GEMINI_LADDER`) |
| `GEMINI_MODEL` | Verifier | **Safe / Public** | unset | First rung when `GEMINI_MODELS` is unset (the default ladder follows it) |
| `GEMINI_TIMEOUT_S` | Verifier | **Safe / Public** | `20` | Per-request timeout (s) |
| `GEMINI_LADDER_BUDGET_S` | Verifier | **Safe / Public** | `45` | Time budget for climbing the whole ladder (s) |
| `GEMINI_BUSY_COOLDOWN_S` | Verifier | **Safe / Public** | `60` | How long a model that answered 503/504 is skipped (s) |
| `STUDY_NOTE_TIMEOUT_S` | Notebooks | **Safe / Public** | `90` | Per-request timeout of a study-note generation (s) |
| `STUDY_NOTE_MAX_IMAGES` | Notebooks | **Safe / Public** | `8` | Slide keyframes sent with a study-note request (0 = text only) |
| `STUDY_NOTE_LADDER_BUDGET_S` | Notebooks | **Safe / Public** | `150` | Time budget for climbing the model ladder for one study note (s) |
| `CORS_ORIGINS` | API Safety | **Safe / Public** | `http://localhost:3000,http://localhost:5173` | Allowed browser origins (`*` = any, then without credentials) |
| `ENABLE_ADMIN_ENDPOINTS` | API Safety | **Safe / Public** | `0` | Enables admin/dev endpoints (metadata import); otherwise they return 403 |
| `ADMIN_USERNAME` | Auth | **Safe / Public** | `admin` | Bootstrap admin username created on first startup |
| `ALLOW_REGISTRATION` | Auth | **Safe / Public** | `1` | `1` allows self-registration; `0` restricts account creation to admins |
| `ALLOW_USER_UPLOADS` | Auth | **Safe / Public** | `1` | `1` allows regular users to upload/process their own videos; `0` restricts uploads to admins |
| `SESSION_TTL_HOURS` | Auth | **Safe / Public** | `24` | Standard session TTL (hours) when "Remember session" is unchecked |
| `SESSION_REMEMBER_DAYS` | Auth | **Safe / Public** | `30` | Persistent cookie/session TTL (days) when "Remember session" is checked |
| `COOKIE_SECURE` | Auth | **Safe / Public** | `0` | Set to `1` behind HTTPS so cookies carry `Secure` |
| `MAX_UPLOAD_BYTES` | API Safety | **Safe / Public** | `1073741824` (1 GiB) | Max upload size; keep nginx `client_max_body_size` (1G) in sync |
| `VITE_USE_MOCK` | Frontend | **Safe / Public** | `0` | `1` = demo mock data and local fallbacks in the UI (set in `frontend/.env`, build time) |
| `ADMIN_PASSWORD` | Auth Secret | **SENSITIVE / SECRET** | Empty (`""`) | Initial password for bootstrap admin; auto-generated & logged if blank |
| `GEMINI_API_KEY` | External Secret | **SENSITIVE / SECRET** | Empty (`""`) | Google Gemini API key for VLM verifier |
| `GOOGLE_API_KEY` | External Secret | **SENSITIVE / SECRET** | Empty (`""`) | Alias for `GEMINI_API_KEY` |

### 2. Public Repository Artifacts
* **Root Configuration Template**: [`.env.example`](../.env.example) is committed to Git containing full comments, default safe values, and empty placeholders for secrets.
* **Backend Subdirectory Template**: [`backend/.env.example`](../backend/.env.example) is committed for developers running directly from the `backend/` working directory.
* **Git Exclusion**: `.gitignore` strictly blocks `.env` and `.env.*`, while explicitly unignoring `!.env.example`.

### 3. Automatic Environment Loading
* Integrated `python-dotenv>=1.0.0` into [`backend/requirements-base.txt`](../backend/requirements-base.txt).
* Initialized `load_dotenv()` in [`backend/app/core/database.py`](../backend/app/core/database.py) and [`backend/main.py`](../backend/main.py) to resolve `.env` from local or parent directory before component initialization.

### 4. Container Parameterization
* Updated [`docker-compose.yml`](../docker-compose.yml) to map safe environment flags with fallback expansion syntax (e.g. `LOG_LEVEL=${LOG_LEVEL:-INFO}`, `USE_REAL_SEGMENTER=${USE_REAL_SEGMENTER:-0}`), enabling dynamic override at container start.

---

## Consequences

### Positive
1. **Zero-Friction Developer Onboarding**: A new team member can clone the repository, run `cp .env.example .env`, and immediately have a functional, configured system.
2. **Leak Prevention**: Codified separation guarantees that developers and CI workflows never accidentally commit private API keys (`GEMINI_API_KEY`) to Git.
3. **Reproducible Automated Testing**: Automated test suites and CI runners automatically default to mock engines (`USE_REAL_*=0`) without needing proprietary API keys or heavyweight GPU downloads.
4. **Transparent Documentation**: All environment flags, their semantics, and default values are documented in this ADR and the committed `.env.example` templates (tuning knobs commented out with their code defaults).
5. **Flexible Deployments**: Production, staging, Docker, and local development configurations can be customized purely through environment flags without modifying application code.

### Negative / Trade-offs
1. **Manual Secret Provisioning**: Developers testing real cloud visual verification must manually obtain a Google Gemini API key and add it to their local, uncommitted `.env`.
2. **Template Synchronization**: When adding new pipeline stages or hyperparameters in future versions, developers must update both `.env.example` files, `docker-compose.yml` and this ADR alongside the code fallbacks (see `AGENT.md` §4.1).
