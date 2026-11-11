"""Stage 2 of the offline track: PaddleOCR-VL-1.6 (F1) / SenOCR-Vi (F5) with plain PyTorch +
transformers. No Paddle import anywhere, so it runs on Kaggle's own Python.

Modes:
  page    the whole slide with the "OCR:" prompt (no layout needed)
  layout  crop every block from layout/<id>.json (made by runners/layout.py) and send it with the
          prompt for its label: formula -> "Formula Recognition:", table -> "Table Recognition:",
          text-like -> "OCR:". Pictures and charts are skipped. This mirrors the official
          PaddleOCR-VL pipeline.

Safety limits, so one bad page can never hang a run:
  * max_new_tokens per task, plus `max_time` seconds per generate() call
  * a repetition detector that stops a sequence stuck in a loop
  * --deadline-min: stop starting new images after this many minutes (outputs stay valid)
  * any exception on an image is written as an error prediction, and the run moves on
Each image's prediction is written as soon as it is done, and a rerun skips finished images.

Usage:
  python runners/run_vl.py --model f1 --mode layout --device cuda:0 [--shard 0/2] [--dtype float16]
  python runners/run_vl.py --model f5 --mode page   --device cuda:1
  python runners/run_vl.py --images DIR --out OUT_DIR ...   (corpus keyframes instead of manifest.csv)
"""
import argparse
import csv
import json
import os
import platform
import sys
import time
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common import DATA_DIR, MANIFEST, RESULTS_DIR, ROOT, load_json, save_json, split_math, strip_markup  # noqa: E402

MODELS = {"f1": "PaddlePaddle/PaddleOCR-VL-1.6", "f5": "VietAlphaLabs/SenOCR-Vi"}
PROMPTS = {"ocr": "OCR:", "formula": "Formula Recognition:", "table": "Table Recognition:"}
MAX_NEW = {"page": 2048, "ocr": 1024, "formula": 512, "table": 2048}
FORMULA_LABELS = {"display_formula", "formula", "inline_formula"}
SKIP_LABELS = {"image", "chart", "header_image", "footer_image", "seal", "figure",
               "header", "footer", "number"}   # page furniture: the official pipeline drops it too


def task_of(label):
    if label in FORMULA_LABELS:
        return "formula"
    if label == "table":
        return "table"
    if label in SKIP_LABELS:
        return None
    return "ocr"


def contained(inner, outer, frac=0.8):
    """True if at least `frac` of box `inner` lies inside box `outer`."""
    x1, y1 = max(inner[0], outer[0]), max(inner[1], outer[1])
    x2, y2 = min(inner[2], outer[2]), min(inner[3], outer[3])
    inter = max(0, x2 - x1) * max(0, y2 - y1)
    area = max(1, (inner[2] - inner[0]) * (inner[3] - inner[1]))
    return inter / area >= frac


def blocks_from_layout(layout):
    """Keep recognisable blocks; drop ones nested inside another kept block (e.g. an inline
    formula inside a text paragraph, which the OCR prompt already reads as inline LaTeX)."""
    cand = [b for b in layout["boxes"] if task_of(b["label"])]
    # reading order: the model's `order` where it gives one, then the rest top-to-bottom
    cand.sort(key=lambda b: (0, b["order"], 0) if b.get("order") is not None else (1, b["box"][1], b["box"][0]))
    kept = []
    for i, b in enumerate(cand):
        if any(j != i and contained(b["box"], o["box"]) and not contained(o["box"], b["box"])
               for j, o in enumerate(cand)):
            continue
        kept.append(b)
    return kept


class RepetitionStop:
    """StoppingCriteria: stop a sequence whose last `window` tokens are one short pattern
    (period <= max_period) repeated. Returns one bool per sequence (transformers >= 4.39)."""
    def __init__(self, prompt_len, window=96, max_period=32):
        self.prompt_len, self.window, self.max_period = prompt_len, window, max_period
        self.hit = set()

    def __call__(self, input_ids, scores, **kwargs):
        import torch
        done = torch.zeros(input_ids.shape[0], dtype=torch.bool, device=input_ids.device)
        if input_ids.shape[1] - self.prompt_len < self.window:
            return done
        tail = input_ids[:, -self.window:].tolist()
        for i, t in enumerate(tail):
            for p in range(1, self.max_period + 1):
                if all(t[k] == t[k - p] for k in range(p, self.window)):
                    done[i] = True
                    self.hit.add(i)
                    break
        return done


