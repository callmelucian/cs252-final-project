# OCR Model Selection Plan (v4, for review)

> Replaces the model choices in `technical-specification.md` §4 and the system list in `benchmark-plan.md` §5. The benchmark code in `benchmark/` stays the same.
> Priorities: **quality first**, then whether we can actually run it. Content: lecture slides with clear text and LaTeX formulas, possibly Vietnamese, chalkboards later.
> Research date: 2026-11-06. *(est.)* marks my own estimates. Every other number comes from a linked source or from our own run.

## 0. Where we are

### Online track (CPU): current result
PP-StructureV3 (PP-OCRv6 small + layout + PP-FormulaNet_plus-S) on 100 images, measured on a 10-core laptop:

| Text BoW F1 | Formula sim | s/img p50 / p95 | Peak RAM |
|---|---|---|---|
| 84.8 | 62.8 (median 74; **15 of 66 formula images < 40**, 27 ≥ 80) | 19.6 / 44.1 | 3.3 GB |

**Verdict: text is good enough, formulas are not. We also can't claim "reasonable accuracy" yet.**
- Text: 85 BoW F1 is enough for keyword and semantic search. The real score is higher, because the ground truth skips text inside figures.
- Formulas: the scores split into two groups. About a quarter of formula pages mostly fail. This pattern usually means the layout step missed the formula regions, not that the recognizer misread them *(est., check by looking at the 15 failing pages)*.
- We have no offline (GPU) number to compare with. The report sentence "the online track has reasonable accuracy" needs a reference point, so getting the offline numbers is step 1 below.
- Not tested yet: Vietnamese, real video frames.

### Offline track (Kaggle): why it failed
1. **The Paddle GPU stack is the fragile part.** It needed a CUDA 12 Paddle wheel from a Chinese mirror, a separate venv to keep it from breaking Kaggle's CUDA 13 PyTorch, and NCCL workarounds. Everything below avoids `paddlepaddle-gpu` entirely.
2. **Nothing can stop a hung run.** `runners/run.py` has no per-image timeout and no cap on generated tokens, and the notebook calls `p.wait()` with no limit. VLM OCR models sometimes fall into a repetition loop on one page and generate until the context fills. In an interactive session, that burns quota until you notice.
3. **"Fatal syntax errors":** I couldn't find logs in the repo. Please paste one if you still have it. The new notebook (§3) is designed to fail loudly in the first 5 minutes instead.

## 1. Candidates: offline track (Kaggle 2x T4, 16 GB each, FP16 only, no FlashAttention)

