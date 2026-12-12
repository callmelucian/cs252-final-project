# Dataset candidates for the benchmark corpus

*Team B · draft by Nguyễn Đức Huy · 2026-11-06*

Checked against the four video categories in `current-project-proposal.md` (View 2).
Counts and durations come from YouTube playlist metadata (yt-dlp, 2026-11-06)
and LPM's `raw_video_links.csv`.

## 1. Sources at a glance

| Source | Videos | Hours | Language | Category it covers | Ready-made labels |
|---|---|---|---|---|---|
| **LPM dataset** (ICCV 2023) | 334 | 186.8 | English | Bio/chem slide (+1 CS course) | Manual slide boundaries, OCR, ASR, figure boxes |
| **Stanford CS231n 2017** | 16 | 19.5 | English | CS slide | None |
| **MIT 6.S191** (all years) | 90 | 73.3 | English | CS slide | None |
| **3Blue1Brown** Neural networks / Linear algebra | 10 / 16 | 3.6 / 3.0 | English | Animation | None |
| **The Cherno** C++ series | 115 | 27.7 | English | Screencast / live coding | None |
| **Andrej Karpathy** Neural Networks: Zero to Hero | 10 | 19.4 | English | Live coding (Jupyter) | None |
| **Corey Schafer** Python Beginner Tutorials | 26 | 8.9 | English | Screencast | None |

## 2. Coverage per category

| Category (View 2) | Covered by | Notes |
|---|---|---|
| Chem/bio, slide-based | LPM (anatomy, biology, dental, psychology: ~144 h) | Plenty. Dental is 190/334 videos, so sample, don't take all |
| CS, slide-based | CS231n 2017, MIT 6.S191, LPM `ml-1` (CMU Multimodal ML, 15 videos) | LPM alone has little CS; the proposal's failure cases live here |
| Animation-heavy | 3Blue1Brown | No discrete slides; slide segmentation will need a different rule |
| Screencast / live coding | The Cherno (C++, dark theme), Karpathy (Python/Jupyter, long), Corey Schafer (Python, light theme) | Small, constantly changing text; frame-difference segmentation breaks |

## 3. Proposed benchmark corpus (~21 videos, ~13 h)

Small enough to label 150 queries (~7 per video), balanced across categories.

| Category | Videos | Why |
|---|---|---|
| Chem/bio slide | LPM: `3ZA33n7BrRg` (anat-1), `DM4MWxnXOzM` (anat-2), `dC93OcrNX6c` (bio-1), `dEh_Zk9d0sE` (bio-2), `DZSEErNZ1d4` (bio-3) | Already downloaded and preprocessed in `lpm_trial/`; manual slide labels available |
| CS slide | CS231n 2017 *Lecture 9: CNN Architectures*; MIT 6.S191 (2024) *Intro to Deep Learning*; MIT 6.S191 (2024) *RNNs, Transformers, and Attention*; 1 LPM `ml-1` lecture | First two hold the proposal's Gemini / Twelve Labs failure cases |
| Animation | 3Blue1Brown *Attention in transformers* (ch 6), *How might LLMs store facts* (ch 7), *Eigenvectors and eigenvalues* (LA ch 14), *But what is a neural network?* (ch 1), *Backpropagation, intuitively* (ch 3) | First three are the proposal's failure cases |
| Screencast / live coding | The Cherno C++: 4–6 episodes on distinct topics (e.g. pointers, references, classes, virtual functions, smart pointers, templates); Karpathy *building micrograd* (146 min); Corey Schafer: 1–2 episodes | Mixes dark/light themes, C++/Python, IDE/Jupyter, so the category isn't one speaker |

## 4. Open points for the team

1. **Cherno episode length.** Median is 13 min (not ~30); pick 6 episodes to get ~1.3 h.
2. **Karpathy videos are long** (median 116 min). One video is enough.
3. **Licensing.** Store YouTube links + our labels only; do not redistribute video files.
4. **Segmentation for animation and screencast.** The threshold tuned on LPM (8, F1 0.91) is for slide videos; these two categories need fixed-window or speech-based segments.
