# LPM pipeline trial (first 5 videos)

Re-runs LPM's preprocessing on the first 5 rows of LPM's `raw_video_links.csv`,
keeping LPM's output layout but replacing paid / manual / hard-to-install tools.
Run on 2026-11-04 on a laptop with an RTX 3060 12 GB.

## Tool replacements

| Step | LPM | This trial | Why |
|---|---|---|---|
| Download | youtube-dl | yt-dlp (720p mp4) | youtube-dl is unmaintained |
| Slide segmentation | MTurk (paid, manual) | PySceneDetect `ContentDetector`, threshold **8**, min slide 2 s | LPM's own automatic alternative; LPM's suggested `-t 2.0` over-segments (see below) |
| Slide image | ffmpeg | ffmpeg, frame 1 s before slide end | same |
| ASR | Google Cloud Speech (paid) | faster-whisper `large-v3-turbo`, GPU, word timestamps | free, local |
| OCR | Tesseract | RapidOCR (PaddleOCR models, onnxruntime) | Tesseract's Windows installer needs admin; PaddleOCR is the team's pick in `ocr-dev` |
| Figures (bbox + label) | MTurk / LayoutParser | **not run** | LayoutParser needs Detectron2 (hard on Windows) |
| Mouse traces | `get_traces.py` | **not run** | not needed for our task |

## Output layout (same as LPM)

```text
data/{speaker}/unordered/{video_id}/
  {video_id}.mp4, {video_id}.flac
  {video_id}_transcripts.csv   Word,Start,End        (whole video)
  segments.txt                 Start Time|t1|t2|...  (same encoding as LPM's Answer.startTimeList)
  slide_{nnn}.jpg
  slide_{nnn}_ocr.csv          text,left,top,width,height,conf
  slide_{nnn}_spoken.csv       Word,Start,End        (words inside the slide's time span)
  {video_id}.stats.csv         PySceneDetect per-frame metrics (for re-thresholding)
```

`segments.txt` and the per-slide CSV columns follow LPM's README and scripts; the
exact column layout inside LPM's own released files was not checked (they are only
in the Google Drive zip).

## Results: automatic segmentation vs LPM manual labels (±3 s)

Threshold sweep over all 5 videos (`scripts/sweep.py`):

| Threshold | Precision | Recall | F1 |
|---|---|---|---|
| 2 (LPM default) | 0.16 | 0.97 | 0.28 |
| 6 | 0.78 | 0.96 | 0.86 |
| **8** | **0.89** | **0.93** | **0.91** |
| 10 | 0.90 | 0.91 | 0.91 |
| 27 (PySceneDetect default) | 0.86 | 0.29 | 0.43 |

Per video at threshold 8:

| Video | Speaker | Length | LPM cuts | Auto cuts | Precision | Recall |
|---|---|---|---|---|---|---|
| 3ZA33n7BrRg | anat-1 | 80 min | 73 | 79 | 0.91 | 0.99 |
| DM4MWxnXOzM | anat-2 | 44 min | 24 | 24 | 1.00 | 1.00 |
| dC93OcrNX6c | bio-1 | 30 min | 19 | 25 | 0.76 | 1.00 |
| dEh_Zk9d0sE | bio-2 | 9 min | 4 | 9 | 0.33 | 0.75 |
| DZSEErNZ1d4 | bio-3 | 66 min | 79 | 73 | 0.93 | 0.86 |

Error cases seen:
- **Bullet animations** count as new slides (bio-2, 8–20 s: one slide revealing bullets one by one gives 5 cuts).
- **LPM label noise**: the "missed" bio-2 cut at 357 s has identical frames at 350 s and 357 s, so the manual label itself looks wrong.

## Other observations

- RapidOCR text is cleaner than LPM's Tesseract output on the same slide
  (e.g. anat-2 slide_008: LPM has `oxytocir`, `om oid`; RapidOCR reads `Oxytocin`, `Smooth muscle`).
- Timing: download ~1 min; segmentation ~20 min on CPU at full frame rate (could sample ~2 fps);
  ASR 7.5 min on GPU for 3.6 h of audio; OCR 5 min for 215 slides on CPU.

## Same pipeline on non-slide videos (2026-11-06)

Run unchanged (threshold 8, min slide 2 s, Whisper large-v3-turbo, RapidOCR PP-OCRv6) on
`data/extra_videos.csv` (`LPM_CSV=data/extra_videos.csv`). No manual labels exist for these,
so results are inspected by hand.

| Video | Category | Length | Segments | Median length | < 5 s | Longest |
|---|---|---|---|---|---|---|
| 3B1B *Eigenvectors and eigenvalues* (`PFDu9oVAE-g`) | Animation | 17 min | 137 | 4.1 s | 77 | 115 s |
| Cherno *POINTERS in C++* (`DTxHyVn0ODg`) | Screencast | 17 min | 77 | 7.4 s | 28 | 74 s |
| LPM anat-2 (`DM4MWxnXOzM`, for reference) | Slide | 44 min | 25 | 74.5 s | 0 | 250 s |

Findings:
- **3B1B: both failure modes at once.** Most segments are tiny (77 under 5 s), yet segment 49
  (327–442 s) spans ~6 different equation states (labels "Eigenvalue/Eigenvector" →
  "Scaling by λ ⇔ Matrix multiplication by" → identity matrix → (A−λI)v=0 → det = 0) because the
  changes are gradual. Its single keyframe shows only the last state.
- **3B1B OCR misses transient text.** "Scaling by λ ⇔ Matrix multiplication by" is on screen for
  ~20 s but appears in **0** OCR files. The π-creature is read as the Chinese character `六`
  (default `ch` model).
- **Cherno works better than expected.** The video is edited with hard cuts between talking head,
  IDE and zoomed views, so cuts are found. Code is read well when shown (`std::cin` in 31 OCR files,
  `#define` in 24) and a short-lived edit (`int* ptr` → `double* ptr`, ~489–520 s) is captured.
  33/77 segments are talking head with ≤ 2 OCR lines (speech only). Memory views give long hex
  strings that are noise for search.

## How to rerun

```bash
python -m venv .venv
.venv/Scripts/python -m pip install yt-dlp scenedetect pandas faster-whisper rapidocr onnxruntime nvidia-cublas-cu12 "nvidia-cudnn-cu12==9.*"
cd scripts
../.venv/Scripts/python download.py
../.venv/Scripts/python segment.py --threshold 8      # add --from-stats to reuse saved metrics
../.venv/Scripts/python asr.py                        # --device cpu --model small.en without a GPU
../.venv/Scripts/python ocr_and_spoken.py
../.venv/Scripts/python evaluate.py
```

`common.py` holds the paths to LPM's CSV and ffmpeg (override with `LPM_CSV` / `FFMPEG`).
