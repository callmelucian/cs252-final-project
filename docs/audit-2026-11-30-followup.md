# Follow-up Code Audit (30 Nov 2026)

This is a second pass over `main` at `e5426a2`, after the first audit's fixes were merged (#8, #10).
It lists **only new findings**. The first audit's items (H1–H5, M1–M7) are not repeated.

**Baseline:** backend `python -m pytest` on Python 3.12 with the base requirements: 257 passed,
15 skipped. Frontend `npx tsc --noEmit`: passes. All the problems below get past both checks.

**Priority:** P1 = breaks a core flow or puts data at risk. P2 = wrong or slow behaviour users
will notice. P3 = cleanup, low risk.
**Fix now?** Yes = Claude can fix it in a session, with a regression test. Partly = some of it
can be fixed now, and the rest needs a team decision or real models. No = needs a decision,
real data or GPU calibration first.

## Summary

| # | Pri | Area | Finding | Fix now? |
|---|---|---|---|---|
| 1 | P1 | backend | Concurrent ingestions use up the shared thread pool, so search stalls. There is no job queue. | Yes |
| 2 | P1 | frontend | A lecture opened from the sidebar always shows "No slide segments". | Yes |
| 3 | P1 | backend | `/reindex` blocks the whole server and races with a running ingestion. | Yes |
| 4 | P1 | security | No backend auth. The login page accepts any password. The API port is open to the LAN. | Partly |
| 5 | P2 | frontend | A failed upload stays in the sidebar and cannot be deleted or reprocessed. | Yes |
| 6 | P2 | frontend | Each indexing video holds one SSE connection. With 6 or more, the browser stops sending other API calls. | Yes |
| 7 | P2 | backend | Every search reloads each video's index from disk twice and refits BM25. | Yes |
| 8 | P2 | backend | Reprocess overwrites the keyframes that the old, still-searchable segments use. Stale files stay on disk. | Yes |
| 9 | P2 | backend | Metadata export/import and `GET /metadata` drop the chart text read by chart_processor. | Yes |
| 10 | P2 | ranking | The "RRF" ranker adds raw BM25 scores to cosine×2. Scores are not comparable across videos. | No |
| 11 | P3 | backend | The mock verifier makes up reasons ("depicts ResNet skip connections") that the UI shows. | Yes |
| 12 | P3 | backend | `async` endpoints run synchronous SQLite work on the event loop (up to 5 s per lock wait). | Partly |
| 13 | P3 | docker | `backend/.dockerignore` does not exclude `data/`, so the local DB and logs are baked into the image. | Yes |
| 14 | P3 | frontend | A search result opens the preview by matching the title, so lectures with the same title get mixed up. | Yes |
| 15 | P3 | frontend | The sidebar loads only the first 100 videos, with no pagination. | Yes |
| 16 | P3 | frontend | The upload probe's blob URL leaks when the browser cannot read the file's metadata (e.g. `.mkv`). | Yes |
| 17 | P3 | backend | The offline verifier's `has_keyframe` is always true, so a missing keyframe still gets +0.10 confidence. | Yes |
| 18 | P3 | backend | An unreadable video is accepted with made-up 1920x1080/30 fps/0 s metadata and only fails later. | Yes (behaviour change) |
| 19 | P3 | retrieval | Figure-type cue words fire too often ("column space of a matrix" is treated as a table query). | No |
| 20 | P3 | ops | Builds are not reproducible: `uv:latest`, unpinned `torch`/`transformers`. | Partly |
| 21 | P3 | ops | Jobs interrupted at startup are failed globally. This is unsafe with more than one worker or instance. | Doc only |

## Fix status (branch `ccr-38510c97-nr4pgu`)

Each fix is its own commit, and each code fix has a regression test that fails without it.
After all fixes: backend 271 passed, 15 skipped; `npx tsc --noEmit` and `npm run build` pass.
Findings 2, 5 and the login note were also checked in Chromium against a running backend.

