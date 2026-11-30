# Open Decisions for the Team

Two problems from the 30 Nov 2026 project audit cannot be fixed without a team decision. The other audit bugs are fixed on branch `ccr-7080bd4f-uh61hg`.

Each section says what is wrong now, the options, and a recommendation. Record the decision under **Decision** and link the commit that implements it.

---

## 1. "Select all" does not search more than one video (audit M5)

### What happens now
- The video list has a checkbox per lecture and a "Select all" toggle, which suggests that search covers every checked lecture.
- `handleSearch` in `frontend/src/App.tsx` sends one request with `target: { type: "video", id }` for a single video: the open one, else the first checked one, else the first ready one. The other checked videos are ignored.
- The backend can search several videos only as a **corpus** (`target.type: "corpus"`). A video belongs to a corpus only if `corpus_id` was given at upload. The frontend never creates corpora or sends `corpus_id`.

### Options

| Option | What changes | Pros | Cons |
|---|---|---|---|
| **A. New target type `"videos"` with a list of ids** | `SearchTarget` in `backend/app/schemas/search.py` accepts `{ "type": "videos", "ids": [...] }`. The orchestrator already loops over a list of video ids. The frontend sends the checked ready videos. `docs/api-documentation.md` gets updated. | One request, one ranked list, one Gemini verification batch per round. Small backend change. | API change. BM25 scores come from separate per-video indices, so they are only roughly comparable across videos (corpus search has the same issue today). |
| **B. Frontend sends one request per checked video and merges by confidence** | Only `App.tsx` changes. | No API change. | N requests and N Gemini calls per search. Each can take up to 90 s while climbing the model ladder, which costs quota and latency. Confidence values from separate searches are not normalised against each other. |
| **C. Remove multi-select** | Checkboxes and "Select all" are removed. Search covers the open video only. | Simplest, and the UI stops promising something it does not do. | Loses cross-lecture search. The spec's "Video & Corpus Management" section (1.1) plans multi-video corpora. |

### Recommendation
**Option A.** It keeps cross-lecture search with one verification batch per search, and it fits the existing orchestrator loop.

### Decision
_(to be filled in by the team)_

---

## 2. "Deep" preprocessing mode does nothing (audit M6)

### What happens now
- Upload and reprocess accept `mode: "basic" | "deep"`, store it on the job and log it. `PipelineOrchestrator.run_ingestion_pipeline` never reads it, so both modes run the same stages.
- The frontend always uploads with `'basic'` and has no deep option. `POST /videos/{id}/reprocess` with `"deep"` is the only way to request it.
- The feature specification (`docs/week03-topic-propose/features-specification.md`) says deep preprocessing is "a heavier, background multimodal pipeline run when permitted by the user (full figure extraction, detailed embeddings)". It does not say what basic leaves out. The week-6 context brief already flags this gap (item 1.1).

### Options

| Option | What changes | Pros | Cons |
|---|---|---|---|
| **A. Basic skips the figure stage, deep runs everything** | Basic: segmentation, ASR, OCR (text and formulas), embeddings and indexing. Deep: adds figure detection, and `chart_processor` chart extraction once it is integrated. The UI gets a basic/deep choice, or a "Run deep analysis" action that calls reprocess. | Matches the spec. Basic gets faster. Gives `chart_processor` a clear home. | The team must decide the exact stage split and add the UI control. Basic search loses the figure-type boost. |
| **B. Remove the mode** | Drop `mode` from the upload and reprocess API, the job table and the slides. Reprocess stays as a plain re-run. | Simplest, and nothing claims a feature that does not exist. | Drops a feature from the proposal. |

### Questions the team needs to answer
1. Is `chart_processor` going to be integrated into ingestion before the final presentation? If yes, option A gives it a natural place. If no, option B is the honest choice.
2. Under option A, which stages does basic skip: figure detection only, or OCR formula recognition as well?
3. Should the user pick the mode at upload, or upgrade a lecture to deep later through reprocess?

### Recommendation
**Option A** if `chart_processor` integration is planned; otherwise **option B**.

### Decision
_(to be filled in by the team)_
