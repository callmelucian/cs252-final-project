# New presentation draft

Here is the layout of the new presentation draft. Create a complete style using the same style as `D:\Code\CS252\cs252-final-project\docs\slides`.

- Keep everything simple and the slide layout minimal. The amount of text on the slide should be no more than this draft.
- For additional information required, please carefully check the repo.

## Motivation

### Slide 1

- Lecture videos (and especially long lecture videos) are popular in this age.
- The ability to quickly navigate through desired frame(s) in a large lecture video corpus is limited.
- Show 3 different popular frame of a slide lecture video.

### Slide 2: Traditional method

- Traditionally, we usually browse video by quickly scan the thumbnails. This is a very good feature of YouTube.
- However, there are 2 main limitations to this method (the second one is our main motivation):
  - When it comes to browsing multiple long videos within a corpus, traditional methods cost a lot of time.
  - For general purpose videos, it is relatively easy to guess the context certain frames displayed in small size by scanning through it. However, for video lectures, we have to look at the details (texts, images, graphs, listen to the audio, etc.) to extract context of a frame.
  - *Show a (3x3) grid of 9 general video frames, beside a grid of 9 lecture video frames*

### Slide 3: Existing tools (YouTube's Ask Gemini)

*Summarize the content of the slides in `D:\Code\CS252\cs252-final-project\docs\slides` about Ask Gemini in 1 slide*

### Slide 4: Existing tools (Twelve Labs)

*Also summarize in 1 slide*

### Slide 5: What we learned

*Copy the 10th slide in `D:\Code\CS252\cs252-final-project\docs\slides`*

## Problem definition

### Slide 6: Problem definition

- Input:
  - A single video or corpus of videos (user-uploaded or our preloaded corpus).
  - A natural-language prompt (e.g. a graph showing the performance of different neural networks on CIFAR-10).
- Output: A ranked list of timestamps pointing to the most relevant moments
- Scope:
  - Current: English prompts + video content
  - Future: Expand to Vietnamese language
- Goal: Design a system that achieve high accuracy while minimizing processing time

## Pillars of CT

### Slide 7: Structural Decomposition

- Divide the system into indepedent modules that can be developed by different subgroups in the team:
    - Backend, system, storage
    - Dataset & query collection
    - OCR, visual embedding
    - ASR, graph/chart understanding
    - Semantic search & knowledge reasoning
- Tasks are delegated as in the artifact: https://claude.ai/artifact/UwNAqQfdiUqw5QL9BMiZL2#tasks, only list who do what

### Slide 8: Data-driven Decomposition

- Videos can be categorized:
  - Social science slides: text + images *(focus)*
  - Chem / bio slides: figures + text +
  speech *(focus)*
  - CS slides: code, network figures, graphs *(focus)*
  - Math slides: complex formulas *(focus)*
  - Animation-heavy
  - Screencast / live coding
- Later we will use this to justify our parameter fine-tune process

### Slide 8: Functional decomposition

- Project pipeline: Planning -> data -> research -> offline
processing -> app -> improvements.
- Used to divide our project into smaller phases with achievable goals.

### Slide 9: Abstraction

*Same as 14th slide of first slide*

### Slide 10: Pattern recognition & Algorithmic design 1

*Inspirations from Mr. Thanh feedback on our feature presentation last week*

- Pattern:
  - Different queries can be retrieved using different input sources (visual, audio, texts on screen, transcript, video chapters, actual slide PDF/PPTX, etc.).
  - Processing different input sources have different computational cost.
- Algorithmic design: Depending on what kind of input sources are provided, which start with the cheapest source of input and return the output whenever the algorithm obtain a certainty above some threshold.

*Draw a quick diagram of the input sources order, estimate only*

### Slide 11: Pattern recognition & Algorithmic design 2

- Pattern: Texts on slides can be categorized into multiple types: Titles & paragraphs, math formulas, tables.
- Algorithmic design: We use different `PaddleOCR` models to process different types of texts. Draw a small diagram to summarize this artifact: https://claude.ai/artifact/5fFsnBxRfBcq8uA5vVMijv

## Solution overview

### Slide 12: Solution overview

*Copy the 17th slide of the first presentation*

## Parameter finetuning

### Slide 19: Parameter finetuning

- During the development of the OCR module, we observe that different image resolution result in different speed.
- We try 5 different resolutions to analyze the speed/accuracy trade-off.
- Result: Draw graphs visualizing results from `D:\Code\CS252\cs252-final-project\src\ocr\benchmark\results\report.md`.

### Slide 20: Justification (time)

- The speed of the model scales with the input size of the image, reducing the resolution significantly reduce the size.
- It hits a floor below 720p because the input size of the image is not the bottleneck anymore.
- Select a frame in the benchmark set, display them in 5 different solutions and write down their size below the 5 images.

### Slide 21: Justification (accuracy)

- Texts has high visual & linguistic redundancy, and the model relies on coarse geometry, not fine pixels.
- As human, we can still tell where is the contours/edges of a blurred text.
- *Render a character (of some font) to an image, 3 copies, for each copy we reduce the resolution*

## Outro

### Slide 22: Thanks for listening