class VLM:
    def __init__(self, model_id, device, dtype):
        import torch
        from transformers import AutoModelForImageTextToText, AutoProcessor
        self.torch, self.device = torch, device
        self.dtype = getattr(torch, dtype)
        self.processor = AutoProcessor.from_pretrained(model_id)
        self.processor.tokenizer.padding_side = "left"
        self.model = AutoModelForImageTextToText.from_pretrained(model_id, dtype=self.dtype).to(device).eval()

    def generate(self, images, task, max_time, max_new=None):
        """Run one batch of images with the same task prompt. Returns (texts, repetition_flags)."""
        from transformers import StoppingCriteriaList
        msgs = [[{"role": "user", "content": [{"type": "image", "image": im},
                                               {"type": "text", "text": PROMPTS[task]}]}]
                for im in images]
        inputs = self.processor.apply_chat_template(
            msgs, add_generation_prompt=True, tokenize=True, return_dict=True, return_tensors="pt",
            processor_kwargs={"padding": True},   # image size: the processor's defaults are the model card's (~0.11M-1M px)
        ).to(self.device)
        if "pixel_values" in inputs:
            inputs["pixel_values"] = inputs["pixel_values"].to(self.dtype)
        plen = inputs["input_ids"].shape[-1]
        rep = RepetitionStop(plen)
        with self.torch.inference_mode():
            out = self.model.generate(**inputs, max_new_tokens=max_new or MAX_NEW[task], do_sample=False, use_cache=True,
                                      max_time=max_time, stopping_criteria=StoppingCriteriaList([rep]))
        texts = self.processor.batch_decode(out[:, plen:], skip_special_tokens=True)
        return [t.strip() for t in texts], [i in rep.hit for i in range(len(images))]


def crop(image, box, pad=6):
    x1, y1, x2, y2 = box
    w, h = image.size
    return image.crop((max(0, x1 - pad), max(0, y1 - pad), min(w, x2 + pad), min(h, y2 + pad)))


def run_page(vlm, image, args):
    texts, reps = vlm.generate([image], "ocr", args.max_time, MAX_NEW["page"])
    return texts[0], {"repetition": reps[0], "blocks": 1}


def run_layout(vlm, image, layout, args):
    blocks = blocks_from_layout(layout)
    results = [None] * len(blocks)
    reps = 0
    by_task = {}
    for i, b in enumerate(blocks):
        by_task.setdefault(task_of(b["label"]), []).append(i)
    for task, idx in by_task.items():
        for s in range(0, len(idx), args.batch):
            chunk = idx[s:s + args.batch]
            texts, flags = vlm.generate([crop(image, blocks[i]["box"]) for i in chunk], task, args.max_time)
            reps += sum(flags)
            for i, t in zip(chunk, texts):
                results[i] = t
    parts = []
    for b, t in zip(blocks, results):
        if not t:
            continue
        if task_of(b["label"]) == "formula":
            t = t.strip().strip("$").strip()
            if t.startswith("\\[") and t.endswith("\\]"):
                t = t[2:-2].strip()
            parts.append(f"$${t}$$")
        elif b["label"] in ("doc_title", "paragraph_title"):
            parts.append(f"## {t}")
        else:
            parts.append(t)
    return "\n\n".join(parts), {"repetition": reps, "blocks": len(blocks)}


