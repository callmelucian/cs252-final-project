# Plan: User Management (SQLite), Preprocessing Efficiency & Progressive Indexing

Status: **Proposal / research** (nothing implemented yet)
Date: 2026-11-27
Scope: `backend/` (FastAPI + SQLAlchemy + SQLite) and `frontend/` (React + Vite)

---

## Part A — User management and per-user video access

### A.1 Current state (what the code does today)

| Area | Finding | Where |
|---|---|---|
| Identity | No users, no auth, no sessions. Every endpoint is public. | `backend/main.py` |
| DB | SQLite via SQLAlchemy, WAL on, `foreign_keys=ON`. Tables: `corpora`, `videos`, `segments`, `jobs`. Migrations are hand-written `ALTER TABLE ... ADD COLUMN` in `run_schema_migrations`. | `app/core/database.py`, `app/models/db_models.py` |
| Video listing | `GET /videos` returns every video. | `app/services/video_service.py` (`list_videos`) |
| Media | `GET /media/videos/{id}` streams any video; `GET /media/keyframes/{video_id}/{segment_id}.jpg` serves straight from disk **without touching the DB** and with `Cache-Control: public`. | `app/routers/media.py:22-35` |
| Search | `POST /search` with `target.type = "corpus"` searches every video in that corpus. | `app/pipeline/orchestrator.py` (`execute_search`) |
| CORS | `allow_origins=["*"]` **and** `allow_credentials=True`. Browsers reject this pair when cookies are sent, so it has to change once auth uses cookies. | `backend/main.py:66-67` |
| Frontend | `<video src>` and `<img src>` load media straight from `/api/v1/media/...`. These requests **cannot carry an `Authorization` header**, which shapes the auth design (see A.2). API calls go through same-origin proxies (Vite dev proxy, nginx `/api/`). | `frontend/src/services/api.ts`, `vite.config.ts`, `nginx.conf` |

Bugs found along the way that touch this work:

1. **Keyframe thumbnails for real ingested videos likely return 404.** The segmenter saves `keyframes/{video_id}/seg_001.jpg`, but the URL and route use `{segment_id}.jpg` (e.g. `seg_1a2b3c4d.jpg`). The integration test passes only because it writes the file under the segment-id name by hand (`tests/integration/test_media.py:33-47`). The new access-checked route below fixes this: it looks the segment up in the DB and serves `segment.keyframe_path`.
2. **`POST /videos/{id}/reprocess` never runs the pipeline.** The router does not pass `BackgroundTasks` to `JobService.reprocess_video`, so the job stays `queued` forever and the video stays `processing` (`app/routers/videos.py:92-93`).
3. **The `mode` (`basic`/`deep`) is ignored.** `run_ingestion_pipeline(mode=...)` only logs it. This matters for Part B (proposal B-6).

### A.2 Design decisions (recommended)

| Decision | Recommendation | Why |
|---|---|---|
| Session mechanism | **Server-side sessions stored in SQLite + an `HttpOnly` cookie** | `<video>`/`<img>` requests send cookies automatically but cannot send bearer tokens. The app is same-origin (proxied), so cookies just work. Sessions can be revoked (logout, disable user) without a JWT secret or blacklist. |
| Password hashing | `argon2-cffi` (`argon2id`). Zero-dependency fallback: `hashlib.scrypt` from the standard library. | Current best practice. Never store plain text or a fast hash. |
| Roles | `admin` and `user` | Enough for a course project: an admin manages users and can see everything. A user sees their own videos plus the ones shared with them. |
| Access model | **Owner + explicit grants.** `videos.owner_id`, plus a `video_access(user_id, video_id, permission)` table. Optional: grants at corpus level that apply to every video in the corpus. | Covers "manage the videos users can access" directly. Corpus grants let you share a whole course in one step. |
| Unauthorized response | Return **404** (not 403) for videos the user cannot see | Avoids leaking which video IDs exist. |
| Registration | Admin creates accounts (self-registration off by default, behind `ALLOW_REGISTRATION=1`) | Small, closed user base; nothing to moderate. |

### A.3 Schema (SQLite, SQLAlchemy models)

```text
users
  id             TEXT PK        "usr_xxxxxxxx" (same generate_id style)
  username       TEXT UNIQUE NOT NULL  (stored lower-cased)
  display_name   TEXT
  password_hash  TEXT NOT NULL
  role           TEXT NOT NULL DEFAULT 'user'   -- 'admin' | 'user'
  is_active      BOOLEAN NOT NULL DEFAULT 1
  created_at     DATETIME
  last_login_at  DATETIME

sessions
  id             TEXT PK        sha256(token) — the raw token lives only in the cookie
  user_id        TEXT FK users(id) ON DELETE CASCADE
  created_at     DATETIME
  expires_at     DATETIME       (e.g. 7 days, sliding)
  user_agent     TEXT NULL

videos  (+ new column)
  owner_id       TEXT FK users(id) ON DELETE SET NULL   -- index

video_access
  user_id        TEXT FK users(id)  ON DELETE CASCADE
  video_id       TEXT FK videos(id) ON DELETE CASCADE
  permission     TEXT NOT NULL DEFAULT 'view'   -- 'view' | 'edit'
  granted_by     TEXT FK users(id) ON DELETE SET NULL
  granted_at     DATETIME
  PRIMARY KEY (user_id, video_id)

corpora (+ new column), corpus_access (optional, same shape as video_access)
  corpora.owner_id   TEXT FK users(id)
  corpus_access(user_id, corpus_id, permission, granted_by, granted_at)
```

