# OCR Technical Specification

> Scope: choosing the OCR engine for on-screen slide text in lecture videos (see `docs/current-project-proposal.md`, "Search strategy: OCR").
> Goals, in order of weight: **easy to deploy · high accuracy · good on Vietnamese · fast on clean slides**.
> Research date: 2026-11-03. All numbers are from vendor docs or model cards unless they are marked *(est.)*.

## 1. Candidates at a glance

| | PaddleOCR (PP-OCRv5/v6 default pipeline) | Chandra OCR 2 | SenOCR-Vi | PP-OCRv6 det + VietOCR rec (CPU) |
|---|---|---|---|---|
| Type | Classic det + rec (CNN/CTC) | VLM, page → Markdown/HTML | VLM (PaddleOCR-VL-1.6 + Vietnamese LoRA) | Classic det (Paddle) + seq2seq line recognizer (PyTorch) |
| Size | 1.5M / 7.7M / 34.5M params (tiny/small/medium) | ~5B params (BF16, Qwen3.5 base) | 0.96B params | PP-OCRv6 det + VGG19-bn seq2seq (tens of MB) |
| Vietnamese | Yes. `vi` is in the PP-OCRv6 50-language model (46 Latin languages) and in PP-OCRv5 `latin` rec. No published VI accuracy. | 80.4% on Datalab's VI multilingual test (85.6 on MDPBench VI composite) | 82.83 MDPBench VI composite, 86.7% VI text recognition | VietOCR was trained on ~10M Vietnamese line images, 0.87–0.88 full-sequence accuracy |
| Min. hardware | Any x86/ARM CPU, 2–4 GB RAM | NVIDIA GPU: ~12 GB VRAM at BF16 (RTX 3090/4090 class); ~6 GB INT8, ~3–4 GB Q4 GGUF | NVIDIA GPU ≥ 4–6 GB *(est., not published)*; CPU works but is slow | Any CPU, ~2–4 GB RAM *(est.)* |
| Speed | Xeon 8350C CPU: 0.59 s (small, OpenVINO) / 1.40 s (medium, OpenVINO) per image; A100: 0.25–0.29 s | H100 + vLLM: ~1.4–2 pages/s at 96 concurrent requests, 60 s mean latency | Not benchmarked by the authors | det ~0.3–0.6 s + VietOCR seq2seq per line (12 ms/line on a 1080 Ti GPU; ~50–150 ms/line on CPU *(est.)*) |
| Output | Text lines + boxes | Layout-aware Markdown (tables, formulas, handwriting) | Text/table/formula blocks | Text lines + boxes |
| Install | `pip install paddlepaddle paddleocr` (Win/Linux/Mac) | `pip install chandra-ocr` + vLLM (Linux/WSL in practice) | `transformers>=5.0` or `paddleocr[doc-parser]>=3.6` or vLLM/SGLang | Two frameworks: `paddleocr` + `vietocr` (torch) |
| License | Apache-2.0 | Code Apache-2.0. **Weights are under modified OpenRAIL-M**: free for research and for startups under $2M; no use that competes with Datalab. | Apache-2.0 | Apache-2.0 (both) |

## 2. Notes per candidate

### PaddleOCR (PP-OCRv6)
- PP-OCRv6 shipped in PaddleOCR v3.7.0 (June 2026). The medium tier scores +5.1% recognition and +4.6% detection Hmean over PP-OCRv5_server on Paddle's in-house benchmark.
- **Easiest to deploy.** It is pip-only, runs on CPU, and has ONNX/OpenVINO exports. The `small` tier on OpenVINO takes about 0.6 s per frame on a server CPU.
- **Risk:** Vietnamese is in the language list, but Paddle publishes no Vietnamese accuracy number. CTC Latin recognizers often drop or confuse stacked diacritics (ệ, ở, ữ), so test this on our own slides before committing.

### Chandra OCR 2
- It has the best accuracy on complex documents (olmOCR-bench 85.8%) and is first on the MDPBench Vietnamese composite (85.6).
- **Hardest to deploy.** It needs a ≥ 12–24 GB GPU and vLLM, which effectively means Linux. Per-page latency is in seconds, not milliseconds. Its weight license limits use beyond research.
- It is overkill for clean slides: its strengths (tables, handwriting, forms) matter little for our input.