def gpu_peak_mb():
    try:
        import torch
        if torch.cuda.is_available():
            return round(torch.cuda.max_memory_reserved() / 2**20)
    except Exception:
        pass
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, help="f1, f5 or a Hugging Face id / local path")
    ap.add_argument("--mode", choices=["page", "layout"], default="layout")
    ap.add_argument("--device", default="cuda:0")
    ap.add_argument("--dtype", default="float16", choices=["float16", "bfloat16", "float32"])
    ap.add_argument("--batch", type=int, default=8, help="crops per generate() call in layout mode")
    ap.add_argument("--max-time", type=float, default=120, help="seconds per generate() call")
    ap.add_argument("--deadline-min", type=float, default=600, help="stop starting new images after this")
    ap.add_argument("--images", help="folder of images instead of manifest.csv")
    ap.add_argument("--layout-dir", default=str(ROOT / "layout"))
    ap.add_argument("--out", help="output folder (default results/<system>)")
    ap.add_argument("--system", help="result name (default <model>_<mode>)")
    ap.add_argument("--shard", default="0/1")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--variant")
    args = ap.parse_args()
    t_start = time.time()
    shard_i, shard_n = map(int, args.shard.split("/"))

    if args.images:
        items = [(p.stem, p) for p in sorted(Path(args.images).iterdir())
                 if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")]
    else:
        with open(MANIFEST, encoding="utf-8") as f:
            items = [(r["id"], DATA_DIR / r["image"]) for r in csv.DictReader(f)
                     if not args.variant or r["variant"] == args.variant]
    items = items[:args.limit] if args.limit else items
    items = items[shard_i::shard_n]
    system = args.system or f"{args.model if args.model in MODELS else 'vl'}_{args.mode}"
    out_dir = Path(args.out) if args.out else RESULTS_DIR / system
    todo = [(i, p) for i, p in items if not (out_dir / "preds" / f"{i}.json").exists()]
    print(f"{system} [shard {args.shard}]: {len(todo)} of {len(items)} images to run", flush=True)
    if not todo:
        return
    if args.mode == "layout":
        missing = [i for i, _ in todo if not (Path(args.layout_dir) / f"{i}.json").exists()]
        if missing:
            sys.exit(f"missing layout for {len(missing)} images (e.g. {missing[0]}); run runners/layout.py first")

    from PIL import Image
    t0 = time.perf_counter()
    vlm = VLM(MODELS.get(args.model, args.model), args.device, args.dtype)
    load_s = time.perf_counter() - t0
    print(f"model loaded in {load_s:.1f}s ({args.dtype} on {args.device})", flush=True)

    n_err = 0
    for n, (img_id, path) in enumerate(todo, 1):
        if (time.time() - t_start) / 60 > args.deadline_min:
            print(f"deadline of {args.deadline_min} min reached; stopping with {len(todo) - n + 1} images left", flush=True)
            break
        t = time.perf_counter()
        try:
            image = Image.open(path).convert("RGB")
            if args.mode == "page":
                raw, info = run_page(vlm, image, args)
            else:
                raw, info = run_layout(vlm, image, load_json(Path(args.layout_dir) / f"{img_id}.json"), args)
            err = None
        except Exception as e:   # one bad image must not stop the run
            raw, info, err = "", {}, f"{type(e).__name__}: {e}"
            n_err += 1
            traceback.print_exc()
            if n_err == n and n >= 3:   # the first 3 images all failed: a setup bug, not a bad page
                sys.exit(f"first {n} images all failed ({err}); stopping")
            if "out of memory" in str(e).lower():
                import torch
                torch.cuda.empty_cache()
        secs = time.perf_counter() - t
        text, formulas = split_math(raw)
        save_json({"id": img_id, "text": strip_markup(text), "formulas": formulas, "raw": raw,
                   "seconds": round(secs, 3), **info, **({"error": err} if err else {})},
                  out_dir / "preds" / f"{img_id}.json")
        print(f"[{n}/{len(todo)}] {img_id}  {secs:.2f}s  blocks={info.get('blocks', '-')} "
              f"rep={info.get('repetition', '-')}{'  ERROR ' + err if err else ''}", flush=True)

    save_json({"system": system, "model": MODELS.get(args.model, args.model), "mode": args.mode,
               "device": args.device, "dtype": args.dtype, "batch": args.batch,
               "load_seconds": round(load_s, 1), "peak_rss_mb": None, "peak_gpu_mb": gpu_peak_mb(),
               "errors": n_err, "python": platform.python_version(), "shard": args.shard},
              out_dir / ("run_info.json" if shard_n == 1 else f"run_info_shard{shard_i}.json"))


if __name__ == "__main__":
    main()
