# Week 06 MVP deck: slide content

*Slide-by-slide content built from `draft.md`. Facts and numbers come from `context-brief.md` and the Week 05 decks. Each slide gives a title, on-slide text, and the visual to build. Lines starting with `>` are speaker notes and don't go on the slide.*

## Section colours

One accent colour per section, used on the frametitle rule, section divider and diagram boxes. Everything else stays neutral grey/black.

| Section | Colour | Suggested hex |
|---|---|---|
| Project analysis (motivation, problem) | Blue | `#2563EB` |
| CT analysis | Purple | `#7C3AED` |
| Feature specification (MoSCoW) | Green | `#16A34A` |
| System design | Orange | `#EA580C` |
| Development process & testing | Teal | `#0D9488` |
| Demo | Red | `#DC2626` |

---

## 0. Title

**Prompt-Guided Navigation in Lecture Videos**
MVP presentation · CS252 Computational Thinking · Group 05 · November 2026

---

## 1. PROJECT ANALYSIS (blue)

### Slide 1.1 Motivation
- Long lecture videos are everywhere: courses, recorded classes, MOOCs.
- Finding **one specific moment** across hours of video is still slow.
- Students remember what was **shown** (a slide title, a chart, a formula), not only what was said.

*Visual:* 3 lecture frames side by side (reuse `figures/motivation/lecture-*.jpg`).

### Slide 1.2 Who benefits *(added from instructor feedback)*
- **High-school and university students** reviewing recorded lectures, e.g. before an exam.
- **Self-learners** who collect or upload their own lecture videos (online courses, YouTube series).
- **Gain:** less scrubbing; they can find what was *shown*, not only what was *said*.

*Visual:* two simple persona icons with one line each.

### Slide 1.3 Why thumbnails don't help
- General video: a small thumbnail is enough to guess the context.
- Lecture video: you need the **details** (text, figures, speech) to know what a frame is about.

*Visual:* 3×3 general-video grid next to a 3×3 lecture grid (reuse the W05 thumbnail-grid slide).

### Slide 1.4 Existing tools fall short
| Tool | Failure on lectures |
|---|---|
| YouTube Ask Gemini | Ignores on-screen text; picks the wrong bar graph; not available on user uploads |
| Twelve Labs Search | Right slide ranked 2nd–25th; no deep reasoning (none of the top 10 correct) |
| LECTURE4ALL | Lecture-specific, but only a research demo |

**Our direction:** exploit lecture structure for accurate navigation on **user-uploaded** videos.

*Visual:* one Gemini failure screenshot and one Twelve Labs failure screenshot (`gemini-fail-01/02`, `twelvelabs-fail-01`).

### Slide 1.5 The problem, in plain words *(added from instructor feedback)*
*Visual:* speech bubble *"the slide with the bar chart comparing VGG to other models"* → arrow → player at **12:54**.

| | |
|---|---|
| **Input** | A lecture video + what you remember, in your own words |
| **Output** | The matching moments, best first: click to jump there |

> No jargon here ("prompt", "timestamp"); the next slide restates it technically.

### Slide 1.6 Problem definition (technical)
| | |
|---|---|
| **Input** | A lecture **video** (or a corpus of videos) + a natural-language **prompt** |
| **Output** | A ranked list of **timestamps**, each with a reason and a confidence |
| **Scope** | Videos only (a timestamp has no meaning for slide decks or image sets) · English |
| **Goal** | High accuracy with **minimal processing time** |

---

## 2. CT ANALYSIS (purple)

*One slide per pillar, each written as **Observe → Pattern → Decision** (the format from the revised W05 deck).*

### Slide 2.1 Decomposition
- **Structural:** 10 independent modules (5 offline, 5 online).
- **Data-driven:** split videos by type → each type is its own sub-problem.

*Visual:* table of cuts per 10 min by video type (slides 6–25, animation 53–200, screencast + camera 112–592, editor only 1–3; 22 videos).

> Theory check: each module passes the "when to stop decomposing" test (single responsibility, understandable, independently testable via mock stages).

