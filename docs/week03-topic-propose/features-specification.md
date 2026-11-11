# Project Features Specification: Prompt-Guided Navigation in Lecture Videos

## 1. Core End-User Features

### 1.1 Video & Corpus Management
* **Single Video Upload**: Allow users to upload an individual lecture video file for indexing and search.
* **Batch / Folder Ingestion**: Allow users to index a folder or corpus containing multiple lecture videos.
* **Tiered Preprocessing Mode**:
  * *Basic Preprocessing*: Fast, lightweight pipeline for immediate search readiness on newly uploaded videos.
  * *Deep Preprocessing*: Heavier, background multimodal pipeline run when permitted by the user (full figure extraction, detailed embeddings).

### 1.2 Prompt & Query Input
* **Natural-Language Prompting**: Support English natural language queries describing what was said, shown, or reasoned.
* **Supported Prompt Categories**:
  1. *Speech-anchored queries*: Searching what the lecturer said (e.g., *"where she explains backpropagation"*).
  2. *Visual-anchored queries*: Searching visual shapes, colors, or diagram cues (e.g., *"the blue triangle with DL tasks"*).
  3. *On-screen text queries*: Exact or fuzzy matches on visible slide text/code (e.g., *"when 'I do not want to pet it' appears"*).
  4. *Compound queries*: Joint multi-cue searches (e.g., *"a bar graph of VGG-19 compared with 6 other models"*).
  5. *Temporal / Relational queries*: Sequential or occurrence constraints (e.g., *"the second time the diagram appears"*, *"right after the proof"*).
  6. *Missing / Out-of-corpus queries*: Handling vague, mistaken, or absent content gracefully.

### 1.3 Interactive Results & Navigation
* **Ranked Timestamps**: Deliver a ranked list of relevant moments with video identification, timestamp, reason/explanation snippet, and confidence score.
* **Jump to Timestamp / Video Player**: Allow the user to click and directly scrub/navigate to the matching video moment.
* **Graceful "Not Found" State**: Output a clear "not found" response when confidence falls below acceptable thresholds, avoiding hallucinations.

---

## 2. Offline Processing & Indexing Pipeline Features

Every lecture video is processed into discrete, structured `Segment` units representing slide states rather than naive frame-by-frame storage.

### 2.1 Video Ingestion & Segmentation
* **Frame Sampling**: Uniform frame sampling (approximately 1 frame per second).
* **Slide Transition Detection / Segmentation**: Detect significant frame differences to segment the video into piecewise-constant slide states (`[start_time, end_time]`).
* **Keyframe Selection & Hashing**: Extract a representative keyframe and compute a perceptual/content hash (`keyframe_hash`) to identify recurring slides (e.g., agenda, recaps, repeated diagrams).

### 2.2 Audio & Speech Processing (ASR)
* **Speech-to-Text Transcription**: Run Automated Speech Recognition (ASR) with word-level timestamps.
* **Per-Segment Alignment**: Group spoken words and timestamps `(word, timestamp)` into their corresponding visual slide segments.

### 2.3 Visual & On-Screen Content Extraction (OCR & Figure Analysis)
* **Optical Character Recognition (OCR)**: Extract all visible text, slide headings, bullet points, and code snippets from keyframes.
* **Figure & Diagram Detection**:
  * Identify visual regions and classify figure types: `{chart, diagram, image, table, equation, code}`.
  * Extract bounding boxes (`bbox`), embedded chart/diagram labels, and dominant colors.

### 2.4 Multimodal Embedding & Dual-Index Storage
* **Vector Generation**:
  * OCR text embeddings (`ocr_vec`).
  * ASR speech transcripts embeddings (`asr_vec`).
  * Keyframe visual embeddings (`keyframe_vec`).
  * Dedicated figure embeddings (`figure_vecs`).
* **Dual Indexing**:
  * *Lexical / Keyword Index*: For exact on-screen text, code, and direct spoken terms.
  * *Vector Similarity Index*: For semantic concept matching and visual figure retrieval.

---

## 3. Online Search & Retrieval Pipeline Features

### 3.1 Prompt Parsing & Schema Extraction
* **Structured Query Decomposition**: Parse incoming natural-language prompts into a standard internal representation:
  ```json
  {
    "topic": "...",
    "on_screen_text": "...",
    "figure_type": "chart | diagram | image | table | equation | code | null",
    "visual_attrs": { "colors": [], "shapes": [] },
    "temporal": "first | second | after_proof | null"
  }
  ```

### 3.2 Filtering & Hard Constraints
* **Constraint Elimination**: Drop non-matching candidates before scoring (e.g., queries requiring a bar chart eliminate segments lacking charts; queries requiring explicit quoted text eliminate slides lacking those OCR terms).

### 3.3 Multi-Method Scoring Engine
* **Modality-Specific Matching**:
  * *Text/Lexical Match*: Evaluates prompt terms against OCR and ASR.
  * *Semantic Vector Match*: Evaluates topic similarity against speech and slide embeddings.
  * *Visual / Diagram Match*: Evaluates requested shapes, figure types, and colors against detected figure attributes.
* **Compound Fusion**: Combine multi-modal scores onto the same candidate segment where visual and speech cues reinforce each other.

### 3.4 Ranking, Deduplication & Temporal Ordering
* **Near-Duplicate Slide Grouping**: Group recurring slide segments (e.g., agenda slides appearing throughout a lecture).
* **Temporal Constraint Resolution**: Resolve ordinal and sequential constraints (e.g., select the $N$-th occurrence when prompted for *"the second time..."*).

### 3.5 Verification Layer (Optional / Re-ranking)
* **Vision-Language Model (VLM) Verification**: Rerank or verify the top-$K$ candidate keyframes against the user's prompt to ensure visual precision before presentation.

---

## 4. Evaluation & Benchmarking Features (Internal)

* **Pre-configured Evaluation Dataset Support**: Support testing against benchmark lecture corpora (e.g., LPM dataset, CS231n, MIT 6.S191, 3Blue1Brown).
* **Retrieval Metric Tracking**:
  * Hit@1 and Hit@5 accuracy against gold timestamp ranges.
  * Mean Reciprocal Rank (MRR).
  * True negative / correct "not found" rate.
  * Query response latency tracking.
* **Baseline Comparison Interfaces**: Hooks to benchmark outputs against Twelve Labs Search and YouTube Ask Gemini.