Permissions:

| Action | owner | `edit` grant | `view` grant | admin |
|---|---|---|---|---|
| List / view details / stream / keyframes / metadata GET / export / search | ✔ | ✔ | ✔ | ✔ |
| Reprocess / reindex / metadata extract / import | ✔ | ✔ | ✘ | ✔ |
| Delete video, manage its grants | ✔ | ✘ | ✘ | ✔ |
| Manage users | ✘ | ✘ | ✘ | ✔ |

**Migration of existing data** (extend `run_schema_migrations`):

1. `Base.metadata.create_all` creates `users`, `sessions`, `video_access` (and `corpus_access`).
2. `ALTER TABLE videos ADD COLUMN owner_id TEXT` (and the same for `corpora`). SQLite cannot add a FK constraint with `ALTER`, so enforce it in the ORM and add an index: `CREATE INDEX IF NOT EXISTS ix_videos_owner ON videos(owner_id)`.
3. **Bootstrap admin:** at startup, if `users` is empty, create an admin from `ADMIN_USERNAME` / `ADMIN_PASSWORD` (env, documented in `.env.example`, never committed). Refuse to start when the password is missing and real auth is on.
4. Assign every video and corpus with `owner_id IS NULL` to that admin.
5. Add `PRAGMA busy_timeout=5000` next to the existing pragmas. Session writes and ingestion writes now hit the DB at the same time, and without a timeout SQLite raises `database is locked` right away.

> Longer term: the hand-written migrations are getting long. Alembic (with `render_as_batch=True` for SQLite) is the clean upgrade path, but it is not required for this feature.

### A.4 Backend changes

New modules:

```text
app/core/security.py         hash_password / verify_password (argon2), new_session_token()
app/models/db_models.py      UserModel, SessionModel, VideoAccessModel (+ owner_id columns)
app/schemas/auth.py          LoginRequest, UserResponse, UserCreateRequest, AccessGrantRequest, ...
app/services/auth_service.py login / logout / resolve_session / bootstrap_admin
app/services/access_service.py
    accessible_video_ids(db, user) -> SQL subquery   # owner ∪ video grants ∪ corpus grants; admin = all
    get_video_or_404(db, user, video_id, need="view"|"edit"|"owner")
app/core/deps.py             get_current_user (reads cookie → session → user, 401 if missing/expired)
                             require_admin
app/routers/auth.py          POST /auth/login, POST /auth/logout, GET /auth/me, POST /auth/register (flagged)
app/routers/users.py         admin: GET/POST /users, PATCH /users/{id} (role, active, reset pw), DELETE /users/{id}
app/routers/access.py        GET /videos/{id}/access, PUT /videos/{id}/access/{user_id} {permission},
                             DELETE /videos/{id}/access/{user_id}   (same for corpora if adopted)
```

Changes to existing endpoints (each gets `user = Depends(get_current_user)`):

| Endpoint | Change |
|---|---|
| `POST /videos/upload` | Set `owner_id = user.id`. If `corpus_id` is given, the user must have `edit` on that corpus. |
| `GET /videos` | `query.filter(VideoModel.id.in_(accessible_video_ids(...)))`. Add `owner_id` and the caller's `permission` to `VideoListItem`. |
| `GET/DELETE /videos/{id}`, `/reprocess`, `/reindex`, `/metadata*` | Go through `get_video_or_404` with the permission from the table above. |
| `GET /jobs/{id}` | Look up `job.video_id`, then check `view`. |
| `GET /media/videos/{id}` | Check `view`. |
| `GET /media/keyframes/{video_id}/{segment_id}.jpg` | Look up the segment row (`segment.video_id == video_id`), check `view`, serve `segment.keyframe_path` (this also fixes bug A.1-1). Change to `Cache-Control: private, max-age=86400`. |
| `POST /search` | `target=video`: check `view`. `target=corpus`: **intersect** `corpus.videos` with `accessible_video_ids`. Never search what the user cannot open. |
| `GET/POST /corpora` | Filter the list and set the owner. `video_count` counts only accessible videos. |
| `main.py` CORS | Replace `"*"` with `CORS_ORIGINS` from env (default `http://localhost:5173,http://localhost:3000`). |

Cookie settings: `HttpOnly`, `SameSite=Lax`, `Secure` when `COOKIE_SECURE=1` (behind HTTPS), `Path=/api`. `SameSite=Lax` blocks the cookie on cross-site POSTs. That is enough CSRF protection here, because every state-changing call is a POST/PUT/DELETE through the same origin.

Hardening (cheap, recommended): limit failed logins per username/IP in memory (e.g. 5 per minute), run the same hash check for unknown usernames so response time does not reveal which names exist, delete expired sessions at startup, and delete a user's sessions when they are disabled or their password changes.

Background ingestion needs **no** user context: it already works with `video_id`/`job_id` only.

### A.5 Frontend changes

1. `AuthContext` + `LoginScreen`. On load, call `GET /auth/me`. A 401 shows the login screen.
2. Add an axios response interceptor in `services/api.ts`: on 401, clear the user and show login. The cookie is same-origin, so `withCredentials` is not needed through the proxies.
3. Header: username, role badge, logout.
4. Video list: an "Owned by me / Shared with me" filter or badge. Show the trash icon only when `permission == owner` or the user is an admin.
5. **Share dialog** per video (owner/admin): pick a user, choose `view`/`edit`, revoke.
6. **Admin page** (`role == admin`): user table, plus create user, reset password, disable, change role.