### SenOCR-Vi
- It is PaddleOCR-VL-1.6 fine-tuned for Vietnamese with LoRA. It scores 82.83 on the MDPBench VI composite, 2.8 points below Chandra 2 at about 1/5 the size, and +1.9 over its base model.
- Deployment is moderate: one model, many runtimes (Transformers, vLLM, SGLang, Ollama/llama.cpp GGUF, and an INT8 variant).
- **Gaps:** there is no published latency or VRAM data, and the model is new (single-team release, little external validation). It still costs VLM-level time per page, so plan for a GPU.

### PP-OCRv6 + VietOCR on CPU
- PP-OCRv6 does detection only (text-line boxes). VietOCR `vgg_seq2seq` reads each cropped line. Use seq2seq, not `vgg_transformer`: accuracy is about the same, and the transformer is ~7× slower.
- **Strongest Vietnamese diacritic handling among the CPU options**, because VietOCR is trained only on Vietnamese.
- **Costs:** two frameworks to install (Paddle + PyTorch); recognition time grows with the number of lines (a dense slide with 20 lines may take ~1–3 s on CPU *(est.)*); VietOCR cannot read multi-line input, and it is weaker on pure English or code text.

## 3. Fit for our workload

A 60-minute lecture has about 30–50 unique slides once we deduplicate keyframes, so OCR runs about **50–200 times per video**, not once per frame. At that volume a CPU pipeline at 1–3 s per slide finishes in a few minutes. A GPU VLM is not required for speed. It only pays off for accuracy on hard frames (tables, formulas, photos of whiteboards).

| Goal | PaddleOCR v6 | Chandra 2 | SenOCR-Vi | PP-OCRv6 + VietOCR |
|---|---|---|---|---|
| Easy to deploy | ★★★ | ★ | ★★ | ★★ |
| Accuracy (general) | ★★ | ★★★ | ★★★ | ★★ |
| Vietnamese | ★★ (unverified) | ★★★ | ★★★ | ★★★ |
| Fast on clean slides (CPU) | ★★★ | ✗ | ★ | ★★ |

## 4. Recommendation

1. **Default engine: PP-OCRv6 (`small`, OpenVINO/ONNX) for detection + VietOCR `vgg_seq2seq` for recognition, on CPU.** It runs on every team laptop and is Apache-2.0 throughout. It reads Vietnamese well, and it is fast enough for deduplicated slides.
   - Simpler variant: if a quick test shows PP-OCRv6's own recognizer handles Vietnamese diacritics well enough, drop VietOCR and use one framework.
2. **Optional accuracy tier: SenOCR-Vi on GPU** for slides with tables or formulas, or when the CPU pipeline's confidence is low. It is Apache-2.0 and small enough for a consumer GPU or a Kaggle T4.
3. **Do not adopt Chandra OCR 2.** It has the highest accuracy, but its GPU and vLLM needs and its weight license do not fit a student project focused on clean slides.

## 5. Validation before locking the decision

- Build a small test set: about 50 slide frames from Vietnamese and English lectures (Vietnamese text, English text, code, math).
- Metrics: CER/WER (character and word error rate) **on Vietnamese diacritics separately**, plus seconds per slide on a team laptop CPU.
- Compare PP-OCRv6 alone, PP-OCRv6 + VietOCR, and SenOCR-Vi. Record the result as an ADR in `adr/`.

## Sources
- PP-OCRv6 docs: https://www.paddleocr.ai/latest/en/version3.x/algorithm/PP-OCRv6/PP-OCRv6.html
- PaddleOCR v3.7.0 release: https://github.com/PaddlePaddle/PaddleOCR/releases/tag/v3.7.0
- PP-OCRv5 multilingual docs: https://www.paddleocr.ai/latest/en/version3.x/algorithm/PP-OCRv5/PP-OCRv5_multi_languages.html
- Docling OCR language support (PP-OCRv6 `vi`): https://docling-project.github.io/docling/concepts/OCR_native/
- Chandra OCR 2 model card: https://huggingface.co/datalab-to/chandra-ocr-2
- Chandra 2 VRAM estimates: https://www.spheron.network/tools/gpu-recommender/datalab-to/chandra-ocr-2/
- SenOCR-Vi model card: https://huggingface.co/VietAlphaLabs/SenOCR-Vi
- SenOCR-Vi INT8: https://huggingface.co/VietAlphaLabs/SenOCR-Vi-INT8
- VietOCR: https://github.com/pbcquoc/vietocr