### Slide 2.2 Pattern recognition
- **Pattern:** frames barely change during a slide → **piecewise constant**.
- **Decision:** index **~50 segments per hour**, not 3,600 frames.

*Visual:* a timeline strip with frames collapsing into segments.

> Theory technique: sequence analysis. Also template matching (the keyframe hash spots repeated slides) and rule/regex matching (intent parser).

### Slide 2.3 Abstraction
| Real world | Our model | Left out |
|---|---|---|
| Video | Ordered segments `[start, end]` | Frames inside a segment |
| Slide | Keyframe + OCR text + figures | Fonts, logos |
| Speech | Words with timestamps | Tone, filler words |
| Prompt | `{topic, on_screen_text, figure_type, temporal}` | Phrasing, typos |
| Answer | `(video, timestamp, reason, confidence)` | Exact frame |

Caption: *Keep only what search needs; drop the rest.*

> Theory terms: entity/data abstraction (this table); functional abstraction (stage interfaces); layered abstraction (frontend / API / pipeline / storage).

### Slide 2.4 Algorithm design
- **MVP:** parse prompt → keyword + semantic search → fuse scores → rank.
- **Planned:** a cost ladder: start cheap, stop once confidence ≥ τ.

*Visual:* cost ladder (captions ≈0 s → ASR ~2 min/h → OCR 5–15 min/h → visual embedding → VLM per query).

> The ladder is not implemented yet; say so if asked.

---

## 3. FEATURE SPECIFICATION (green)

### Slide 3.1 MoSCoW overview
| Priority | Feature | When |
|---|---|---|
| **Must** | Prompt → ranked timestamps in a lecture video (the core problem) | **MVP (now)** |
| **Should** | LLM summary of the content at the returned moments | Week 10 |
| **Could** | Generated notes explaining the topic of the prompt | Week 10, if time allows |
| **Won't** | Personalized study companion: deep math analysis, Q&A, long conversations | Out of scope |

> Rationale: Must is the smallest loop that proves our claim. Should and Could reuse the Must output (segments + text), so they add value cheaply. Won't is a different product.

### Slide 3.2 Must-have: what the MVP does
1. **Upload** a lecture video and watch processing progress.
2. **Segment** it into slides; **transcribe** the speech; **read** slide text and formulas.
3. **Search** with a natural-language prompt (keyword + semantic matching).
4. Get **ranked timestamps** with snippet, thumbnail and confidence.
5. **Click** a result and the player jumps to that moment.

### Slide 3.3 Should / Could / Won't: why this order
- **Should, LLM summary:** input is already structured (OCR + speech per segment), so an LLM call can summarize cheaply and grounded in the video.
- **Could, topic notes:** needs prompt-to-topic reasoning plus generation; more cost, less core.
- **Won't, study companion:** long conversations and deep math need a different system and evaluation; outside a navigation tool.

---

## 4. SYSTEM DESIGN (orange)

### Slide 4.1 General pipeline
*Visual:* two-lane diagram.
- **Offline:** Video → Segmenter ∥ ASR → OCR → Figure detector → Embedder → Index (SQLite + FAISS + BM25)
- **Online:** Prompt → Intent parser → Keyword search ∥ Semantic search → Score fusion → Verifier → Ranked timestamps

One line under the diagram: *Heavy work once, offline; search is light and read-only.*

### Slide 4.2 Architecture
- **Frontend:** React + TypeScript (upload, search, player).
- **Backend:** FastAPI with an async job queue; upload returns at once and the UI polls progress.
- **Storage:** SQLite (metadata) · FAISS (vectors) · BM25 (keywords) · local files (videos, keyframes).
- **Deployment:** Docker Compose, with Nginx in front.

*Visual:* box diagram Browser → Nginx → FastAPI → {SQLite, FAISS, BM25, files}.

### Slide 4.3 Offline modules
| Module | Choice | Key setting |
|---|---|---|
| Slide segmenter | PySceneDetect + dHash64 keyframe hash | threshold 8, 2 fps, min 2 s |
| Speech (ASR) | faster-whisper | `small`, word timestamps |
| OCR + formulas | PP-StructureV3 (PP-OCRv6 + PP-FormulaNet) | formulas → LaTeX |
| Figure detector | PP-StructureV3 layout | type + box |
| Embedder | all-MiniLM-L6-v2 | 384-d, normalized |