### A.6 Tests

- `conftest.py`: create the admin once per session, and make the `client` fixture log in as admin by default so the ~70 existing tests keep passing unchanged. Add `user_client(username)` fixtures for multi-user tests.
- New `tests/integration/test_auth.py`: login/logout/me, wrong password, expired session, disabled user.
- New `tests/integration/test_video_access.py`:
  - user B cannot list, open, stream, see keyframes of, search, or delete user A's video (404);
  - after A grants B `view`, B can list/stream/search but not delete/reprocess;
  - corpus search returns only accessible videos;
  - revoking access takes effect immediately;
  - admin sees everything.
- Unit test: `accessible_video_ids` on owner, video-grant, corpus-grant and admin cases.

### A.7 Suggested commit / PR breakdown (atomic, per AGENT.md)

1. `fix(media): serve keyframes from segment.keyframe_path`
2. `fix(videos): pass BackgroundTasks to reprocess`
3. `feat(auth): users/sessions models, password hashing, bootstrap admin`
4. `feat(auth): login/logout/me endpoints + get_current_user dependency`
5. `feat(access): owner_id + video_access, enforce on videos/jobs/media/metadata/search`
6. `feat(users): admin user management + sharing endpoints`
7. `feat(frontend): login screen, auth context, 401 handling`
8. `feat(frontend): share dialog + admin page`
9. `docs(adr): user-management-and-access-control.md` (follow `adr/adr_template_by_michael_nygard.md`)

### A.8 Open questions for the team (please decide before implementation)

1. Can every user upload, or only admins (or some "instructor" role)?
2. Is per-video sharing enough, or do you also want corpus-level (course-level) grants?
3. Self-registration: off (admin creates accounts, recommended) or on?
4. Should an admin be able to see every video (recommended), or only videos shared with them?

---

## Part B — Making preprocessing faster (OCR, ASR and other stages)

### B.0 How the pipeline runs today

```text
upload ─► [Segmenter (PySceneDetect, CPU) ‖ ASR (faster-whisper)]   ← run concurrently, then JOIN
        ─► OCR loop: PP-StructureV3 on every keyframe, one by one
        ─► Figure loop: PP-StructureV3 on every keyframe again (see B-1)
        ─► Embedding loop: SigLIP2, one segment at a time (image batch = 1)
        ─► FAISS + BM25 build, metadata export
```

Measured numbers already in the repo (`src/ocr/benchmark/results/report.md`, CPU, 10-core laptop):

| System | Input | s/img p50 | BoW F1 | Formula sim |
|---|---|---|---|---|
| PP-StructureV3 (S formula) | original (clean, large) | **21.8** | 85.6 | 65.5 |
| PP-StructureV3 (S formula) | ≤ 1080p | 9.7 | 85.7 | 63.2 |
| PP-StructureV3 (S formula) | ≤ 720p | **8.3** | 85.7 | 65.2 |
| PP-StructureV3 (S formula) | ≤ 480p | 8.0 | 86.0 | 66.8 |
| PP-OCRv6 only (no layout/formula) | all | **2.7** | 76.7 | 0.0 |

The team brief also reports "~8–20 s per keyframe; 50 slides ≈ 10+ min" (`docs/week06-mvp-presentation/context-brief.md`), and ASR on CPU at RTF 0.35–0.5, i.e. **21–30 min for a 60-min lecture** (`docs/pipeline-models-and-hyperparameters.md`).

### B.1 Proposals, sorted by priority

Priority = (expected speed-up × how many runs it helps) ÷ (effort + risk). Speed-ups marked *(est.)* are estimates to confirm with B-0.

