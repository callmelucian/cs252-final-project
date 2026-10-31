# Prompt-Guided Navigation in Lecture Videos

*CS252 Computational Thinking | Group 05*

*Members:*
- *Nguyễn Tấn Minh (leader)*
- *Trần Gia Huy*
- *Lý Trần Thái*
- *Nguyễn Đức Huy*
- *Bùi Đỗ Thiên Ân*
- *Trần Đăng Khoa*
- *Ngô Tấn Đạt*

---

## Summary

- **Problem.** Given a lecture video (or a folder of lecture videos) and a natural-language prompt, return the timestamps of the moments that match the prompt.
- **Gap.** Existing tools (YouTube's *Ask Gemini*, Twelve Labs Search) are general-purpose. On lecture videos they miss on-screen text, confuse charts and shapes, and stop at surface-level semantic matches.
- **Our angle.** Lecture videos have a strong structure: a sequence of slides, speech that talks about the slide on screen, and a small set of figure types. We build a navigation system around that structure, on videos the user uploads.

---

## 1. Motivation

High-school and university students often need one specific piece of information from a long lecture recording. Without a navigation tool, they have to scrub through frames or listen until the right sentence comes up. With a whole course of recordings, they may have to repeat this across many videos.

- A video timeline only shows time. It gives no clue which of ~30–50 slides holds the explanation.
- What a student remembers is often something **shown** (a slide title, a chart, a diagram, a code snippet), not something **said**. Transcript search alone cannot find it.

Some tools already let a user type a prompt and jump to a moment. However, they have clear limits on lecture videos, which we describe below.

---

## 2. Existing tools

Existing video retrieval tools are general-purpose. They are not tuned for lecture videos, where most of the useful content is text, charts and diagrams on slides.

### 2.1 Ask Gemini (YouTube)

**What it is.** An *Ask* button next to some YouTube videos opens a Gemini chat panel. The viewer can ask a question about the video, and answers often include clickable timestamps.

**How it works (from public Gemini documentation).**
- The video is sampled at about **1 frame per second**, and the audio track is encoded alongside it with a timestamp every second.
- Frames, audio, video metadata and the prompt go into one long-context multimodal model, which reasons over them and *writes* the answer, timestamp included.
- Since **1 September 2026**, Gemini supports *agentic video understanding*: the model plans which segment to load, fetches it, and can re-sample a stretch at a higher frame rate.

**Weakness for our problem.** Because it is general-purpose, Ask Gemini often fails to read on-screen text and to tell apart graphs, charts and shapes. These are exactly the cues students use to describe a moment in a lecture.

#### Failure cases

**Fail 1: on-screen text is ignored.**
*Video:* 3Blue1Brown, "Attention in transformers, step-by-step".
*Prompt:* "At which exact moment did the phrase 'I do not want to pet it' appear?"
The phrase is shown in large, clear text on screen, yet Gemini answers that it "does not appear anywhere in this video".

![Ask Gemini fail 1](Failure%20cases/YouTube%20Ask%20Gemini/fail-01.jpeg)

**Fail 2: the wrong bar graph.**
*Video:* Stanford CS231n, Lecture 9 "CNN Architectures".
*Prompt:* "At which moment did the lecturer show a bar graph describing the VGG model with 19 layers, compared with 6 other models?"
Gemini returns **1:03:07**, a slide with a *different* bar graph (17 models, top-1 accuracy). The described graph (ILSVRC winners, 7 bars, "19 layers" label on VGG) appears at **12:54, 15:30 and 47:24**.

| Gemini's answer (1:03:07) | Expected slide (12:54 / 15:30 / 47:24) |
|---|---|
| ![Ask Gemini fail 2](Failure%20cases/YouTube%20Ask%20Gemini/fail-02.jpeg) | ![Ask Gemini expected 2](Failure%20cases/YouTube%20Ask%20Gemini/expected-02.jpeg) |

**Fail 3: shapes are confused.**
*Video:* MIT 6.S191 (2024), Lecture 1 "Introduction to Deep Learning".
*Prompt:* "At which moment did the lecturer show a blue triangle with certain DL tasks?"
Gemini returns **8:25**, a diagram of nested *rounded rectangles* (AI ⊃ ML ⊃ DL). The blue triangle (a pyramid of LLMs, Computer Vision and Music Generation) appears at **12:39**.

| Gemini's answer (8:25) | Expected slide (12:39) |
|---|---|
| ![Ask Gemini fail 3](Failure%20cases/YouTube%20Ask%20Gemini/fail-03.jpeg) | ![Ask Gemini expected 3](Failure%20cases/YouTube%20Ask%20Gemini/expected-03.jpeg) |

**Limitation 4: not available everywhere.** Many videos have no *Ask* button at all (e.g. 3Blue1Brown, "Eigenvectors and eigenvalues"), and the feature cannot be used on videos the user uploads.

![Ask Gemini not available](Failure%20cases/YouTube%20Ask%20Gemini/not-integrated-with-gemini-04.jpeg)

### 2.2 Twelve Labs Search

**What it is.** Twelve Labs is a video-understanding platform. Its Search API (and the no-code Playground) lets a user upload videos into an index, type a text query, and get back a ranked list of clips with start and end times.

**How it works.**
- **Indexing (offline).** Each video is cut into short clips (by shot boundaries, or fixed 1–10 s chunks).
- **Embedding.** For each clip, the Marengo model produces a **512-dimensional** embedding per modality: **visual**, **audio** and **transcription**. These can be kept separate or fused into one vector, and are stored in a vector database.
- **Search (online).** The query is embedded with the same model and the clips are ranked by similarity. The user can choose which modalities to search and whether speech is matched lexically, semantically, or both.

**Weakness for our problem.** Like Ask Gemini, it is built for any kind of video. Similarity of embeddings captures *what a frame looks like* in general, not the specific text, chart or reasoning a student asks about.

#### Failure cases

**Fail 1: right answer, wrong rank.**
Same CS231n video and same prompt as Gemini Fail 2 (all modalities, lexical + semantic). Rank 1 is the "Case Study: VGGNet" architecture slide, which has no bar graph. The correct slide is only at ranks **2, 5, 9 and 25**.

![Twelve Labs fail 1](Failure%20cases/Twelve%20Labs%20Search/fail-01.jpeg)

**Fail 2: no deep reasoning.**
*Video:* 3Blue1Brown, "How might LLMs store facts".
*Prompt:* "At which frame did the author explain the key geometrical reason behind the fact that LLMs can learn a number of features much greater than their embedding dimension?"
The answer requires understanding the explanation (superposition: many nearly-orthogonal directions in high-dimensional space). Twelve Labs only returns frames that *look* semantically related (MLP matrix visuals). **None of the top 10** results is correct.

![Twelve Labs fail 2](Failure%20cases/Twelve%20Labs%20Search/fail-02.jpeg)

### 2.3 Lecture-specific tools: LECTURE4ALL

**What it is.** LECTURE4ALL (ACL 2025 demo) is a search tool built specifically for lecture videos. It stores lecture content in a vector database over a university lecture platform and returns timestamps for a free-text query.

**Limit.** It is still a research demo that comes with a paper, not a usable product, and it has no quality benchmark for prompt-based navigation. ([GitHub](https://github.com/uhh-hcds/lecture4all/tree/main), [paper](https://aclanthology.org/2025.acl-demo.59v2.pdf))

### 2.4 Conclusions

- **Availability.** Ask Gemini is only offered on some YouTube videos and cannot be used on our own uploads.
- **Design.** Ask Gemini and Twelve Labs fail in multiple cases because they aim at *general-purpose* video retrieval.
- **Visual cues.** Ask Gemini mostly fails on complex visual cues: on-screen text, specific charts, shapes.
- **Reasoning.** Twelve Labs ranks by embedding similarity, so it fails on prompts that need understanding, and often puts the correct moment below a look-alike.
- **Maturity.** The one lecture-specific tool is a research demo without a quality benchmark.

### 2.5 Our direction

We exploit the characteristics of lecture videos to build an application that gives **accurate prompt-guided navigation on user-uploaded videos**.

---

## 3. Problem definition

| | Description |
|---|---|
| **Input** | A single video, or a folder/corpus of videos, plus a natural-language prompt |
| **Output** | A ranked list of timestamps (with the video they belong to) pointing to the most relevant moments |
| **Scope** | English prompts on videos with English content |
| **Success** | The returned timestamp falls inside the moment the prompt describes (e.g. the right slide) |

---

## 4. Computational Thinking

### 4.1 Decomposition

We look at the problem from four views. Each view gives parts we can build, test or sample separately.

**View 1: Search strategy.** OCR (on-screen text), ASR (speech), graph/diagram understanding, figure visual search, semantic search, deep knowledge reasoning.

**View 2: Video categories.**

| Category | What the system must handle |
|---|---|
| Chemistry / biology, slide-based | Relationship between figures, slide text and the lecturer's speech |
| CS, slide-based | Code snippets, neural-network figures, graphs and diagrams |
| Animation-heavy | No discrete slides; meaning is carried by visuals and speech |
| Screencast / live coding | Small text that changes constantly |

**View 3: Prompt categories.**

| Type | Example |
|---|---|
| Speech-anchored | "where she explains backpropagation" |
| Visual-anchored | "the blue triangle with DL tasks" |
| On-screen text | "when 'I do not want to pet it' appears" |
| **Compound** | "a bar graph of VGG-19 *compared with* 6 other models" |
| Temporal | "the *second* time the diagram appears", "right after the proof" |
| Missing information | Vague or partly wrong prompts, or prompts about content that is not in the video |

**View 4: Project pipeline.** Preparation and planning → dataset collection and preprocessing → research on existing algorithms → offline processing → application implementation → improvements.

### 4.2 Pattern recognition

1. **A slide lecture is piecewise constant.** Frames barely change while a slide is on screen, then jump at a transition. We can index *slides*, not frames: about 50 segments for an hour instead of 3,600 frames at 1 fps.
2. **Speech is about the slide on screen.** A speech match and a visual match on the *same* slide reinforce each other, which is how compound prompts should be resolved.
3. **Speech and visuals complement each other.** Many figures contain no text, and many slide terms are never spoken. Each part of a prompt must go to the modality that carries it.
4. **Prompts share a small schema.** Most prompts are a *topic*, plus optional *on-screen text*, *visual constraint* (figure type, color, shape) and *temporal* constraint.
5. **Slides repeat.** Agenda, recap and repeated figures are near-duplicates (the VGG graph appears 3 times). Grouping them handles "the second time…" prompts and avoids duplicate results.

### 4.3 Abstraction

| Real world | Our model | Left out |
|---|---|---|
| Video | Ordered list of **segments** `[start, end]`, one per slide state | Every frame inside a static segment |
| Slide image | Keyframe + **OCR text** + **figures** (type, box, text, colors) | Fonts, decorations, logos |
| Lecturer's speech | **ASR words with timestamps**, grouped per segment | Tone, accent, filler words |
| Prompt | Structured query `{topic, on_screen_text, figure_type, visual_attrs, temporal}` | Exact phrasing, typos |
| Answer | `(video, timestamp, reason, confidence)` | Exact frame number |

The central record that every online step works on:

```text
Segment {
  video_id, start, end, keyframe_hash,
  ocr_text,
  figures:   [ {type ∈ {chart, diagram, image, table, equation, code}, bbox, text, colors} ],
  asr_words: [ (word, t) ],
  embeddings: { ocr_vec, asr_vec, keyframe_vec, figure_vecs }
}
```

### 4.4 Algorithm design

**Offline: build the index (once per video).**

| Step | What happens | Output |
|---|---|---|
| 1. Sample frames | Take about 1 frame per second from the video | Frame list |
| 2. Split into segments | Cut wherever two consecutive frames differ a lot (a slide change) | Segments `[start, end]` |
| 3. Transcribe speech | Run ASR on the audio, keeping the time of each word | Timed words |
| 4. Describe each segment | Pick one keyframe; run OCR on it; detect figures and record their type, text and colors; attach the words spoken during the segment | Filled `Segment` records |
| 5. Embed | Turn the slide text, the speech and the keyframe into vectors | Embeddings |
| 6. Index | Store everything in a keyword index and a vector index | Searchable index |

**Online: answer a prompt.**

| Step | What happens | Output |
|---|---|---|
| 1. Parse | Turn the prompt into the query schema (topic, on-screen text, figure type, visual attributes, temporal) | Structured query |
| 2. Filter | Drop segments that break a hard constraint, e.g. no bar chart, or the quoted text is not on screen | Candidate segments |
| 3. Score | Score each candidate by speech, slide text and visual match, and combine the scores | Score per segment |
| 4. Rank and group | Sort by score, merge near-duplicate slides, then apply the temporal constraint (e.g. "the second time") | Ranked list |
| 5. Verify (optional) | Let a vision-language model check the top few candidates against the prompt | Confirmed candidates |
| 6. Answer | Return the top results as (video, timestamp, reason), or "not found" if nothing scores high enough | Final answer |

---

## 5. Solutions

### 5.1 Baselines

We compare against:
- **Twelve Labs Search**: main baseline (works on uploaded videos, returns ranked clips).
- **YouTube Ask Gemini**: on the videos where it is available.
- **Simple OCR pipeline**: run lightweight OCR on sampled frames and do keyword matching.

### 5.2 Our initial solution

**Offline: preprocessing.**
- We prepare a lecture-video corpus with heavy, fully preprocessed information (segments, OCR, ASR, figures, embeddings).
- For user-uploaded videos, the system runs a basic preprocessing pipeline right away, and a heavier pipeline when the user allows it.

**Online: multi-method search.**
- **OCR/ASR search.** OCR and ASR run during preprocessing. At query time we use keyword and semantic search to match the prompt against slide text and speech.
- **Visual search.** Graphs, diagrams and other visual keypoints are detected and embedded during preprocessing. At query time we use semantic search or a lightweight vision-language model.
- **Compound search.** Parse the prompt into parts, send each part to the matching method, and combine scores on the same segment.

### 5.3 Evaluation

We evaluate in two phases.

**Phase 1: benchmark (during development).** Used to compare against the baselines and to measure each improvement.

| Item | Plan |
|---|---|
| Corpus | Collected lecture videos across the categories in View 2 (e.g. LPM dataset lectures, CS231n, MIT 6.S191, 3Blue1Brown) |
| Queries | 20 queries for initial testing; ~200 queries for benchmarking, balanced across the prompt categories in View 3 |
| Ground truth | Hand-labelled timestamp spans for each query |
| Metrics | Hit@1 / Hit@5 (timestamp inside a gold span), MRR, correct "not found" rate, latency |

**Phase 2: real users (after development).** Real users try the application on their own lecture videos and their own prompts. They judge whether each result lands on the moment they wanted and how easy the tool is to use. We use their feedback to find failure cases the benchmark missed and to improve the system.

---

## References

- Gemini API, video understanding — https://ai.google.dev/gemini-api/docs/video-understanding
- Gemini agentic video understanding (Sept 2026) — https://howaiworks.ai/blog/google-gemini-agentic-video-2026
- YouTube Ask button — https://geekflare.com/news/youtube-adds-gemini-ai-powered-ask-button/
- Twelve Labs Search guide — https://docs.twelvelabs.io/docs/guides/search
- LECTURE4ALL (ACL 2025 demo) — https://aclanthology.org/2025.acl-demo.59v2.pdf · https://github.com/uhh-hcds/lecture4all
- Lee et al., *Lecture Presentations Multimodal (LPM) Dataset*, ICCV 2023 — https://github.com/dondongwon/LPMDataset
- PreMind (Wei et al., 2025) — https://arxiv.org/pdf/2503.00162