| # | Status | Commit | What changed |
|---|---|---|---|
| 1 | Fixed | `bae6564` | Ingestion has its own thread pool. `INGESTION_MAX_CONCURRENT_JOBS` (default 1) sets how many jobs run at once; the rest wait as `queued`. |
| 2 | Fixed | `9616d7d` | Opening a lecture loads its segments. Search hits are passed as `matchedEntries`. |
| 3 | Fixed | `3f7bfbd` | Reindex runs in a worker thread. It returns 409 `JOB_IN_PROGRESS` or `REINDEX_IN_PROGRESS`, and metadata import also refuses to run during a job. |
| 4 | Partly | `4c24202`, `7e63a00` | The API is published on `127.0.0.1` only, and the login page says sign-in is a demo. **Open:** real authentication (team decision, Part A). |
| 5 | Fixed | `3f76304` | Failed-upload rows are removed locally, and their reprocess button is disabled. |
| 6 | Fixed (not browser-tested) | `ac7f788` | At most 3 live job streams; further jobs are polled. Uploads go 2 at a time. |
| 7 | Fixed | `4dea8af` | One cached index load per video, reloaded when a new version is published. Readers no longer create index folders. |
| 8 | Fixed | `70dc205` | Keyframes go to `<video_id>/<job_id>/`. Old runs are removed once replaced; a failed run removes its own folder. |
| 9 | Fixed | `98e6f1a` | `FigureDetail` keeps `subtype`, `title`, `description` and `table_data`. |
| 10 | Open | – | Needs a team decision and calibration on real models. |
| 11 | Fixed | `ce56a5b` | The mock verifier names the words it matched instead of describing the image. |
| 12 | Partly | `fb1d207`, `3f7bfbd` | The stream and reindex routes run in the threadpool. **Open:** the DB work inside search and `StageTracker.flush` still runs on the event loop. |
| 13 | Fixed | `d26a2d0` | `data` and `*.db` are in `backend/.dockerignore`. |
| 14 | Fixed | `9616d7d` | Search results are matched to lectures by id only. |
| 15 | Fixed | `5c200ac` | `listVideos` reads every page. |
| 16 | Fixed | `5166537` | `onerror` revokes the probe's blob URL. |
| 17 | Fixed | `1190631` | The keyframe bonus requires an existing file. |
| 18 | Fixed | `9d3b761` | With a real segmenter, an undecodable upload gets 400 `VIDEO_UNREADABLE`. The mock segmenter still accepts any bytes. |
| 19 | Open | – | Needs the eval set. |
| 20 | Partly | `4c24202` | uv is pinned to 0.13.5. **Open:** pinning the ML packages needs a GPU test run. |
| 21 | Documented | `4c24202` | The Dockerfile and `docs/docker-guide.md` explain why the backend runs a single worker. |

---

## P1

### 1. Concurrent ingestions use up the shared thread pool, so search stalls
`backend/app/pipeline/orchestrator.py:456`, `:522`, `:621`. Search uses the same pool through `asyncio.to_thread` (`:997`, `:1011`).

Every ingestion stage (segmentation, ASR, OCR, index publish) runs through `asyncio.to_thread`,
which uses the event loop's default executor: `min(32, cpu_count + 4)` threads, so 8 on a 4-core
laptop. ASR and OCR keep their thread for the whole job. Nothing limits how many jobs run at
once. The status `queued` is only a label: every upload starts its pipeline right away, and the
upload dialog starts all queued files in parallel (`frontend/src/App.tsx:774`). Search needs the
same executor for the query embedding and for index loads, so it waits behind the ingestion
threads.

**Reproduced** with a fake ASR stage that blocks for 20 s, on 4 cores:
1 concurrent ingestion → search took 0.0 s; 8 concurrent ingestions → search took 18.1 s.
A real faster-whisper run blocks for minutes, so search goes past the frontend's 90 s timeout.
CPU and memory are also oversubscribed, because each job takes its own effort-level budget.

**Fix:** give ingestion its own executor. Add a job semaphore (`INGESTION_MAX_CONCURRENT_JOBS`,
default 1) so extra jobs really wait in `queued`. Document the new variable in the places
`AGENT.md` §4.1 lists. Test: N slow fake jobs plus one search that must return quickly.

### 2. A lecture opened from the sidebar always shows "No slide segments"
`frontend/src/App.tsx:400`, `:468`, `:1250`; `frontend/src/components/VideoPreview.tsx:15,49`.

On first load every video gets `entries: []`. `handleSelectVideo` then resets `entries: []`
again, even when the video's segments were fetched when its job finished. `VideoPreview` never
fetches segments itself, so the slide list for a lecture opened from the sidebar is always empty.
Search navigation has a related problem. `handleSelectSearchResult` writes the *hits* into
`video.entries` in the global list, which replaces the real segment list. It never passes the
`matchedEntries` prop, so the preview's "matched moments / all segments" toggle never shows up.