| ID | Model | Size | OmniDocBench v1.6 overall / formula CDM | Vietnamese | Runs on T4 without Paddle via | License | **Quality** | **Feasibility** |
|---|---|---|---|---|---|---|---|---|
| **F1** | PaddleOCR-VL-1.6 | 0.9B | 96.0–96.3 / 97.4–97.5 | Yes: 109 languages incl. VI. VI fine-tunes exist (F5). | `transformers` (Kaggle's own torch), llama.cpp GGUF, vLLM | Apache-2.0 | ★★★ | ★★★ (if not run through Paddle) |
| **F2** | MinerU2.5-Pro (2605) | 1.2B | 95.5 / 97.0 | Mainly zh/en. The only VI fine-tune is handwriting-only and non-commercial. | `transformers` (Qwen2-VL architecture) + `mineru-vl-utils`, llama.cpp | Check the model card (an aggregator lists Apache-2.0; the MinerU *tool* is AGPL) | ★★★ EN, ★ VI (unverified) | ★★★ |
| **F3** | GLM-OCR | 0.9B | 94.4 (v1.5) | Not documented | `transformers`, vLLM, Ollama | Check the model card | ★★☆ | ★★★ |
| **F4** | Chandra OCR 2 | ~5B | olmOCR-bench 85.8; MDPBench VI 85.6 (best) | Best measured | `transformers` FP16, ~10–12 GB on one T4 *(est.)* | OpenRAIL-M (restricted) | ★★★ (best VI, handwriting) | ★★ (slow, ~15–40 s/page on T4 *(est.)*) |
| **F5** | SenOCR-Vi (PaddleOCR-VL-1.6 + VI LoRA) | 0.96B | MDPBench VI 82.8 (+1.9 over base) | Tuned for VI | Same as F1 | Apache-2.0 | ★★★ if VI matters | ★★★ |

Not chosen: **OvisOCR2 / TeleOCR**. They claim the newest OmniDocBench SOTA, but sources conflict and I couldn't verify their size, license or a T4 runtime. Their lead over F1 is under 1 point, and at a formula CDM of about 97 that is noise for slides.

**Judgement:** F1 is the best mix of quality, Vietnamese support, size and license. It also fits on a single T4 with lots of room to spare. F2 is the strongest English-only alternative. F4 is too slow and too restricted to be the production model, but it works well as a **pseudo-ground-truth generator** for the Vietnamese test set.

**Throughput** *(est.)*: 0.9B model, FP16, `transformers`, about 3–8 s per slide per T4. With 2 GPUs that is about 900–2,400 slides/hour, or about 25–60 deduplicated lectures/hour. Even a few hundred lectures fit in one 12 h run with room to spare. vLLM/llama.cpp would be faster, but vLLM's Turing support is unreliable in 2026, so it is optional.

## 2. Candidates: online track (CPU, laptop/server)

| ID | Approach | Quality | Speed (10-core laptop) | **Quality** | **Feasibility** |
|---|---|---|---|---|---|
| **O1** | PP-StructureV3, as now, plus fixes: upgrade the formula model to `PP-FormulaNet_plus-M`, check the layout threshold on the 15 failing pages | Measured 84.8 / 62.8; formulas likely improve with the fixes *(est.)* | 20 s p50 (measured); M formula model is slower | ★★ | ★★★ (already working on Windows, paddle 3.2.2 pinned) |
| **O2** | **Same model as offline (F1/F5), quantized**: PaddleOCR-VL-1.6 GGUF Q8/Q4 through `llama-server` (prebuilt Windows binary), with the layout model on CPU Paddle | Close to offline: Q8 ≈ lossless, Q4 a small drop *(est.)*. Handles VI, and chalkboards better than CTC OCR | **Unknown, no published CPU numbers.** About 20–60 s per slide *(est.)* | ★★★ | ★★ (must measure; PaddleOCR ≥ 3.4.1 has a `llama-cpp-server` backend) |
| **O3** | Hosted API (Gemini Flash-class / Mistral OCR) | High, incl. VI and LaTeX *(est.)* | ~2–5 s, no local hardware | ★★★ | ★★★ technically, but it sends users' frames to a third party, needs a paid key, and changes the report story |
| O4 | PP-OCRv6 text only | No formulas (sim 0) | 2.7 s | ★ | ★★★ ("fast mode" fallback only) |

**Judgement:** O2 is the most attractive *if its speed is acceptable*. With one model family on both tracks, the report can say: "the online track runs the same model, quantized, on CPU." Accuracy loss then becomes a single measurable number. About 40 unique slides at 30 s each is about 20 min per lecture as a background job. If O2 is above roughly 60 s per slide, use O1 with the fixes.

## 3. Kaggle notebook redesign (fixes the hang and the wasted quota)
- **No `paddlepaddle-gpu`.** F1/F2/F4 run on Kaggle's preinstalled PyTorch with `pip install -U transformers` (pinned). Layout, if used, runs on the CPU Paddle wheel, which installs cleanly.
- **Run full jobs only as "Save Version → Save & Run All (Commit)".** It runs headless and doesn't need the browser to stay open. Use interactive sessions only for the 3-image smoke test, then stop them.
- **Hard limits on every run:**
  - `max_new_tokens` cap (e.g. 4096) and a repetition check.
  - A per-image wall-clock timeout: run the model in a worker process, kill it after N s, mark the image failed and move on.
  - A global deadline: stop at about 10 h and still write outputs.
  - Save outputs in a `finally:` block.
- **Fail fast:** a cell that imports everything and runs one image comes first, before any long job starts.
- **Inputs as a Kaggle Dataset** (deduplicated keyframes from our pipeline), so the notebook needs no repo clone and no token. Outputs: one JSONL per shard in the format the app's database expects, zipped.

## 4. Validation steps before you choose
1. **Offline bake-off on our 100 images:** F1 on GPU 0 and F2 on GPU 1 in one commit run (about 15–30 min *(est.)*). This gives the reference numbers. *Claude: rewrite the notebook and runners. You: run once.*
2. **Online CPU test:** O2 at Q8 and Q4 on a team laptop (speed + scores), and O1 with the formula-model fix. *Claude, local.*
3. **Vietnamese mini-set:** about 25 VI slide frames from real lectures, pre-filled by F4/F1 on Kaggle and corrected in the review tool (plan §3, about 30–45 min of your time). Score F1, F5, O1, O2.
4. **Real video frames:** about 10 frames from our actual lecture videos, through the same review tool.

**Suggested decision rule:** use the online candidate if its BoW F1 is within 5 points of offline, its formula sim is within 15 points, and its p50 is ≤ 60 s per slide. Otherwise fall back.

## 5. My provisional pick (for your review)
- **Offline:** F1 PaddleOCR-VL-1.6, or F5 SenOCR-Vi if the Vietnamese set favors it. F2 is the backup if F1 fails on T4 FP16.
- **Online:** O2 (F1 GGUF on CPU) if step 2 passes, otherwise O1 with fixes. O3 only if the team accepts a third-party API.

## Sources
- OmniDocBench: https://github.com/opendatalab/OmniDocBench
- Local OmniDocBench reruns (PaddleOCR-VL-1.6, MinerU2.5-Pro, llama.cpp GGUF): https://github.com/AIwork4me/omnidocbench-amd-windows/blob/main/docs/benchmarks/leaderboard-evidence-2026-08-01.md
- OmniDocBench v1.5 aggregator (GLM-OCR): https://benchmarklist.com/benchmarks/omnidocbench_1_5/
- OvisOCR2 report: https://arxiv.org/pdf/2607.13639 · TeleOCR: https://arxiv.org/pdf/2608.12898
- PaddleOCR-VL-1.6 paper / card: https://arxiv.org/pdf/2606.03264 · https://huggingface.co/PaddlePaddle/PaddleOCR-VL-1.6
- PaddleOCR-VL-1.6 VRAM: https://selfhost.directory/models/paddlepaddle/paddleocr-vl-1.6
- PaddleOCR-VL-1.6 GGUF: https://huggingface.co/SanjeevSOLANKI/PaddleOCR-VL-1.6-GGUF · VI fine-tune: https://huggingface.co/tieubaoca/PaddleOCR-VL-1.6-Vietnamese-Merged
- PaddleOCR releases (llama-cpp-server backend): https://github.com/paddlepaddle/PaddleOCR/releases
- MinerU2.5-Pro: https://huggingface.co/opendatalab/MinerU2.5-Pro-2604-1.2B · VI handwriting fine-tune: https://huggingface.co/Faust345/MinerU2.5-Pro-1.2B-vi-ocr-v2
- GLM-OCR report: https://arxiv.org/html/2603.10910
- Chandra OCR 2: https://huggingface.co/datalab-to/chandra-ocr-2 · SenOCR-Vi: https://huggingface.co/VietAlphaLabs/SenOCR-Vi
- vLLM on Turing: https://discuss.vllm.ai/t/title-outofresources-shared-memory-98304-65536-on-turing-sm75-global-attention-layers-with-head-dim-512/2990 · https://docs.vllm.ai/en/latest/design/attention_backends/
- MDPBench: https://arxiv.org/pdf/2603.28130