| # | Priority | Proposal | Stage | Expected gain | Effort | Risk |
|---|---|---|---|---|---|---|
| B-0 | **P0** | Profiling baseline + per-stage timings | all | enables everything else | S | none |
| B-1 | **P0** | Run PP-StructureV3 **once** per keyframe (OCR and figures currently run it twice) | OCR | **~2× on OCR+figures** | S | none |
| B-2 | **P0** | Downscale keyframes to ≤ 720p (long side 1280) **for OCR only** | OCR | **~2–2.6× on OCR** (measured 21.8 → 8.3 s) | S | very low (F1 unchanged in benchmark) |
| B-3 | **P0** | Make sure the GPU is actually used (Paddle is installed as the **CPU** wheel; check the ASR fallback) | OCR, ASR | **5–10×+ on OCR when a GPU exists** *(est.)* | M | medium (Paddle-GPU and torch CUDA libraries can conflict) |
| B-4 | **P1** | ASR: `BatchedInferencePipeline`, `cpu_threads`, right-sized model | ASR | **~2–3.7×** (faster-whisper README) | S | low |
| B-5 | **P1** | Overlap OCR with ASR (do not wait for ASR before starting OCR) | pipeline | wall time ≈ max(ASR, seg+OCR) instead of the sum | M | low |
| B-6 | **P1** | Make `basic` / `deep` mode real: basic = PP-OCRv6 text only; deep = full PP-StructureV3 | OCR | **~4× for basic** (2.7 vs 10.7 s/img) | M | low (deep stays available) |
| B-7 | **P1** | Turn off unused PP-StructureV3 sub-models; tune detection side limit | OCR | 1.2–2× *(est.)* | S | low–medium (benchmark first) |
| B-8 | **P1** | Global duplicate-slide reuse (not just the previous slide) + cross-video OCR cache | OCR | proportional to repeated slides | S | low |
| B-9 | **P1** | CPU thread budgeting across Paddle / CTranslate2 / torch / OpenCV | all (CPU) | 10–30% *(est.)*; prevents slowdowns from oversubscription | S | low |
| B-10 | **P2** | Batch SigLIP2 embeddings across segments | embed | 2–4× on this stage *(est.)* | S | low |
| B-11 | **P2** | Faster segmentation decode (downscaled / low-fps / HW decode) | segment | 2–5× on this stage *(est.)* | M | medium (boundary precision) |
| B-12 | **P2** | Per-slide progress reporting (real percentages) | UX | perceived speed | S | none |
| B-13 | **P2** | Run ingestion in a separate worker process + persistent SQLite job queue | ops | keeps the API responsive; survives restarts | M | low |
| B-14 | **P2** | Search side: cache loaded FAISS/BM25 indices in memory | search | removes 2 disk loads + 2 BM25 refits per video per query | S | low |
| B-15 | **P3** | Paddle high-performance inference (OpenVINO / ONNX Runtime / TensorRT) | OCR | 1.5–3× *(est.)* | M | medium–high (Linux only, version-sensitive) |
| B-16 | **P3** | Re-evaluate the OCR model (see `src/ocr/model-selection-plan.md`) | OCR | depends on model | L | high |

---

### B.2 Details

#### B-0 (P0) Measure first

- Choose one reference lecture (e.g. 60 min, 1080p, ~50 slides) and one short clip (~5 min) as the regression set.
- Add `scripts/profile_ingestion.py`: it runs `run_ingestion_pipeline` on a video, records each stage's wall time, number of `PPStructureV3.predict` calls, keyframe count, ASR audio duration, peak RSS, and writes JSON to `data/logs/profile_*.json`.
- Store per-stage timings on the job (`jobs.timings_json`, new column) so the UI and the team can compare runs.
- Log the **actual** device for every engine at startup (`paddle.device.get_device()`, `WhisperModel` device, torch device). B-3 depends on this.

#### B-1 (P0) Stop running PP-StructureV3 twice per slide

**Problem.** `_PPStructureV3Singleton` keeps a **one-entry** cache (`ocr.py:167`, `:245`, `:352`). The orchestrator runs the whole OCR loop over every keyframe first, then the whole figure loop (`orchestrator.py:367-407`). When the figure loop asks for keyframe 1, the cache holds keyframe N, so every slide except the last goes through `engine.predict` **a second time**. The docstring's "0 duplicate inference latency" is only true for the last slide.

**Fix (pick one):**

- (Preferred) Merge stages 3 and 4: one loop calls `process_keyframe` once and returns `(OCRResultRecord, figures)`. Keep the `BaseOCREngine`/`BaseFigureDetector` interfaces for the mock and other engines. Add an optional `process_combined()` that the PP-StructureV3 engines implement.
- (Minimal) Interleave the two calls per keyframe in the same loop, or turn the cache into a small LRU dict keyed by path.

**Test.** Unit test with a fake engine that counts `predict` calls: expect exactly `len(segments) - reused` calls.

#### B-2 (P0) OCR on a ≤ 720p copy of the keyframe

**Problem.** Keyframes are grabbed at native resolution (`ffmpeg -q:v 2`, `segmenter.py:64-110`). The repo's own benchmark shows PP-StructureV3 is 2–2.6× faster at ≤ 720p with **the same** text F1 (85.6 → 85.7) and formula similarity (65.5 → 65.2).

**Fix.** Before `engine.predict`, resize so the long side is ≤ `OCR_MAX_SIDE` (default 1280) with `cv2.INTER_AREA`, and pass the `np.ndarray`. Keep the full-resolution JPEG for thumbnails, the embedder and the VLM verifier. Bboxes are already normalized, but `_process_keyframe_locked` must then take `width/height` from the **resized** array (it already does for `np.ndarray` input).

**Note.** The benchmark's `video480` subset (real 480p video frames with compression artifacts) was *slower* (16.4 s) than a clean 480p resize (8.0 s), probably because noise creates extra text boxes. That is a reason to grab keyframes as high quality and resize once, not to use lower-quality video renditions.

#### B-3 (P0) Actually use the GPU (where one exists)

**Problem.** `requirements-ml.txt:20` installs `paddlepaddle` (the **CPU** wheel), while `.env.example` and `docker-compose.yml` set `OCR_DEVICE=cuda`. `resolve_ocr_device` then quietly falls back to CPU with only a warning (`ocr.py:142-157`). In Docker with an NVIDIA GPU, OCR, the slowest stage, therefore runs on CPU anyway.

**Fix.**