### Slide 4.4 Online modules
| Module | What it does |
|---|---|
| Intent parser | Rules extract figure type, quoted text and colours from the prompt |
| Keyword search | BM25 over slide text + speech |
| Semantic search | FAISS cosine similarity on embeddings |
| Score fusion | `BM25 + 2 × cosine`, **×1.2** if the slide has the requested figure type |
| Verifier | Optional VLM check on the top results |

### Slide 4.5 Design decisions
- **Segment, not frame,** as the unit *(pattern recognition)*.
- **Pluggable modules:** subgroups work in parallel, stages swap freely *(abstraction)*.
- **Keyword + semantic** search: exact on-screen strings **and** paraphrased concepts.
- **Same embedder** for slides and queries, so both live in one vector space.

---

## 5. DEVELOPMENT PROCESS (teal)

### Slide 5.1 How we worked
*Caption:* Temporal decomposition: the project as a sequence of phases.
*Visual:* phase strip Planning → Data → Research → Offline processing → App → Improvements.
- Each module researched on its own branch, joined through shared contracts.
- CT loop: build a draft → **measure** → find new patterns → refine.

> W05 called this strip "functional decomposition"; per the theory slides, phases over time are *temporal*. Functional = the pipeline steps (segment → transcribe → …).

### Slide 5.2 CT in practice (1): choosing tools
- **Observe:** a general OCR reader gets **0 %** of formulas; the formula-aware pipeline is **≈6× slower** on text-only slides.
- **Pattern:** slide text comes in types (paragraphs, formulas, tables).
- **Decision:** a layout-aware pipeline that routes each type to a specialist model.
- The same weighted-score method chose the ASR model (accuracy 0.45 / speed 0.40 / memory 0.15 → faster-whisper).

### Slide 5.3 CT in practice (2): tuning parameters
| Parameter | Experiment | Result | Choice |
|---|---|---|---|
| OCR input resolution | 5 resolutions × 49 slides | Accuracy flat; time 20.5 s → ~5.5 s per slide | **720p** |
| Segment threshold *t* | Sweep on 5 human-labelled lectures (3.6 h) | F1 0.28 (t=2) → **0.91 (t=8)** → 0.43 (t=27) | **t = 8** |

Caption: **Inductive reasoning:** measured samples → a general rule. Probable, not guaranteed: t = 8 breaks on screencasts.

> Screencasts at t = 8: 688 vs 3 segments. Finding the unapplied 2 s minimum from odd outputs was abductive reasoning (root-cause debugging).

*Visual:* two small line charts (time vs resolution; F1 vs t).

### Slide 5.4 Testing
- **Automated:** 67 backend tests in 3 tiers (unit per module, integration per API route, end-to-end pipeline).
- **Module benchmarks:** OCR on 50 lecture-slide pages (word F1 85 %, formula similarity 63 %); segmenter F1 0.91 against human page-turn labels.
- **Next:** a retrieval benchmark with hand-labelled queries (Hit@1, Hit@5, MRR) against Twelve Labs.

> Only claim the retrieval numbers if the team runs them before the demo. Otherwise keep this as "Next".

---

## 6. DEMO (red)

### Slide 6.1 Live demo
1. Upload a short lecture clip and show processing progress.
2. Open a pre-processed lecture.
3. Prompt on **on-screen text** (a phrase visible on a slide).
4. Prompt on **speech** ("where the instructor explains …").
5. Prompt with a **figure type** ("the table of …") to show the figure boost.
6. Click a result and the video jumps to the moment.

> Run it with the real models enabled and the demo videos pre-ingested; the default config uses mock stages (see `context-brief.md` §3.2, §9). Avoid out-of-scope prompts unless "not found" has been fixed.

### Slide 6.2 Next steps (Week 10)
- LLM summary of returned moments (Should).
- Corpus-wide search; on-screen-text filter; duplicate-slide grouping.
- Retrieval benchmark vs baselines.

### Slide 6.3 Thank you
Questions & feedback
