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
  * `ASR_MODEL`: Faster-Whisper weight variant (default: `small.en`).
  * `ASR_DEVICE`: ASR inference device (`cpu` or `cuda`, default: `cpu`).
  * `ASR_LANGUAGE`: Spoken audio transcription language (default: `en`).
  * `OCR_DEVICE`: OCR compute target (`cpu` or `cuda`, default: `cpu`).
  * `OCR_FORMULA_MODEL`: LaTeX formula detection variant (`S` or `L`, default: `S`).
  * `FFMPEG`: Optional path override for the FFmpeg binary.
* **Tier 5: External Cloud Credentials & Secrets (SENSITIVE)**:
  * `GEMINI_API_KEY` / `GOOGLE_API_KEY`: API key for Google Gemini Flash multimodal verifier.

#### 2. Pattern Recognition
* **The 12-Factor App (Factor III - Config)**: Configuration that varies across deploys is strictly decoupled from code and read from the environment.
* **Public Template Pattern (`.env.example`)**: A sanitized, well-commented template containing all safe defaults is tracked in version control, providing immediate developer onboarding (`cp .env.example .env`).
* **Secret Isolation Pattern**: Real environment files (`.env`, `.env.*`) are ignored by `.gitignore` (with explicit unignore exception `!.env.example`), preventing accidental commits of private credentials to Git.
* **Fail-Safe Defaults Pattern**: Every environment access in code provides an operational, zero-config default fallback (`os.getenv("KEY", default_value)`). The application runs out of the box without requiring manual `.env` file creation.
* **Graceful Cloud Degradation Pattern**: When optional cloud credentials (`GEMINI_API_KEY`) are omitted or unavailable, dependent stages automatically degrade to local offline equivalents (`PerceptualVisualVerifier`) rather than failing requests.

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
| `USE_REAL_OCR` | Pipeline Toggle | **Safe / Public** | `0` | PP-StructureV3 / RapidOCR + Figure detector |
| `USE_REAL_EMBEDDER` | Pipeline Toggle | **Safe / Public** | `0` | SentenceTransformer `all-MiniLM-L6-v2` |
| `USE_REAL_VERIFIER` | Pipeline Toggle | **Safe / Public** | `0` | FastVLMVerifier / PerceptualVerifier |
| `SEGMENTER_THRESHOLD` | Hyperparameter | **Safe / Public** | `8.0` | PySceneDetect scene change threshold |
| `ASR_MODEL` | Hyperparameter | **Safe / Public** | `small.en` | Whisper model weights size |
| `ASR_DEVICE` | Compute Target | **Safe / Public** | `cpu` | Whisper compute device (`cpu` / `cuda`) |
| `ASR_LANGUAGE` | Hyperparameter | **Safe / Public** | `en` | Spoken audio transcription language |
| `OCR_DEVICE` | Compute Target | **Safe / Public** | `cpu` | OCR compute device (`cpu` / `cuda`) |
| `OCR_FORMULA_MODEL` | Hyperparameter | **Safe / Public** | `S` | LaTeX formula model variant (`S` / `L`) |
| `FFMPEG` | Path Override | **Safe / Public** | `None` (System PATH) | Path to external FFmpeg binary |
| `GEMINI_API_KEY` | External Secret | **SENSITIVE / SECRET** | Empty (`""`) | Google Gemini API key for VLM verifier |
| `GOOGLE_API_KEY` | External Secret | **SENSITIVE / SECRET** | Empty (`""`) | Alias for `GEMINI_API_KEY` |

### 2. Public Repository Artifacts
* **Root Configuration Template**: [`.env.example`](file:///F:/My%20folder%20(Gold)/Uh%20school%20stuffs/University/2026-2027/CS252/cs252-final-project/.env.example) is committed to Git containing full comments, default safe values, and empty placeholders for secrets.
* **Backend Subdirectory Template**: [`backend/.env.example`](file:///F:/My%20folder%20(Gold)/Uh%20school%20stuffs/University/2026-2027/CS252/cs252-final-project/backend/.env.example) is committed for developers running directly from the `backend/` working directory.
* **Git Exclusion**: `.gitignore` strictly blocks `.env` and `.env.*`, while explicitly unignoring `!.env.example`.

### 3. Automatic Environment Loading
* Integrated `python-dotenv>=1.0.0` into [`backend/requirements.txt`](file:///F:/My%20folder%20(Gold)/Uh%20school%20stuffs/University/2026-2027/CS252/cs252-final-project/backend/requirements.txt).
* Initialized `load_dotenv()` in [`backend/app/core/database.py`](file:///F:/My%20folder%20(Gold)/Uh%20school%20stuffs/University/2026-2027/CS252/cs252-final-project/backend/app/core/database.py) and [`backend/main.py`](file:///F:/My%20folder%20(Gold)/Uh%20school%20stuffs/University/2026-2027/CS252/cs252-final-project/backend/main.py) to resolve `.env` from local or parent directory before component initialization.

### 4. Container Parameterization
* Updated [`docker-compose.yml`](file:///F:/My%20folder%20(Gold)/Uh%20school%20stuffs/University/2026-2027/CS252/cs252-final-project/docker-compose.yml) to map safe environment flags with fallback expansion syntax (e.g. `LOG_LEVEL=${LOG_LEVEL:-INFO}`, `USE_REAL_SEGMENTER=${USE_REAL_SEGMENTER:-0}`), enabling dynamic override at container start.

---

## Consequences

### Positive
1. **Zero-Friction Developer Onboarding**: A new team member can clone the repository, run `cp .env.example .env`, and immediately have a functional, configured system.
2. **Leak Prevention**: Codified separation guarantees that developers and CI workflows never accidentally commit private API keys (`GEMINI_API_KEY`) to Git.
3. **Reproducible Automated Testing**: Automated test suites and CI runners automatically default to mock engines (`USE_REAL_*=0`) without needing proprietary API keys or heavyweight GPU downloads.
4. **Transparent Documentation**: All 24 environment flags, their semantics, and default values are documented in both the ADR and committed `.env.example` templates.
5. **Flexible Deployments**: Production, staging, Docker, and local development configurations can be customized purely through environment flags without modifying application code.

### Negative / Trade-offs
1. **Manual Secret Provisioning**: Developers testing real cloud visual verification must manually obtain a Google Gemini API key and add it to their local, uncommitted `.env`.
2. **Template Synchronization**: When adding new pipeline stages or hyperparameters in future versions, developers must update `.env.example` alongside the ADR and code fallbacks.