- Add a GPU build target: install `paddlepaddle-gpu` (CUDA 12.x wheel from Paddle's package index) in a separate `requirements-gpu.txt` / Docker build arg `GPU=1`. Keep the CPU wheel as default for laptops.
- Turn the silent fallback into a loud startup log line (B-0), and optionally fail fast when `OCR_STRICT_DEVICE=1`.
- Do the same check for ASR: confirm the log says `device=cuda, compute=float16`. CTranslate2 needs the cuBLAS/cuDNN versions it was built against; the `LD_LIBRARY_PATH` setup in the Dockerfile suggests this has broken before.

**Risk.** `src/ocr/model-selection-plan.md` records that the Paddle GPU stack was fragile on Kaggle (CUDA mismatch with torch). In our own Docker image we control both, but pin the CUDA versions together and test the image once.

#### B-4 (P1) ASR speed-ups (faster-whisper)

Current call: `WhisperModel(size, device, compute_type)` + `model.transcribe(word_timestamps=True, beam_size=1, vad_filter=True)` (`asr.py:237`, `:274`).

1. **Batched inference.** Use `BatchedInferencePipeline(model).transcribe(..., batch_size=ASR_BATCH_SIZE)` (default 8 on CPU, 16 on GPU). The faster-whisper README reports small-model CPU 2m37s → 1m06s (~2.4×) and large-v2 GPU 1m03s → 17s (~3.7×). It uses VAD chunks and supports `word_timestamps`. Batching needs more RAM/VRAM.
2. **`cpu_threads`.** faster-whisper uses 4 CPU threads by default. Set `cpu_threads=ASR_CPU_THREADS` (e.g. `physical_cores // 2` while OCR runs alongside; see B-9).
3. **Model size by device.** CPU: `base.en` for `basic` mode, `small.en` for `deep`. GPU: `small.en`, or `distil-large-v3` / `large-v3-turbo` when accuracy matters. Benchmark WER against speed on the reference lecture before changing the default.
4. `condition_on_previous_text=False`: small speed-up, and it avoids hallucination loops on long lectures.
5. Word timestamps cost extra alignment time. They are used for `asr_words_json` and for mapping words to slides, so keep them. If profiling shows they are expensive, segment-level timestamps are enough to assign text to slides.

#### B-5 (P1) Restructure the pipeline so OCR does not wait for ASR

Today, `asyncio.gather(segments_task, asr_task)` (`orchestrator.py:343`) blocks OCR until ASR finishes. OCR only needs the keyframes; ASR is only needed when mapping words to segments and embedding text.

```text
Before:  [ seg ‖ ASR ] ──► OCR ──► figures ──► embed      (wall ≈ max(seg, ASR) + OCR + embed)
After:   seg ──► OCR+figures ──► image embeddings ─┐
         ASR ──────────────────────────────────────┴─► word→segment mapping, text embeddings, index
                                                     (wall ≈ max(seg + OCR, ASR) + text-embed)
```

On a GPU box this is close to "free" time. On CPU the two compete for cores, so combine it with B-9 thread budgets. Even then, the gain is large when ASR and OCR are of similar length (both about 10–30 min on CPU for a 1 h lecture).

Optional next step: stream keyframes from the segmenter into an OCR queue so OCR starts on slide 1 while segmentation is still running.

#### B-6 (P1) Make `basic` vs `deep` mean something

`mode` is accepted by the API and stored on the job, but the orchestrator ignores it. Proposal:

| | basic (default upload) | deep (`/reprocess`) |
|---|---|---|
| OCR | PP-OCRv6 det+rec only (2.7 s/img, F1 76.7, no formulas) | PP-StructureV3 (layout + formulas + figures) |
| Figures | skipped (`has_figures=False`) | PP-StructureV3 layout |
| ASR model | `base.en` (CPU) / `small.en` (GPU) | `small.en` or larger |

This gives users a searchable video quickly and an upgrade path. It depends on fixing the reprocess bug (A.1-2). The shared Paddle lock already exists; PP-OCRv6 needs its own small singleton.

#### B-7 (P1) Trim PP-StructureV3 to what we use

The engine is built with chart, seal, orientation and unwarping off (`ocr.py:198-209`), but **table recognition** (table classification, cell detection and structure models) and **region detection** are still on by default. The code never fills `FigureRecord.table_data` (always `None`).

- Try `use_table_recognition=False`, `use_region_detection=False`. Check on the OCR benchmark that text inside tables is still recovered well enough; it may then come only from the layout and OCR path.
- Set `text_det_limit_side_len` / `text_det_limit_type` explicitly. PaddleOCR's docs mention a detection side length of ~1200 with the mobile OCR models. This pairs with B-2.
- Verify exact parameter names against the installed `paddleocr` version (3.x docs differ between `enable_hpi`/`use_hpi` and similar names).
- Re-run `src/ocr/benchmark` before and after, and accept the change only if BoW F1 and formula similarity stay within ~1 point.

#### B-8 (P1) Reuse OCR for any repeated slide

`plan_ocr_reuse` compares each keyframe only with the **previous** one (`orchestrator.py:156-176`). Lecturers often go back to an earlier slide (agenda, recap). Compare against **all** earlier keyframes in the video; a linear scan over ≤ a few hundred 64-bit hashes is microseconds. Optional extension: a cross-video cache table `ocr_cache(dhash, result_json)` so the same slide deck in several lectures (or a re-upload) skips OCR completely. Use a stricter threshold across videos (e.g. ≤ 2 bits) to stay safe.

#### B-9 (P1) Thread budgets on CPU

Paddle (MKL-DNN/OpenMP), CTranslate2, torch and OpenCV each default to "use many cores". When segmentation, ASR and OCR run together, they oversubscribe the CPU and context switching eats the gain. Add one config block that sets:

- `OMP_NUM_THREADS` / Paddle `cpu_threads` for OCR,
- `cpu_threads` for faster-whisper,
- `torch.set_num_threads()` for SigLIP2,
- `cv2.setNumThreads()` for the segmenter,

with defaults that split the physical cores (e.g. OCR 50%, ASR 40%, the rest for segmentation and embedding), all overridable through env.

#### B-10 (P2) Batch the embedder

`SigLIP2DenseEmbedder.process` encodes one image and the text chunks of one segment per call (`embedder.py:267-420`), called in a Python loop over segments. Add `process_batch(items)` that encodes images in batches of 16–32 and all text chunks together, then does the same weighted pooling per segment. The docs already list `batch_size=32` as a hyperparameter, but the code does not use it. The gain is real but small in absolute terms (this stage is short next to OCR and ASR).

#### B-11 (P2) Cheaper segmentation decode

PySceneDetect with `frame_skip` still decodes every frame at full resolution through OpenCV (mostly one thread). Options, in order of safety:

1. Pass `downscale` explicitly to the `SceneManager` (slides do not need 1080p to detect changes), and try the PyAV backend with threading.
2. Decode with ffmpeg at `fps=2,scale=320:-1` piped as raw gray frames (multi-threaded C decode), then run the same content detector on the small frames.
3. Use `-hwaccel cuda` when a GPU exists.

While doing this, grab keyframes from the same pass instead of spawning one `ffmpeg` per segment (`segmenter.py:298`). That spawn cost is small, but it adds up at ~50–100 slides. Check boundary precision on the reference set; this stage feeds everything else.

#### B-12 (P2) Real progress

Progress jumps 20 → 40 → 60 → 80 → 95 at stage starts. Update `progress_percent` per processed slide during OCR (e.g. every 5 slides, so SQLite is not hammered) and per ASR segment (faster-whisper yields segments with `end` timestamps against the known duration). This changes no compute time but makes long runs feel much better and makes slow stages obvious.

#### B-13 (P2) Ingestion worker process + persistent queue

Ingestion runs inside the uvicorn process via `BackgroundTasks`. Heavy native work competes with request handling. A restart drops running jobs and leaves them stuck in `queued`/`ocr`. Proposal: `backend/worker.py` polls `jobs WHERE status='queued'` (SQLite, `UPDATE ... RETURNING` to claim a job), runs with a configurable concurrency (1 on CPU), and marks stale running jobs as failed or re-queued at startup. Run it as a second service in `docker-compose.yml`. This is mainly robustness, but it also allows separate model warm-up and clean CPU/GPU pinning.

#### B-14 (P2) Search side: stop reloading indices per query

Every search builds `SearchIndexManager(video_id)` **twice** per target video (`retrievers.py:38`, `:64`). Each build reads `dense.faiss` and `metadata.json`, re-tokenizes every segment and refits BM25. For a corpus search over N videos that is 2N loads per query. Add a process-level LRU cache keyed by `(video_id, mtime of metadata.json)`, invalidated on reindex, ingest and delete. Also load the candidate segments in `_verify_candidates` with one `IN (...)` query instead of one query per candidate.

#### B-15 (P3) Paddle high-performance inference

PaddleOCR 3.x has a high-performance inference plugin (OpenVINO / ONNX Runtime on CPU, TensorRT on GPU). It is Linux-only and sensitive to versions. Worth a timed experiment in the Docker image after B-1 to B-7, not before.

#### B-16 (P3) Different OCR model

`src/ocr/model-selection-plan.md` already compares alternatives (e.g. VLM-based OCR on GPU). Changing the model is a quality decision more than a speed one. Revisit only if B-1 to B-7 are not enough.

### B.3 Rough impact for a 60-min, 50-slide lecture on CPU *(est., to confirm with B-0)*

| Stage | Today | After P0 (B-1, B-2) | After P0+P1 (B-4..B-9) |
|---|---|---|---|
| OCR + figures | 50 × ~2 passes × 8–20 s ≈ **15–30 min** | 50 × ~8 s ≈ **7 min** | basic: 50 × ~2.7 s ≈ 2 min; deep: ~5–7 min (fewer slides after dedup) |
| ASR (small.en int8) | **21–30 min** | same | ~8–12 min (batched + threads), less with `base.en` in basic mode |
| Wall time (stages overlap partly) | **~40–60 min** | ~30–40 min | **~10–15 min** (B-5 overlap) |
| With a working GPU (B-3) | — | — | a few minutes end to end |

### B.4 Recommended order of work

1. B-0 profiling script + device logging (gives the baseline numbers).
2. B-1 + B-2 (small, safe, largest CPU win), then re-measure.
3. B-3 GPU image, if the demo/deploy machine has an NVIDIA GPU.
4. B-4 ASR batching + threads, B-9 thread budgets, B-5 pipeline overlap.
5. B-6 basic/deep (with the reprocess fix) and B-7/B-8 OCR trimming and reuse.
6. P2 items as time allows; B-14 is a quick win for search latency.

---

## Part C — Progressive (stage-by-stage) indexing with live progress

**Goal.** A video is indexed stage by stage, and each stage reports its own live progress. After **each** stage finishes, the video can already be searched with whatever is indexed so far. Results are marked as coming from a partial index, and their quality is not guaranteed.

### C.1 Current state

| Area | Today | Where |
|---|---|---|
| Segments in DB | Created only at the very end, after OCR, figures and embedding | `orchestrator.py:433-470` |
| Search index | `dense.faiss` + `metadata.json` written once at the end (stage 5) | `orchestrator.py:485-507` |
| Progress | Fixed values (20/40/60/80/95) set when a stage *starts*; nothing happens inside a stage | `orchestrator.py:316-423` |
| Status | `video.status = processing` until everything is done | `db_models.py` |
| Frontend | Polls `GET /jobs/{id}` every 2 s, only right after an upload in the same tab, and only reacts to `completed`/`failed`. Processing videos cannot be previewed, selected or searched. | `App.tsx:111-160`, `:259-320`, `:335` |
| Ranker | The relevance gate keeps a candidate only if its text matches the query or its dense cosine ≥ 0.60 (`RANKER_DENSE_MIN_COSINE`). A segment with **no text yet** passes only through the cosine rule, and SigLIP2 text-to-image cosines are usually far below 0.60. As it stands, a visual-only index would return almost nothing. | `ranker.py:62-77`, `:135-150` |

### C.2 Stages and what becomes searchable after each

```text
               ┌──────────────── ASR (faster-whisper, streamed) ─────────────────┐
upload ─► S1 Segment + keyframes ─► S2 Visual embed ─► S4 OCR+figures (batches of N slides) ─► S5 Finalize
                                    │ publish v1     ASR done ─► S3 publish speech   │ publish every N   │ final publish
```

| Stage | Work | Published when it finishes | Searchable with | Expected quality |
|---|---|---|---|---|
| S1 `segmenting` | Scene detection + keyframes (+ dHash) | **Segment rows are written to the DB immediately** (empty OCR/ASR). The timeline and thumbnails become available. | — (nothing searchable yet; preview/scrubbing works) | — |
| S2 `visual_indexing` | SigLIP2 **image** vector per keyframe (batched, B-10) | Index v1: dense = image vectors only, BM25 empty | Visual similarity, plus the VLM verifier looking at the keyframe | Low–medium. Works for "the slide with a bar chart"-style queries. |
| S3 `transcribing` (runs **in parallel** from upload time) | ASR; words mapped to segments when done | Index v2: BM25 over ASR text; dense = fuse(image, asr) | Speech + visual | Medium. Good for topics the lecturer talks about. |
| S4 `ocr` (+ figures, one PP-StructureV3 pass, B-1) | OCR slide by slide | Every **N slides** (default 10) or every 60 s: BM25 + dense updated for the finished slides | Speech + visual + OCR on the slides done so far | Rising toward full quality |
| S5 `finalizing` | Final fused vectors, final index, metadata export | `status = ready` | Everything | Full |

S3 and S4 finish in either order; whichever finishes first publishes first. If a stage fails (e.g. ASR crashes), the video keeps what earlier stages published. The job ends as `completed_with_errors` with the failed stage named, instead of throwing everything away.

### C.3 Key design points

**1. Store each embedding component separately, and fuse at publish time.** Today `SigLIP2DenseEmbedder.process` computes and fuses the image, OCR and ASR vectors in one call (`embedder.py:267-420`). Split it into `encode_images(batch)`, `encode_text(chunks)` and a pure `fuse(img, ocr, asr)` that reproduces today's formula exactly: `txt = norm(0.6·ocr + 0.4·asr)` (or whichever exists), then `final = norm((img + txt)/2)`. Keep component vectors per segment in `indices/{video_id}/components.npz`. A publish just re-fuses what exists. Nothing is re-encoded, and when all components exist the final vectors equal today's.

**2. Publishing is a full, cheap, atomic rebuild.** A lecture has ~50–200 segments. Rebuilding a flat FAISS index and BM25 from scratch takes milliseconds. To avoid half-written files while a search reads them:
- write `dense.v{n}.faiss`, then write `metadata.json` to a temp file and `os.replace()` it. `metadata.json` names the FAISS file and the version;
- readers open `metadata.json` first, then the file it names;
- delete versions older than n-1.

This also works with the index cache proposed in B-14 (key it by version).

**3. Per-stage progress model (new table, additive API).**

```text
job_stages
  job_id        FK jobs(id) ON DELETE CASCADE
  stage         TEXT   -- segmenting | visual_indexing | transcribing | ocr | finalizing
  status        TEXT   -- pending | running | done | failed | skipped
  done, total   INTEGER  -- seconds of audio / slides / frames, whatever the stage counts
  unit          TEXT   -- "s", "slides", ...
  message       TEXT
  started_at, finished_at
  PRIMARY KEY (job_id, stage)

videos (+ columns)
  index_version         INTEGER DEFAULT 0      -- bumps on every publish
  indexed_modalities    TEXT DEFAULT '[]'      -- e.g. ["visual","asr"]; ["visual","asr","ocr","figures"] when ready
  ocr_slides_done       INTEGER DEFAULT 0
```

- `GET /jobs/{id}` keeps its fields. `progress_percent` becomes a weighted sum of the stages. New fields: `stages: [...]`, `searchable: bool`, `indexed_modalities`.
- `GET /videos` and `GET /videos/{id}` gain `searchable`, `indexed_modalities` and `active_job_id`, so the frontend can re-attach to running jobs after a page reload.
- Existing clients keep working: `video.status` stays `processing`/`ready`/`failed`.

**Progress sources inside each stage:**
- segmenter: call `detect_scenes(..., duration=chunk)` in a loop for frame progress, then count keyframes extracted;
- ASR: faster-whisper yields segments lazily, so progress is `segment.end / info.duration`;
- OCR: slides done / slides to OCR (reused slides count as done);
- embedding: items done / total.

DB writes are throttled (at most one per second per job, or one per 5% change). Each write uses a short-lived session, so long stages never hold a transaction open.

**4. Live updates: Server-Sent Events, with polling kept as fallback.** Add `GET /jobs/{id}/events` (`text/event-stream`). The server checks the job row every ~0.5–1 s and sends an event when something changed. It reads from the DB, not memory, so it still works when ingestion moves to a worker process (B-13). Browser `EventSource` sends cookies on the same origin, so it fits Part A's auth without extra work. nginx needs a location with `proxy_buffering off` and a long `proxy_read_timeout`. The 2-second polling stays for older clients and as a fallback.

**5. Search over partially indexed videos.**
- `execute_search` already ignores `video.status`. It just needs the published index and segment rows, which now exist early.
- **Ranker:** for a segment whose text modalities are not indexed yet, skip the text-match gate and rank on the dense score alone. The VLM verifier (when enabled) becomes the real quality gate here, since it looks at the keyframe image. Ready videos keep the current gate unchanged.
- **Response (additive):** each `SearchHit` gets `partial_index: bool` and `indexed_modalities`. `SearchResponse` gets `warnings: ["'Lecture 3' is still indexing (visual, speech only) — results may be incomplete."]`.
- **Reprocess:** keep serving the old index until the new run's S2 publish replaces it. Segment IDs change, and hits on deleted IDs are already skipped in `_verify_candidates`.

**6. Frontend.**
- A per-stage progress list on the video card or preview: ✓ Segmented · ✓ Visual index · Speech 45% · OCR 12/50 slides.
- A "Searchable (partial)" badge once `searchable` is true.
- Partial videos can be selected for search and previewed (streaming already works; the timeline appears after S1).
- Partial results carry a "partial index" badge, plus the response warning shown in the chat stream.
- On page load, open an `EventSource` for every video with an `active_job_id`.

**7. Tests.**
- Unit: `fuse()` reproduces today's vectors.
- Unit: atomic publish (a reader never sees a FAISS file that doesn't match `metadata.json`).
- Unit: ranker keeps text-less segments only for partial videos.
- Integration (mock pipeline with controllable pauses between stages): search after S2 returns visual hits marked partial; after S3, ASR text matches; after S5, there are no partial flags and the results equal today's.
- Integration: job `stages` progress values only move forward; the SSE stream emits each stage transition; a failure in ASR still leaves an OCR-searchable video.

### C.4 How this fits the branches

| Item | Belongs in | Why |
|---|---|---|
| Pipeline restructure, stage table, publish logic, embedder split, ranker partial mode | **`feature/preprocessing-efficiency`, as its first milestone** | It rewrites the same ingestion code as B-1 (one OCR pass), B-5 (OCR not waiting for ASR), B-10 (batched embedding) and B-12 (real progress). Doing it in a separate branch would conflict with almost every B change. B-2, B-4, B-6 to B-9 then slot into the new stages. |
| SSE endpoint + new job/video fields | same branch | Small router/schema additions. They conflict with Part A only on the line where the login dependency is added. |
| Frontend progress UI + partial search | same branch, separate commits | Touches `App.tsx`/`VideoList.tsx`/`ChatStream.tsx`. Part A touches `App.tsx` too (login gate), so expect a small merge there. |
| Part A's `allowed_video_ids` in `execute_search` | `feature/user-management` | Unchanged. It is a different hunk from the partial-search warnings. |

Suggested commit order inside the branch:
1. `refactor(embedder): split encoding from fusion; store per-segment components`
2. `feat(index): versioned atomic publish`
3. `feat(pipeline): persist segments after segmentation; publish after each stage`
4. `feat(jobs): per-stage progress table + API fields`
5. `feat(jobs): SSE progress stream`
6. `feat(search): partial-index ranking + hit flags + warnings`
7. `feat(frontend): live per-stage progress + search on partial videos`

### C.5 Decisions to confirm

1. OCR publish granularity: every **10 slides / 60 s** (recommended), or only when the whole OCR stage is done (simpler, fewer index rebuilds)?
2. Live updates via **SSE** (recommended), or keep polling and only add per-stage fields?
3. When a later stage fails, keep the video searchable with what it has (`completed_with_errors`, recommended), or mark the whole job failed as today?

---

## Sources

- Repository code and docs as of commit `83ddbff` (paths cited inline).
- OCR measurements: `src/ocr/benchmark/results/report.md`.
- faster-whisper batched inference: [README](https://raw.githubusercontent.com/SYSTRAN/faster-whisper/master/README.md), [PyPI](https://pypi.org/project/faster-whisper), [PR #856](https://redirect.github.com/SYSTRAN/faster-whisper/pull/856).
- PP-StructureV3 options: [PaddleOCR 3.x PP-StructureV3 docs](https://paddlepaddle.github.io/PaddleOCR/main/en/version3.x/pipeline_usage/PP-StructureV3.html), [PaddleX PP-StructureV3 tutorial](https://paddlepaddle.github.io/PaddleX/latest/en/pipeline_usage/tutorials/ocr_pipelines/PP-StructureV3.html).
