"""
Profile the ingestion segmenter (and, later, OCR) exactly as it ships on main.

It runs the real PySceneDetectVisualSegmenter on local videos, on CPU, and
reports where the time goes, what comes out, how much CPU / RAM it takes and,
for the LPM videos with manual slide labels, boundary precision / recall / F1.

No backend code is changed: sub-step timers are added by wrapping
segmenter._grab_keyframe, segmenter.dhash64 and SceneManager.detect_scenes
at runtime.

Example:
    python scripts/profile_ocr_segmenter.py \
        --data-dir ../../cs252-final-project/lpm_trial/data \
        --manifest ../../team-b-submission/manifest.json \
        --videos quick

Outputs go to cache/profiling/<run_id>/ (git-ignored):
    machine.json, segmenter_videos.csv, ocr_cold_start.json, ocr_keyframes.csv,
    ocr_videos.csv, ocr_ablations.csv, ocr_ablation_images.csv, resources.csv, summary.md,
    segments/<video>.json, keyframes/<video>/seg_XXX.jpg
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import json
import os
import platform
import shutil
import statistics
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BACKEND_DIR.parent
GOLD_PATH = Path(__file__).resolve().parent / "profiling" / "lpm_gold.json"

# One video per type x length; see ocr-segmenter-profiling-plan.md.
QUICK_SET = [
    "dEh_Zk9d0sE",   # LPM biology 2 (manual labels), 9 min
    "ErnWZxJovaM",   # MIT 6.S191 intro, formulas, 70 min
    "UOB7-B2MfwA",   # Cherno smart pointers, screencast, 12 min
    "9Os0o3wzS_I",   # Corey functions, screencast
    "PFDu9oVAE-g",   # 3B1B eigenvectors, animation, 17 min
    "x7X9w_GIm1s",   # Fireship, fast cuts, 2 min
    "OsPNBYmqxLo",   # Khan, handwriting, 2 min
    "4b4MUYve_U8",   # CS229, handwriting, 78 min
]


# --------------------------------------------------------------------------- utils

def raw_id(video_id: str) -> str:
    for prefix in ("lpm_", "yt_"):
        if video_id.startswith(prefix):
            return video_id[len(prefix):]
    return video_id


def find_video_file(data_dir: Path, vid: str) -> Optional[Path]:
    hits = list(data_dir.glob(f"*/unordered/{vid}/{vid}.mp4")) or list(data_dir.rglob(f"{vid}.mp4"))
    return hits[0] if hits else None


def ffprobe(path: Path) -> Dict[str, Any]:
    exe = os.environ.get("FFPROBE") or shutil.which("ffprobe")
    info: Dict[str, Any] = {"file_mb": round(path.stat().st_size / 2**20, 1)}
    if not exe:
        return info
    out = subprocess.run(
        [exe, "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=codec_name,width,height,avg_frame_rate,nb_frames:format=duration",
         "-of", "json", str(path)],
        capture_output=True, text=True,
    )
    try:
        j = json.loads(out.stdout)
        s = j["streams"][0]
        num, den = (s.get("avg_frame_rate") or "0/1").split("/")
        info.update(
            codec=s.get("codec_name"),
            width=s.get("width"),
            height=s.get("height"),
            fps=round(float(num) / float(den), 3) if float(den) else None,
            nb_frames=int(s["nb_frames"]) if s.get("nb_frames", "N/A").isdigit() else None,
            duration_s=round(float(j["format"]["duration"]), 2),
        )
    except Exception:
        pass
    return info


def boundary_match(pred: List[float], gold: List[float], tol: float) -> int:
    """One-to-one greedy matching, same rule as lpm_trial/scripts/evaluate.py."""
    used = set()
    hits = 0
    for p in pred:
        best = None
        for i, g in enumerate(gold):
            if i not in used and abs(p - g) <= tol and (best is None or abs(p - g) < abs(p - gold[best])):
                best = i
        if best is not None:
            used.add(best)
            hits += 1
    return hits


def pkg_version(name: str) -> Optional[str]:
    from importlib import metadata
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return None


# --------------------------------------------------------------------------- timers

class Timers:
    """Accumulates (count, seconds) per named sub-step for the current video."""

    def __init__(self) -> None:
        self.data: Dict[str, List[float]] = {}
        self.extra: Dict[str, Any] = {}

    def reset(self) -> None:
        self.data = {}
        self.extra = {}

    def add(self, name: str, seconds: float) -> None:
        c = self.data.setdefault(name, [0, 0.0])
        c[0] += 1
        c[1] += seconds

    def count(self, name: str) -> int:
        return int(self.data.get(name, [0, 0.0])[0])

    def total(self, name: str) -> float:
        return float(self.data.get(name, [0, 0.0])[1])


TIMERS = Timers()


def _timed(name: str, fn):
    def wrapper(*args, **kwargs):
        t = time.perf_counter()
        try:
            return fn(*args, **kwargs)
        finally:
            TIMERS.add(name, time.perf_counter() - t)
    wrapper.__wrapped__ = fn
    return wrapper


def install_segmenter_timers() -> None:
    import scenedetect
    from app.pipeline.ingestion import segmenter as seg_mod

    seg_mod._grab_keyframe = _timed("keyframe", seg_mod._grab_keyframe)
    seg_mod.dhash64 = _timed("dhash", seg_mod.dhash64)

    original = scenedetect.SceneManager.detect_scenes

    def detect_scenes(self, *args, **kwargs):
        t = time.perf_counter()
        n = original(self, *args, **kwargs)
        TIMERS.add("detect", time.perf_counter() - t)
        TIMERS.extra["frames_processed"] = n
        TIMERS.extra["frame_skip"] = kwargs.get("frame_skip", 0)
        return n

    scenedetect.SceneManager.detect_scenes = detect_scenes


# --------------------------------------------------------------------------- resources

class ResourceSampler(threading.Thread):
    """Samples CPU % (sum over this process and its children, 100 = one core) and RSS."""

    def __init__(self, interval: float = 0.2) -> None:
        super().__init__(daemon=True)
        import psutil
        self.psutil = psutil
        self.interval = interval
        self.proc = psutil.Process()
        self.procs: Dict[int, Any] = {}
        self.label = ("", "")
        self.rows: List[Dict[str, Any]] = []
        self._stop_evt = threading.Event()
        self.t0 = time.perf_counter()

    def _sample(self) -> None:
        live = [self.proc]
        try:
            live += self.proc.children(recursive=True)
        except self.psutil.Error:
            pass
        cpu = 0.0
        rss = 0
        seen = set()
        for p in live:
            seen.add(p.pid)
            cached = self.procs.get(p.pid)
            if cached is None:
                cached = self.procs[p.pid] = p
                try:
                    cached.cpu_percent(None)  # prime
                except self.psutil.Error:
                    continue
            try:
                cpu += cached.cpu_percent(None)
                rss += cached.memory_info().rss
            except self.psutil.Error:
                pass
        for pid in list(self.procs):
            if pid not in seen:
                del self.procs[pid]
        stage, video = self.label
        self.rows.append({
            "t_s": round(time.perf_counter() - self.t0, 2),
            "stage": stage,
            "video": video,
            "cpu_pct": round(cpu, 1),
            "rss_mb": round(rss / 2**20, 1),
            "n_procs": len(live),
        })

    def run(self) -> None:
        while not self._stop_evt.is_set():
            self._sample()
            self._stop_evt.wait(self.interval)

    def stop(self) -> None:
        self._stop_evt.set()
        self.join(timeout=2)

    @contextmanager
    def window(self, stage: str, video: str):
        """Label samples taken inside the block; yields a dict filled with peak / mean on exit."""
        start = len(self.rows)
        self.label = (stage, video)
        stats: Dict[str, Any] = {}
        try:
            yield stats
        finally:
            self.label = ("", "")
            rows = [r for r in self.rows[start:] if r["stage"] == stage and r["video"] == video]
            if rows:
                stats["peak_rss_mb"] = max(r["rss_mb"] for r in rows)
                stats["mean_cpu_pct"] = round(statistics.mean(r["cpu_pct"] for r in rows), 1)
                stats["peak_cpu_pct"] = max(r["cpu_pct"] for r in rows)


# --------------------------------------------------------------------------- machine info

def machine_info(args: argparse.Namespace) -> Dict[str, Any]:
    import psutil
    info: Dict[str, Any] = {
        "run_started": datetime.now().isoformat(timespec="seconds"),
        "platform": platform.platform(),
        "python": sys.version.split()[0],
        "cpu_logical": psutil.cpu_count(logical=True),
        "cpu_physical": psutil.cpu_count(logical=False),
        "ram_gb": round(psutil.virtual_memory().total / 2**30, 1),
    }
    try:
        import cpuinfo
        info["cpu_model"] = cpuinfo.get_cpu_info().get("brand_raw")
    except Exception:
        info["cpu_model"] = platform.processor()
    try:
        info["git_commit"] = subprocess.run(
            ["git", "-C", str(REPO_DIR), "rev-parse", "--short", "HEAD"], capture_output=True, text=True
        ).stdout.strip()
        info["git_dirty"] = bool(subprocess.run(
            ["git", "-C", str(REPO_DIR), "status", "--porcelain", "--", "backend/app"],
            capture_output=True, text=True,
        ).stdout.strip())
    except Exception:
        pass
    info["packages"] = {
        n: pkg_version(n)
        for n in ["scenedetect", "opencv-python", "opencv-python-headless", "opencv-contrib-python",
                  "numpy", "psutil", "paddlepaddle", "paddleocr", "paddlex", "torch"]
    }
    try:
        import cv2
        info["cv2_loaded"] = cv2.__version__
        info["cv2_threads"] = cv2.getNumThreads()
    except Exception:
        pass
    ffmpeg = os.environ.get("FFMPEG") or shutil.which("ffmpeg")
    if ffmpeg:
        first = subprocess.run([ffmpeg, "-version"], capture_output=True, text=True).stdout.splitlines()
        info["ffmpeg"] = first[0] if first else ffmpeg
    info["env"] = {
        k: os.environ.get(k)
        for k in ["CUDA_VISIBLE_DEVICES", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "SEGMENTER_THRESHOLD",
                  "OCR_REUSE_MAX_HAMMING", "FFMPEG"]
    }
    info["args"] = {k: (str(v) if isinstance(v, Path) else v) for k, v in vars(args).items()}
    return info


# --------------------------------------------------------------------------- segmenter

def decode_only(video_path: Path, frame_skip: int) -> Dict[str, Any]:
    """Read the video the way SceneManager does (decode 1 frame, grab `frame_skip`) with no detector."""
    from scenedetect import open_video
    t = time.perf_counter()
    video = open_video(str(video_path))
    decoded = 0
    while True:
        frame = video.read()
        if frame is False:
            break
        decoded += 1
        stop = False
        for _ in range(frame_skip):
            if not video.read(decode=False):
                stop = True
                break
        if stop:
            break
    return {"decode_only_s": round(time.perf_counter() - t, 2), "decode_only_frames": decoded}


def profile_segmenter(entry: Dict[str, Any], video_path: Path, out_dir: Path,
                      sampler: ResourceSampler, gold: Dict[str, Any], args: argparse.Namespace,
                      run_idx: int) -> Dict[str, Any]:
    from app.pipeline.ingestion.segmenter import PySceneDetectVisualSegmenter

    vid = raw_id(entry["video_id"])
    probe = ffprobe(video_path)
    kf_dir = out_dir / "keyframes" / vid
    if kf_dir.exists():
        shutil.rmtree(kf_dir)

    seg = PySceneDetectVisualSegmenter()
    TIMERS.reset()
    with sampler.window("segmenter", vid) as res:
        t = time.perf_counter()
        segments = asyncio.run(seg.process(video_path=video_path, keyframe_dir=kf_dir, video_id=vid))
        wall = time.perf_counter() - t

    duration = probe.get("duration_s") or entry.get("duration_s") or 0.0
    fps = probe.get("fps") or 0.0
    src_frames = probe.get("nb_frames") or int(round(duration * fps))
    lengths = [s.end_time - s.start_time for s in segments]
    n_kf = TIMERS.count("keyframe")

    row: Dict[str, Any] = {
        "video": vid,
        "run": run_idx,
        "category": entry.get("category"),
        "codec": probe.get("codec"),
        "width": probe.get("width"),
        "height": probe.get("height"),
        "fps": fps,
        "duration_s": duration,
        "file_mb": probe.get("file_mb"),
        "src_frames": src_frames,
        "threshold": seg.threshold,
        "sample_fps": seg.sample_fps,
        "frame_skip": TIMERS.extra.get("frame_skip"),
        "frames_processed": TIMERS.extra.get("frames_processed"),
        "wall_s": round(wall, 2),
        "fps_src": round(src_frames / wall, 1) if wall else None,
        "rtf": round(duration / wall, 2) if wall else None,
        "detect_s": round(TIMERS.total("detect"), 2),
        "keyframe_s": round(TIMERS.total("keyframe"), 2),
        "keyframes": n_kf,
        "keyframe_ms_each": round(1000 * TIMERS.total("keyframe") / n_kf, 1) if n_kf else None,
        "dhash_s": round(TIMERS.total("dhash"), 3),
        "other_s": round(wall - TIMERS.total("detect") - TIMERS.total("keyframe") - TIMERS.total("dhash"), 2),
        "segments": len(segments),
        "segments_per_10min": round(10 * 60 * len(segments) / duration, 1) if duration else None,
        "segments_lt_1s": sum(1 for x in lengths if x < 1.0),
        "segments_lt_5s": sum(1 for x in lengths if x < 5.0),
        "seg_min_s": round(min(lengths), 2) if lengths else None,
        "seg_median_s": round(statistics.median(lengths), 2) if lengths else None,
        "seg_max_s": round(max(lengths), 2) if lengths else None,
    }
    row.update({k: res.get(k) for k in ("peak_rss_mb", "mean_cpu_pct", "peak_cpu_pct")})

    if not args.no_decode_baseline and run_idx == 0:
        with sampler.window("decode_only", vid):
            row.update(decode_only(video_path, row["frame_skip"] or 0))
        row["decode_only_fps_src"] = round(src_frames / row["decode_only_s"], 1) if row["decode_only_s"] else None

    g = gold.get(vid)
    if g:
        pred = [s.start_time for s in segments[1:]]
        hits = boundary_match(pred, g["starts"], args.tol)
        p = hits / len(pred) if pred else 0.0
        r = hits / len(g["starts"]) if g["starts"] else 0.0
        row.update(
            gold_boundaries=len(g["starts"]),
            pred_boundaries=len(pred),
            hits=hits,
            precision=round(p, 3),
            recall=round(r, 3),
            f1=round(2 * p * r / (p + r), 3) if p + r else 0.0,
        )

    seg_dir = out_dir / "segments"
    seg_dir.mkdir(parents=True, exist_ok=True)
    (seg_dir / f"{vid}.json").write_text(json.dumps(
        [{"index": s.index, "start": s.start_time, "end": s.end_time,
          "keyframe": Path(s.keyframe_path).name, "dhash": s.keyframe_hash} for s in segments],
        indent=1), encoding="utf-8")
    if not args.keep_keyframes:
        shutil.rmtree(kf_dir, ignore_errors=True)
    return row


# --------------------------------------------------------------------------- OCR

PADDLEX_MODELS = Path.home() / ".paddlex" / "official_models"
OCR_MODEL_NAMES = ["PP-OCRv6_small_det", "PP-OCRv6_small_rec", "PP-FormulaNet_plus-S", "PP-DocLayout_plus-L",
                   "PP-DocBlockLayout", "SLANeXt_wired", "SLANet_plus", "PP-LCNet_x1_0_table_cls",
                   "RT-DETR-L_wired_table_cell_det", "RT-DETR-L_wireless_table_cell_det"]


def dir_mb(path: Path) -> float:
    return round(sum(f.stat().st_size for f in path.rglob("*") if f.is_file()) / 2**20, 1) if path.exists() else 0.0


def ocr_cold_start(sampler: ResourceSampler) -> Dict[str, Any]:
    """Time PP-StructureV3 construction (download if missing + load into RAM) and hook predict()."""
    from app.pipeline.ingestion.ocr import _PPStructureV3Singleton

    before = sorted(p.name for p in PADDLEX_MODELS.iterdir()) if PADDLEX_MODELS.exists() else []
    with sampler.window("ocr_load", "") as res:
        t = time.perf_counter()
        engine = _PPStructureV3Singleton.get_engine()
        load_s = time.perf_counter() - t
    after = sorted(p.name for p in PADDLEX_MODELS.iterdir()) if PADDLEX_MODELS.exists() else []
    engine.predict = _timed("predict", engine.predict)
    return {
        "load_s": round(load_s, 2),
        "downloaded_models": [m for m in after if m not in before],
        "models_dir_mb": dir_mb(PADDLEX_MODELS),
        "peak_rss_mb": res.get("peak_rss_mb"),
    }


def stratified(items: List[Any], n: int) -> List[Any]:
    if n <= 0 or len(items) <= n:
        return list(items)
    step = len(items) / n
    return [items[int(i * step + step / 2)] for i in range(n)]


def image_size(path: Path):
    from PIL import Image
    with Image.open(path) as im:
        return im.size


def profile_ocr_video(vid: str, entry: Dict[str, Any], kf_root: Path, sampler: ResourceSampler,
                      args: argparse.Namespace, warmed: List[bool]) -> Optional[Dict[str, Any]]:
    """
    Mirror the orchestrator on main: plan_ocr_reuse over all segments, then an OCR loop over the
    (sampled) non-reused keyframes, then a figure loop over the same keyframes.
    """
    from app.pipeline.ingestion.figures import PPStructureV3FigureDetector
    from app.pipeline.ingestion.ocr import PPStructureV3OCREngine, _PPStructureV3Singleton
    from app.pipeline.orchestrator import plan_ocr_reuse

    seg_file = kf_root / "segments" / f"{vid}.json"
    kf_dir = kf_root / "keyframes" / vid
    if not seg_file.exists() or not kf_dir.exists():
        print(f"  {vid}: no keyframes in {kf_root} (run the segmenter stage with keyframes kept)", flush=True)
        return None
    segs = json.loads(seg_file.read_text(encoding="utf-8"))
    plan = plan_ocr_reuse([s["dhash"] for s in segs])
    unique = [s for s, src in zip(segs, plan) if src is None and (kf_dir / s["keyframe"]).exists()]
    sample = stratified(unique, args.ocr_sample)
    if not sample:
        return None

    ocr = PPStructureV3OCREngine()
    figs = PPStructureV3FigureDetector()

    if not warmed[0]:
        _PPStructureV3Singleton.process_keyframe(str(kf_dir / sample[0]["keyframe"]))
        _PPStructureV3Singleton._cached_key = None
        _PPStructureV3Singleton._cached_result = None
        warmed[0] = True

    rows: List[Dict[str, Any]] = []
    with sampler.window("ocr", vid) as res:
        # Stage 3: OCR loop (as in orchestrator._run_ocr_batch)
        t_stage = time.perf_counter()
        for s in sample:
            path = kf_dir / s["keyframe"]
            TIMERS.reset()
            t = time.perf_counter()
            out = asyncio.run(ocr.process(keyframe_image=str(path), slide_index=s["index"]))
            ocr_s = time.perf_counter() - t
            w, h = image_size(path)
            text_blocks = [b for b in out.blocks if not b.is_formula]
            rows.append({
                "video": vid,
                "category": entry.get("category"),
                "segment": s["index"],
                "start_s": s["start"],
                "width": w,
                "height": h,
                "ocr_s": round(ocr_s, 3),
                "ocr_predict_calls": TIMERS.count("predict"),
                "ocr_predict_s": round(TIMERS.total("predict"), 3),
                "text_blocks": len(text_blocks),
                "formula_blocks": len(out.blocks) - len(text_blocks),
                "text_chars": len(out.full_text or ""),
            })
        ocr_stage_s = time.perf_counter() - t_stage

        # Stage 4: figure loop (as in orchestrator._run_figures_batch)
        t_stage = time.perf_counter()
        for row, s in zip(rows, sample):
            path = kf_dir / s["keyframe"]
            TIMERS.reset()
            t = time.perf_counter()
            found = asyncio.run(figs.process(keyframe_image=str(path), slide_index=s["index"]))
            row["fig_s"] = round(time.perf_counter() - t, 3)
            row["fig_predict_calls"] = TIMERS.count("predict")
            types = [getattr(f.type, "value", str(f.type)) for f in found]
            row["figures"] = len(found)
            row["tables"] = sum(1 for x in types if x == "table")
            row["charts"] = sum(1 for x in types if x == "chart")
            row["images"] = sum(1 for x in types if x in ("image", "diagram"))
            row["total_s"] = round(row["ocr_s"] + row["fig_s"], 3)
        fig_stage_s = time.perf_counter() - t_stage

    n = len(sample)
    calls = sum(r["ocr_predict_calls"] + r["fig_predict_calls"] for r in rows)
    infer_s = statistics.median(r["ocr_predict_s"] for r in rows)
    per_kf_shipped = (ocr_stage_s + fig_stage_s) / n
    video_row = {
        "video": vid,
        "category": entry.get("category"),
        "segments": len(segs),
        "reused": sum(1 for x in plan if x is not None),
        "unique": len(unique),
        "sampled": n,
        "ocr_stage_s": round(ocr_stage_s, 2),
        "fig_stage_s": round(fig_stage_s, 2),
        "predict_calls": calls,
        "predict_calls_per_kf": round(calls / n, 2),
        "s_per_kf_shipped": round(per_kf_shipped, 2),
        "s_per_inference_median": round(infer_s, 2),
        "s_per_inference_p90": round(sorted(r["ocr_predict_s"] for r in rows)[int(0.9 * (n - 1))], 2),
        "ocr_fps_shipped": round(1 / per_kf_shipped, 3) if per_kf_shipped else None,
        "est_video_ocr_s_shipped": round(per_kf_shipped * len(unique), 1),
        "est_video_ocr_s_one_pass": round(statistics.mean(r["ocr_predict_s"] for r in rows) * len(unique), 1),
        "mean_text_blocks": round(statistics.mean(r["text_blocks"] for r in rows), 1),
        "mean_formula_blocks": round(statistics.mean(r["formula_blocks"] for r in rows), 2),
        "mean_figures": round(statistics.mean(r["figures"] for r in rows), 2),
        "kf_with_table": sum(1 for r in rows if r["tables"]),
        "kf_with_formula": sum(1 for r in rows if r["formula_blocks"]),
    }
    video_row.update({k: res.get(k) for k in ("peak_rss_mb", "mean_cpu_pct", "peak_cpu_pct")})
    return {"video": video_row, "keyframes": rows}


# --------------------------------------------------------------------------- OCR ablations

STRUCT_KW = dict(
    text_detection_model_name="PP-OCRv6_small_det",
    text_recognition_model_name="PP-OCRv6_small_rec",
    formula_recognition_model_name="PP-FormulaNet_plus-S",
    use_doc_orientation_classify=False,
    use_doc_unwarping=False,
    use_textline_orientation=False,
    use_seal_recognition=False,
    use_chart_recognition=False,
)

# id -> (description, kind, extra kwargs, max input height or None)
ABLATIONS = {
    "A": ("as shipped: full PP-StructureV3", "structure", {}, None),
    "B": ("A without table recognition", "structure", {"use_table_recognition": False}, None),
    "C": ("B without formula recognition", "structure",
          {"use_table_recognition": False, "use_formula_recognition": False}, None),
    "D": ("text only: PP-OCRv6 det + rec", "text", {}, None),
    "E": ("D on input scaled to 480p", "text", {}, 480),
    "F": ("B on input scaled to 480p", "structure", {"use_table_recognition": False}, 480),
}


def build_ablation(kind: str, extra: Dict[str, Any]):
    if kind == "structure":
        from paddleocr import PPStructureV3
        return PPStructureV3(device="cpu", **STRUCT_KW, **extra)
    from paddleocr import PaddleOCR
    return PaddleOCR(text_detection_model_name=STRUCT_KW["text_detection_model_name"],
                     text_recognition_model_name=STRUCT_KW["text_recognition_model_name"],
                     use_doc_orientation_classify=False, use_doc_unwarping=False,
                     use_textline_orientation=False, device="cpu")


def load_input(path: Path, max_h: Optional[int]):
    if not max_h:
        return str(path)
    import cv2
    img = cv2.imread(str(path))
    h, w = img.shape[:2]
    if h <= max_h:
        return img
    return cv2.resize(img, (round(w * max_h / h), max_h), interpolation=cv2.INTER_AREA)


def run_ablation_image(model, kind: str, inp, bench) -> Dict[str, Any]:
    t = time.perf_counter()
    res = model.predict(inp)[0]
    secs = time.perf_counter() - t
    if kind == "structure":
        md = res.markdown
        raw = md.get("markdown_texts", "") if isinstance(md, dict) else str(md)
        text, formulas = bench.split_math(raw)
        text = bench.strip_markup(text)
        labels = [b.get("block_label") for b in res.json["res"].get("parsing_res_list", [])]
    else:
        text, formulas = "\n".join(res.json["res"]["rec_texts"]), []
        labels = []
    return {"seconds": secs, "text": text, "formulas": formulas,
            "n_table": labels.count("table"), "n_formula_blocks": sum(1 for x in labels if x in ("formula", "display_formula", "inline_formula")),
            "n_image": sum(1 for x in labels if x in ("image", "chart", "figure"))}


def profile_ablations(args: argparse.Namespace, out_dir: Path, sampler: ResourceSampler) -> List[Dict[str, Any]]:
    import gc
    bench_dir = Path(args.benchmark_dir)
    sys.path.insert(0, str(bench_dir))
    import common as bench  # src/ocr/benchmark/common.py
    import evaluate as bench_eval

    # Keyframe sample: spread evenly over every video found in --keyframes-from, unique slides only.
    from app.pipeline.orchestrator import plan_ocr_reuse
    kf_root = Path(args.keyframes_from or out_dir)
    per_video: Dict[str, List[Path]] = {}
    for seg_file in sorted((kf_root / "segments").glob("*.json")):
        vid = seg_file.stem
        segs = json.loads(seg_file.read_text(encoding="utf-8"))
        plan = plan_ocr_reuse([s["dhash"] for s in segs])
        paths = [kf_root / "keyframes" / vid / s["keyframe"] for s, src in zip(segs, plan) if src is None]
        per_video[vid] = [p for p in paths if p.exists()]
    per_video = {k: v for k, v in per_video.items() if v}
    k_each = max(1, args.ablation_keyframes // max(1, len(per_video)))
    keyframes = [(vid, p) for vid, ps in per_video.items() for p in stratified(ps, k_each)]

    with open(bench_dir / "manifest.csv", encoding="utf-8") as f:
        bench_rows = [r for r in csv.DictReader(f) if r["variant"] in args.benchmark_variants.split(",")]
    gts = {r["gt_id"]: bench.load_json(bench_dir / "gt" / f"{r['gt_id']}.json") for r in bench_rows}

    items = [("keyframes", vid, p, None) for vid, p in keyframes] + \
            [(f"bench_{r['variant']}", r["id"], bench_dir / "data" / r["image"], r) for r in bench_rows]
    print(f"Ablations {args.ablations}: {len(keyframes)} keyframes from {len(per_video)} videos + "
          f"{len(bench_rows)} benchmark images", flush=True)

    per_image: List[Dict[str, Any]] = []
    ref_text: Dict[str, str] = {}
    summary: List[Dict[str, Any]] = []
    for cid in [c.strip() for c in args.ablations.split(",") if c.strip()]:
        desc, kind, extra, max_h = ABLATIONS[cid]
        with sampler.window(f"ablation_{cid}", "") as res:
            t = time.perf_counter()
            model = build_ablation(kind, extra)
            load_s = time.perf_counter() - t
            run_ablation_image(model, kind, load_input(items[0][2], max_h), bench)  # warm-up
            for n, (subset, item_id, path, brow) in enumerate(items, 1):
                out = run_ablation_image(model, kind, load_input(path, max_h), bench)
                row = {"config": cid, "subset": subset, "item": item_id if subset != "keyframes" else f"{item_id}/{path.name}",
                       "seconds": round(out["seconds"], 3), "chars": len(out["text"]),
                       "n_formulas": len(out["formulas"]), "n_table": out["n_table"],
                       "n_formula_blocks": out["n_formula_blocks"], "n_image": out["n_image"]}
                if brow is not None:
                    gt = gts[brow["gt_id"]]
                    fsim = bench_eval.formula_sim(gt["formulas"], out["formulas"])
                    row.update(cer=round(bench_eval.cer(gt["text"], out["text"]), 4),
                               bow_f1=round(bench_eval.bow_f1(gt["text"], out["text"]), 4),
                               formula=round(fsim, 4) if fsim is not None else None,
                               has_gt_formula=fsim is not None)
                else:
                    key = row["item"]
                    if cid == "A":
                        ref_text[key] = out["text"] + " " + " ".join(out["formulas"])
                    if key in ref_text:
                        row["bow_f1_vs_A"] = round(bench_eval.bow_f1(ref_text[key], out["text"] + " " + " ".join(out["formulas"])), 4)
                per_image.append(row)
                if n % 25 == 0:
                    print(f"  {cid}: {n}/{len(items)}", flush=True)
                    write_csv(out_dir / "ocr_ablation_images.csv", per_image)
        del model
        gc.collect()

        for subset in sorted({i[0] for i in items}):
            rs = [r for r in per_image if r["config"] == cid and r["subset"] == subset]
            secs = sorted(r["seconds"] for r in rs)
            s = {"config": cid, "description": desc, "subset": subset, "n": len(rs),
                 "load_s": round(load_s, 1),
                 "s_median": round(statistics.median(secs), 3),
                 "s_mean": round(statistics.mean(secs), 3),
                 "s_p90": round(secs[int(0.9 * (len(secs) - 1))], 3),
                 "fps": round(len(secs) / sum(secs), 3),
                 "peak_rss_mb": res.get("peak_rss_mb"), "mean_cpu_pct": res.get("mean_cpu_pct"),
                 "mean_chars": round(statistics.mean(r["chars"] for r in rs), 0),
                 "imgs_with_table": sum(1 for r in rs if r["n_table"]),
                 "imgs_with_formula": sum(1 for r in rs if r["n_formulas"])}
            if subset == "keyframes":
                vs = [r["bow_f1_vs_A"] for r in rs if "bow_f1_vs_A" in r]
                s["bow_f1_vs_A"] = round(100 * statistics.mean(vs), 1) if vs else None
            else:
                s["cer"] = round(statistics.mean(r["cer"] for r in rs), 3)
                s["bow_f1"] = round(100 * statistics.mean(r["bow_f1"] for r in rs), 1)
                fr = [r["formula"] for r in rs if r["has_gt_formula"]]
                s["formula_sim"] = round(100 * statistics.mean(fr), 1) if fr else None
            summary.append(s)
            print(f"  {cid} {subset}: {s['s_median']} s median, {s['fps']} FPS"
                  + (f", CER {s['cer']}, BoW F1 {s['bow_f1']}, formula {s['formula_sim']}" if "cer" in s else
                     f", BoW F1 vs A {s.get('bow_f1_vs_A')}"), flush=True)
        write_csv(out_dir / "ocr_ablation_images.csv", per_image)
        write_csv(out_dir / "ocr_ablations.csv", summary)
    return summary


def ablation_summary_lines(summary: List[Dict[str, Any]]) -> List[str]:
    lines = ["", "## OCR ablations (one predict() per image, CPU)", "",
             "Keyframes: no ground truth, so `BoW F1 vs A` = word overlap with config A's output (A = 100). "
             "Benchmark: OmniDocBench slides from `src/ocr/benchmark` (CER lower is better; BoW F1 and formula "
             "similarity higher is better, formula only on pages that have formulas).", "",
             "| config | what | subset | n | load s | s/img median | p90 | FPS | CER | BoW F1 | formula sim | "
             "BoW F1 vs A | imgs w/ table | imgs w/ formula | peak RAM MB |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for s in summary:
        lines.append(
            f"| {s['config']} | {s['description']} | {s['subset']} | {s['n']} | {fmt(s['load_s'])} | {fmt(s['s_median'], 2)} | "
            f"{fmt(s['s_p90'], 2)} | {fmt(s['fps'], 2)} | {fmt(s.get('cer'), 3)} | {fmt(s.get('bow_f1'))} | "
            f"{fmt(s.get('formula_sim'))} | {fmt(s.get('bow_f1_vs_A'))} | {s['imgs_with_table']} | {s['imgs_with_formula']} | "
            f"{fmt(s.get('peak_rss_mb'), 0)} |")
    return lines


# --------------------------------------------------------------------------- output

def write_csv(path: Path, rows: List[Dict[str, Any]]) -> None:
    if not rows:
        return
    keys: List[str] = []
    for r in rows:
        for k in r:
            if k not in keys:
                keys.append(k)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)


def median_by_video(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """One row per video; timing columns are the median over repeats."""
    timing = ["wall_s", "fps_src", "rtf", "detect_s", "keyframe_s", "keyframe_ms_each", "dhash_s", "other_s",
              "peak_rss_mb", "mean_cpu_pct"]
    out: Dict[str, Dict[str, Any]] = {}
    groups: Dict[str, List[Dict[str, Any]]] = {}
    for r in rows:
        groups.setdefault(r["video"], []).append(r)
    for vid, rs in groups.items():
        merged = dict(rs[0])
        for k in timing:
            vals = [r[k] for r in rs if r.get(k) is not None]
            if vals:
                merged[k] = round(statistics.median(vals), 2)
        merged["runs"] = len(rs)
        out[vid] = merged
    return list(out.values())


def fmt(v: Any, nd: int = 1) -> str:
    if v is None or v == "":
        return "–"
    if isinstance(v, float):
        return f"{v:.{nd}f}"
    return str(v)


def write_summary(path: Path, machine: Dict[str, Any], seg_rows: List[Dict[str, Any]],
                  ocr_rows: Optional[List[Dict[str, Any]]] = None, cold: Optional[Dict[str, Any]] = None) -> None:
    rows = median_by_video(seg_rows) if seg_rows else []
    lines = [
        f"# Profiling summary ({machine['run_started']})",
        "",
        f"- Machine: {machine.get('cpu_model')} · {machine.get('cpu_physical')}C/{machine.get('cpu_logical')}T · "
        f"{machine.get('ram_gb')} GB RAM · {machine.get('platform')}",
        f"- Code: commit `{machine.get('git_commit')}`{' (backend/app modified!)' if machine.get('git_dirty') else ''}, "
        f"scenedetect {machine['packages'].get('scenedetect')}, OpenCV {machine.get('cv2_loaded')}, "
        f"CUDA_VISIBLE_DEVICES={machine['env'].get('CUDA_VISIBLE_DEVICES')}",
        f"- Segmenter timings are the median of {max(r['runs'] for r in rows) if rows else 0} run(s) per video.",
        "",
    ]
    if rows:
        lines += [
        "## Segmenter",
        "",
        "FPS = source frames / wall s (target > 10). RTF = video s / wall s. "
        "Decode-only = the same read pattern with no detector, no keyframes.",
        "",
        "| video | type | codec | res | dur min | wall s | FPS | RTF | detect s | decode-only s | keyframes | ms/kf | "
        "kf s | segs | <1 s | median s | F1 | peak RAM MB | CPU % |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|",
        ]
    for r in rows:
        lines.append(
            f"| {r['video']} | {r.get('category') or ''} | {r.get('codec') or ''} | {r.get('height') or ''}p | "
            f"{fmt(r['duration_s'] / 60)} | {fmt(r['wall_s'])} | {fmt(r['fps_src'])} | {fmt(r['rtf'])} | "
            f"{fmt(r['detect_s'])} | {fmt(r.get('decode_only_s'))} | {r['keyframes']} | {fmt(r['keyframe_ms_each'], 0)} | "
            f"{fmt(r['keyframe_s'])} | {r['segments']} | {r['segments_lt_1s']} | {fmt(r['seg_median_s'])} | "
            f"{fmt(r.get('f1'), 2)} | {fmt(r.get('peak_rss_mb'), 0)} | {fmt(r.get('mean_cpu_pct'), 0)} |"
        )
    if rows:
        tot_wall = sum(r["wall_s"] for r in rows)
        tot_dur = sum(r["duration_s"] for r in rows)
        tot_frames = sum(r["src_frames"] for r in rows)
        tot_detect = sum(r["detect_s"] for r in rows)
        tot_kf = sum(r["keyframe_s"] for r in rows)
        tot_dec = sum(r.get("decode_only_s") or 0 for r in rows)
        lines += [
            "",
            f"**Total:** {tot_dur / 60:.1f} min of video in {tot_wall:.1f} s → "
            f"**{tot_frames / tot_wall:.1f} FPS**, RTF {tot_dur / tot_wall:.1f}.",
            "",
            f"Where the time goes: scene detection {100 * tot_detect / tot_wall:.0f} % "
            f"(of which plain decoding ≈ {tot_dec:.1f} s = {100 * tot_dec / tot_wall:.0f} % of wall), "
            f"keyframe extraction {100 * tot_kf / tot_wall:.0f} %, other {100 * (tot_wall - tot_detect - tot_kf) / tot_wall:.0f} %.",
        ]
        f1s = [r for r in rows if r.get("f1") is not None]
        if f1s:
            hits = sum(r["hits"] for r in f1s)
            npred = sum(r["pred_boundaries"] for r in f1s)
            ngold = sum(r["gold_boundaries"] for r in f1s)
            p, rc = hits / npred if npred else 0, hits / ngold if ngold else 0
            lines.append("")
            lines.append(
                f"LPM boundary accuracy (±{f1s[0].get('tol', 3)} s, {len(f1s)} videos, pooled): "
                f"P {p:.2f} · R {rc:.2f} · **F1 {2 * p * rc / (p + rc) if p + rc else 0:.2f}**."
            )
    if ocr_rows:
        lines += ["", "## OCR (PP-StructureV3, as shipped on main)", ""]
        if cold:
            lines.append(
                f"Cold start: {cold['load_s']:.1f} s to build the pipeline"
                + (f" (downloaded {', '.join(cold['downloaded_models'])})" if cold.get("downloaded_models") else " (models already on disk)")
                + f"; model folder {cold['models_dir_mb']:.0f} MB; RAM after load {fmt(cold.get('peak_rss_mb'), 0)} MB."
            )
            lines.append("")
        lines += [
            "s/kf shipped = (OCR loop + figure loop) / keyframes, i.e. what ingestion pays per unique keyframe. "
            "Inference = one PP-StructureV3 predict() call. Target: OCR > 5 FPS = 0.2 s/kf.",
            "",
            "| video | type | segs | reused | unique | sampled | predict/kf | s/kf shipped | s/inference (median) | p90 | FPS | "
            "est. video OCR s | est. one pass s | text blocks | formula kf | table kf | peak RAM MB | CPU % |",
            "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|",
        ]
        for r in ocr_rows:
            lines.append(
                f"| {r['video']} | {r.get('category') or ''} | {r['segments']} | {r['reused']} | {r['unique']} | {r['sampled']} | "
                f"{fmt(r['predict_calls_per_kf'], 2)} | {fmt(r['s_per_kf_shipped'], 2)} | {fmt(r['s_per_inference_median'], 2)} | "
                f"{fmt(r['s_per_inference_p90'], 2)} | {fmt(r['ocr_fps_shipped'], 2)} | {fmt(r['est_video_ocr_s_shipped'])} | "
                f"{fmt(r['est_video_ocr_s_one_pass'])} | {fmt(r['mean_text_blocks'])} | {r['kf_with_formula']}/{r['sampled']} | "
                f"{r['kf_with_table']}/{r['sampled']} | {fmt(r.get('peak_rss_mb'), 0)} | {fmt(r.get('mean_cpu_pct'), 0)} |"
            )
        n = sum(r["sampled"] for r in ocr_rows)
        t = sum(r["ocr_stage_s"] + r["fig_stage_s"] for r in ocr_rows)
        c = sum(r["predict_calls"] for r in ocr_rows)
        lines += ["", f"**Total:** {n} keyframes in {t:.1f} s -> **{t / n:.2f} s/kf ({n / t:.2f} FPS)**, "
                  f"{c / n:.2f} predict() calls per keyframe."]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


# --------------------------------------------------------------------------- main

def select_videos(manifest: Dict[str, Any], spec: str) -> List[Dict[str, Any]]:
    by_raw = {raw_id(v["video_id"]): v for v in manifest["videos"]}
    if spec == "all":
        return list(by_raw.values())
    ids = QUICK_SET if spec == "quick" else [raw_id(x.strip()) for x in spec.split(",") if x.strip()]
    missing = [i for i in ids if i not in by_raw]
    if missing:
        raise SystemExit(f"Not in manifest: {', '.join(missing)}")
    return [by_raw[i] for i in ids]


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data-dir", type=Path, default=os.environ.get("PROFILE_DATA_DIR"),
                    help="folder with <group>/unordered/<id>/<id>.mp4 (env PROFILE_DATA_DIR)")
    ap.add_argument("--manifest", type=Path, default=os.environ.get("PROFILE_MANIFEST"),
                    help="team-b manifest.json (env PROFILE_MANIFEST)")
    ap.add_argument("--videos", default="quick", help="quick | all | comma-separated ids")
    ap.add_argument("--stages", default="segmenter", help="comma-separated: segmenter, ocr, ablations")
    ap.add_argument("--ablations", default="A,B,C,D,E,F", help="ablation configs to run, A first (see ABLATIONS)")
    ap.add_argument("--ablation-keyframes", type=int, default=100, help="keyframes for ablations, spread over videos")
    ap.add_argument("--benchmark-dir", type=Path, default=REPO_DIR / "src" / "ocr" / "benchmark")
    ap.add_argument("--benchmark-variants", default="clean,video480")
    ap.add_argument("--ocr-sample", type=int, default=50,
                    help="max unique keyframes per video for OCR, spread over time (0 = all)")
    ap.add_argument("--keyframes-from", type=Path, default=None,
                    help="earlier run folder with segments/ and keyframes/ (default: this run's)")
    ap.add_argument("--repeat", type=int, default=1, help="runs per video; timings report the median")
    ap.add_argument("--tol", type=float, default=3.0, help="boundary match tolerance in seconds")
    ap.add_argument("--no-decode-baseline", action="store_true", help="skip the decode-only pass")
    ap.add_argument("--keep-keyframes", action="store_true", default=True)
    ap.add_argument("--drop-keyframes", dest="keep_keyframes", action="store_false")
    ap.add_argument("--allow-gpu", action="store_true", help="do not hide CUDA devices")
    ap.add_argument("--out", type=Path, default=None, help="default: backend/cache/profiling/<run_id>")
    args = ap.parse_args(argv)

    if not args.allow_gpu:
        os.environ["CUDA_VISIBLE_DEVICES"] = "-1"  # an empty value is ignored on Windows
    if not args.data_dir or not args.manifest:
        ap.error("--data-dir and --manifest are required (or set PROFILE_DATA_DIR / PROFILE_MANIFEST)")
    if str(BACKEND_DIR) not in sys.path:
        sys.path.insert(0, str(BACKEND_DIR))

    stages = {s.strip() for s in args.stages.split(",") if s.strip()}
    unknown = stages - {"segmenter", "ocr", "ablations"}
    if unknown:
        ap.error(f"unsupported stages for now: {', '.join(sorted(unknown))}")

    manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    entries = select_videos(manifest, args.videos)
    gold = json.loads(GOLD_PATH.read_text(encoding="utf-8"))["videos"] if GOLD_PATH.exists() else {}

    run_id = datetime.now().strftime("%Y%m%d-%H%M%S") + f"-{args.videos if args.videos in ('quick', 'all') else 'custom'}"
    out_dir = args.out or (BACKEND_DIR / "cache" / "profiling" / run_id)
    out_dir.mkdir(parents=True, exist_ok=True)

    machine = machine_info(args)
    (out_dir / "machine.json").write_text(json.dumps(machine, indent=1), encoding="utf-8")
    install_segmenter_timers()
    kf_root = args.keyframes_from or out_dir
    if stages & {"ocr", "ablations"} and "segmenter" not in stages and not args.keyframes_from:
        ap.error("--stages ocr/ablations without segmenter needs --keyframes-from <earlier run folder>")

    sampler = ResourceSampler()
    sampler.start()
    seg_rows: List[Dict[str, Any]] = []
    ocr_rows: List[Dict[str, Any]] = []
    ocr_kf_rows: List[Dict[str, Any]] = []
    cold: Optional[Dict[str, Any]] = None
    warmed = [False]
    abl: List[Dict[str, Any]] = []
    try:
        for n, entry in enumerate(entries if stages & {"segmenter", "ocr"} else [], 1):
            vid = raw_id(entry["video_id"])
            path = find_video_file(Path(args.data_dir), vid)
            if path is None and "segmenter" in stages:
                print(f"[{n}/{len(entries)}] {vid}: video file not found, skipped", flush=True)
                continue
            for run_idx in range(args.repeat if "segmenter" in stages else 0):
                row = profile_segmenter(entry, path, out_dir, sampler, gold, args, run_idx)
                row["tol"] = args.tol
                seg_rows.append(row)
                print(
                    f"[{n}/{len(entries)}] {vid} run {run_idx + 1}: {row['duration_s'] / 60:.1f} min "
                    f"{row['codec']} {row['height']}p -> {row['wall_s']:.1f} s, {row['fps_src']} FPS, "
                    f"RTF {row['rtf']}, {row['segments']} segs"
                    + (f", F1 {row['f1']:.2f}" if "f1" in row else "")
                    + (f", decode-only {row['decode_only_s']} s" if "decode_only_s" in row else ""),
                    flush=True,
                )
                write_csv(out_dir / "segmenter_videos.csv", seg_rows)
            if "ocr" in stages:
                if cold is None:
                    print("Loading PP-StructureV3 (cold start)...", flush=True)
                    cold = ocr_cold_start(sampler)
                    (out_dir / "ocr_cold_start.json").write_text(json.dumps(cold, indent=1), encoding="utf-8")
                    print(f"  loaded in {cold['load_s']} s, downloaded: {cold['downloaded_models'] or 'nothing'}", flush=True)
                got = profile_ocr_video(vid, entry, Path(kf_root), sampler, args, warmed)
                if got:
                    v = got["video"]
                    ocr_rows.append(v)
                    ocr_kf_rows.extend(got["keyframes"])
                    print(
                        f"[{n}/{len(entries)}] {vid} OCR: {v['sampled']}/{v['unique']} unique kf "
                        f"({v['reused']} reused) -> {v['s_per_kf_shipped']} s/kf shipped, "
                        f"{v['predict_calls_per_kf']} predict/kf, {v['s_per_inference_median']} s/inference",
                        flush=True,
                    )
                    write_csv(out_dir / "ocr_keyframes.csv", ocr_kf_rows)
                    write_csv(out_dir / "ocr_videos.csv", ocr_rows)
        if "ablations" in stages:
            abl = profile_ablations(args, out_dir, sampler)
    finally:
        sampler.stop()
        write_csv(out_dir / "resources.csv", sampler.rows)
        write_csv(out_dir / "segmenter_videos.csv", seg_rows)
        write_csv(out_dir / "ocr_keyframes.csv", ocr_kf_rows)
        write_csv(out_dir / "ocr_videos.csv", ocr_rows)
        if seg_rows or ocr_rows:
            write_summary(out_dir / "summary.md", machine, seg_rows, ocr_rows, cold)
        if abl:
            if not (out_dir / "summary.md").exists():
                write_summary(out_dir / "summary.md", machine, [], [], None)
            with open(out_dir / "summary.md", "a", encoding="utf-8") as f:
                f.write("\n".join(ablation_summary_lines(abl)) + "\n")
    print(f"Results: {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