**Fix:** fetch `GET /videos/{id}` in `handleSelectVideo` and map the segments to entries. Keep the
hits in separate state and pass them as `matchedEntries`.

### 3. `/reindex` blocks the whole server and races with a running ingestion
`backend/app/routers/videos.py:139`, `backend/app/pipeline/orchestrator.py:854–892`.

- `reindex_video` is an `async` route. It awaits `self.embedder.process(...)` once per segment,
  directly on the event loop. With `USE_REAL_EMBEDDER=1` that is a SigLIP2 forward pass per slide
  (and the FAISS writes) with no `to_thread`, so every other request (search, SSE progress, video
  streaming) freezes until it finishes. The search path wraps the same call in `to_thread`;
  reindex does not.
- It has no `409 JOB_IN_PROGRESS` check like `/reprocess` has. If it runs while the video is
  being ingested, two writers rebuild the same index folder. Both load version *n*, both write
  `dense.v{n+1}.faiss`, and the last `metadata.json` wins. That can bring back segment ids that the
  ingestion already deleted from SQLite. Those hits are then silently dropped, or they
  replace the fresh index.

**Fix:** run the reindex body in a worker thread. Return 409 while a job is active. Add tests for
both.

### 4. No backend authentication; the login is a mock; the API is open to the LAN
`frontend/src/services/auth.ts:66–94`, `docker-compose.yml:10`.

Any password of 4 or more characters "signs in". The profile is made up from the email and
kept in `localStorage`. The backend has no auth at all, so every destructive endpoint (delete,
reprocess, corpus merge and delete) is open. The Docker setup publishes port 8000 on all
interfaces, which skips the frontend entirely. Anyone on the same network can delete every
lecture. This is Part A of `docs/plans/user-management-and-preprocessing-efficiency.md`, which
is not implemented yet.

**Fix now (partly):** bind the backend to `127.0.0.1:8000` in compose (the frontend reaches it
over the Docker network). Show a "demo sign-in, no real accounts" note on the login page.
**Needs the team:** real accounts or a shared API token (design decision, Part A).

## P2

### 5. A failed upload cannot be removed
`frontend/src/App.tsx` (`uploadSingleQueueItem`, `handleDeleteVideo`).

When an upload fails with an HTTP 4xx error (413 too large, 400 unsupported format), the
placeholder row keeps its local id `upload-q-…` with `status: 'failed'`. Delete then calls
`DELETE /videos/upload-q-…`, which returns 404. The handler shows "Could not delete" and keeps the
row. Reprocess also returns 404. The row stays until the page is reloaded.
**Fix:** treat ids that start with `upload-` (never accepted by the server) as local, and just
remove them.

### 6. One SSE stream per indexing video uses up the browser's connections
`frontend/src/services/api.ts:455`, `frontend/nginx.conf` (no `http2`), the Vite proxy.

Over HTTP/1.1 a browser opens at most 6 connections per origin. Each video being indexed keeps one
`EventSource` open for the whole job. With 6 or more videos indexing (one multi-file upload is
enough), search, listing and thumbnail requests wait in the queue until a job finishes. This
gets worse together with finding 1.
**Fix:** cap live streams (e.g. 3) and poll the rest every few seconds. Limit parallel uploads to 2.

### 7. Every search reloads every index from disk, twice
`backend/app/pipeline/retrieval/retrievers.py:38,64`, `backend/app/core/search_index.py:28`.

For each target video, the lexical and the dense engine each build a new `SearchIndexManager`.
Each one reads `metadata.json` and the FAISS file, tokenizes every segment text again and refits
BM25. A corpus search over N videos does 2N full loads per query. The constructor also runs
`mkdir`, so a search that races a delete creates an empty folder for the deleted video again.
**Fix:** load each index once per search and share it between both engines. Add a small LRU cache
keyed by `(video_id, version)`. Do not create the folder on read.

### 8. Reprocess overwrites keyframes in place
`backend/app/pipeline/ingestion/segmenter.py:207` (`seg_NNN.jpg` in `KEYFRAMES_DIR/<video_id>/`).

A new run writes `seg_001.jpg`, … into the same folder while the old segments are still live and
searchable. Until the first publish, thumbnails and the images sent to the verifier do not match
the old OCR and ASR text. When the new run finds fewer slides, the higher-numbered old files stay
on disk for good. When a reprocess fails after segmentation, the old segment rows point at new
images.
**Fix:** write keyframes to a per-job subfolder, switch to it when the segments are saved, then
delete the old folder.

### 9. Metadata round trip drops chart text
`backend/app/schemas/metadata.py:31` (`FigureDetail`), `backend/app/services/metadata_service.py`.

`figure_search_text` indexes a figure's `title` and `description` (filled by chart_processor), but
`FigureDetail` only has `type/bbox/dominant_colors/confidence`. Exporting drops them, an import
rebuilds the index without them, and `GET /videos/{id}/metadata` never shows them.
**Fix:** add optional `title`, `description` (and the chart data fields, if wanted) to
`FigureDetail`. Add a round-trip test.

### 10. Score fusion is not rank fusion, and scores do not compare across videos
`backend/app/pipeline/retrieval/ranker.py:148,161`.

`ReciprocalRankFusionRanker` adds raw BM25Plus scores (unbounded, often more than 10, and computed
with a different IDF in each video's index) to `cosine × 2`. Confidence is then
`score / top score`. In a multi-video search a short lecture's BM25 numbers decide the order,
and good dense-only hits get pushed below `min_confidence`.
**Needs the team:** choose real RRF (`1/(k+rank)`) or per-video min-max normalisation. Then
recalibrate `min_confidence`, `RANKER_DENSE_MIN_COSINE` and the gates with
`backend/scripts/eval_search.py` on real SigLIP2 and Gemini output. Claude can implement either
version behind a flag, but should not pick the thresholds without that data.

## P3

11. **The mock verifier makes up reasons:** `verifier.py:141`. This is the default
    (`USE_REAL_VERIFIER=0`). For queries that mention vgg, resnet or alexnet, the UI shows
    "Keyframe visually depicts …" whatever the slide shows. That breaks the "UI shows backend
    truth" rule. Remove the hard-coded reasons.
12. **Sync DB work on the event loop:** `upload_video`, `execute_search`, `stream_video` and
    `StageTracker.flush` run SQLAlchemy calls inside `async` code. With `busy_timeout=5000`, one
    lock wait can freeze the server for up to 5 s while ingestion writes. Make the plain handlers
    `def`, or move the DB work off the loop.
13. **`data/` is baked into the backend image:** `backend/.dockerignore` excludes uploads,
    keyframes and indices but not `data/`, so `COPY . /app` ships the developer's SQLite DB, logs
    and metadata in the image. Add `data`.
14. **Title-based matching:** `App.tsx:1005` matches `v.title === hit.videoTitle`. Two uploads
    with the same file name open the wrong lecture and mix their hits together. Match by id only.
15. **100-video cap:** `api.ts:293` asks for `limit: 100` once. Lectures after the first 100 never
    show up. Fetch pages until `total` is reached.
16. **Blob URL leak:** `App.tsx:637` revokes the probe URL only in `onloadedmetadata`. Add
    `onerror` that revokes it too.
17. **`has_keyframe` is always true:** `verifier.py:175` uses `p.exists() or len(str) > 0`. Use
    `p.is_file()`.
18. **Unreadable uploads are accepted:** `metadata_extractor.py:31` returns default 1920x1080,
    30 fps, 0 s when OpenCV cannot open the file. The upload returns 202 and fails later in the
    pipeline. Returning `400 VIDEO_UNREADABLE` would be clearer (an API change: update
    `docs/api-documentation.md`).
19. **Intent cue words fire too often:** `intent_parser.py:47`. "row", "column" and "matrix" mean
    table; "pipeline" and "architecture" mean diagram; "math" means equation. Linear-algebra and
    systems lectures get wrong figure-type boosts. Tune this with the eval set.
20. **Non-reproducible builds:** `Dockerfile:17` uses `uv:latest`, and `requirements-ml.txt` leaves
    `torch`, `torchvision` and `transformers` open-ended. Pin uv now. ML pins need a GPU test run
    by the team.
21. **Startup recovery assumes one process:** `fail_interrupted_jobs` (`orchestrator.py:320`)
    fails *every* non-terminal job. It is correct for the current single uvicorn worker, but it
    would kill running jobs if someone adds `--workers 2` or runs two backends on one DB. Add a
    note in the Dockerfile and docs.

## Suggested order of work

1. Findings 1, 3, 2, 5 (the core flows: upload many, search, open a lecture, recover from errors).
2. Findings 6, 7, 8, 9, 11, 13, 14, 16, 17 (small, separate fixes, one commit each).
3. Finding 4: the compose bind now; auth after the team decides on Part A.
4. Findings 10 and 19, with the eval set on real models.
