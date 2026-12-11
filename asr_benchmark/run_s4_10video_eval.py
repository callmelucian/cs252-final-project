"""
10-Segment (~5 min each) Equal-Length Technical Video Benchmark for S4-base & S4-tiny ONLY.

Evaluates S4 (tiny.en / base.en + 480p callmelucian OCR + PhoneticOCRCorrector) across
10 distinct real technical videos (5 with slides, 5 without slides: chalkboard/paper/animation),
each snapped cleanly to VTT cue boundaries at ~300s (~5.0 min) to eliminate length & boundary bias.

Logs live progress, ETA, runtime, WER + S/D/I, Technical Keyword Recall, and 60m runtime estimates,
and saves incremental results after every phase and segment under output/asr_benchmark/s4_10video_eval/.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import gc
import html
import json
import logging
import re
import subprocess
import sys
import time
import urllib.request
import wave
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

# Pre-import ctranslate2/faster_whisper before PaddleOCR on Windows so Paddle's
# bundled OpenMP/MKL DLLs cannot shadow ctranslate2 DLL dependencies (WinError 127).
import ctranslate2  # noqa: E402, F401
import faster_whisper  # noqa: E402, F401

from asr_benchmark.asr_pipeline import (
    CPUWhisperRunner,
    PhoneticOCRCorrector,
    VideoSlideSegment,
    WordItem,
    compute_asr_metrics,
    current_rss_mb,
    estimate_60min_runtime,
    segment_video_480p,
)
from asr_benchmark.ocr_helper import (
    CallmelucianOCRHelper,
    SlideOCRResult,
    extract_slide_vocab,
    plan_ocr_reuse,
)

sys.stdout.reconfigure(line_buffering=True)

OUT_DIR = REPO_ROOT / "output" / "asr_benchmark" / "s4_10video_eval"
YTDLP_BIN = Path(sys.executable).parent / "yt-dlp.exe"

# Balanced diverse technical videos with verified human-authored English subtitles:
# 6 with_slide candidates (target 5) + 6 no_slide candidates (target 5)
VIDEO_CANDIDATES: List[Dict[str, Any]] = [
    # --- WITH SLIDES ---
    {
        "id": "CS231n_L9_slides",
        "yt_id": "DAOcjicFr1Y",
        "category": "with_slide",
        "domain": "Stanford CS231n CNN Architectures",
        "anchor_s": 120.0,
    },
    {
        "id": "CS231n_L1_slides",
        "yt_id": "vT1JzLTH4G4",
        "category": "with_slide",
        "domain": "Stanford CS231n Intro Vision",
        "anchor_s": 120.0,
    },
    {
        "id": "MIT_6S191_L1_slides",
        "yt_id": "njKP3FqW3Sk",
        "category": "with_slide",
        "domain": "MIT 6.S191 Intro Deep Learning",
        "anchor_s": 120.0,
    },
    {
        "id": "MIT_6S191_L2_slides",
        "yt_id": "QDX-1M5Nj7s",
        "category": "with_slide",
        "domain": "MIT 6.S191 Deep Sequence Models",
        "anchor_s": 120.0,
    },
    {
        "id": "StatQuest_PCA_slides",
        "yt_id": "FgakZw6K1QQ",
        "category": "with_slide",
        "domain": "StatQuest PCA Analysis",
        "anchor_s": 60.0,
    },
    # --- WITHOUT SLIDES (Chalkboard / Paper / Talking-Head / Math Animation) ---
    {
        "id": "MIT_1806_L1_chalk",
        "yt_id": "ZK3O402wf1c",
        "category": "no_slide",
        "domain": "MIT 18.06 Linear Algebra (Chalkboard)",
        "anchor_s": 120.0,
    },
    {
        "id": "MIT_6006_L1_chalk",
        "yt_id": "HtSuA80QTyo",
        "category": "no_slide",
        "domain": "MIT 6.006 Algorithms (Chalkboard)",
        "anchor_s": 120.0,
    },
    {
        "id": "Numberphile_Riemann_paper",
        "yt_id": "d6c6uIyieoo",
        "category": "no_slide",
        "domain": "Numberphile Riemann Hypothesis (Paper)",
        "anchor_s": 60.0,
    },
    {
        "id": "Computerphile_SQL_talk",
        "yt_id": "ciNHn38EyRc",
        "category": "no_slide",
        "domain": "Computerphile SQL Injection (Talk/Paper)",
        "anchor_s": 60.0,
    },
    {
        "id": "3B1B_Attention_anim",
        "yt_id": "eMlx5fFNoYc",
        "category": "no_slide",
        "domain": "3Blue1Brown Attention (Animation)",
        "anchor_s": 60.0,
    },
    # Backup no_slide
    {
        "id": "3B1B_LLMFacts_anim",
        "yt_id": "9-Jl0dxWQs8",
        "category": "no_slide",
        "domain": "3Blue1Brown LLM Facts (Animation)",
        "anchor_s": 60.0,
    },
]


def setup_logger(out_dir: Path) -> logging.Logger:
    out_dir.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("s4_10video_eval")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    fmt = logging.Formatter("[%(asctime)s] %(message)s", datefmt="%H:%M:%S")
    sh = logging.StreamHandler(sys.stdout)
    sh.setFormatter(fmt)
    fh = logging.FileHandler(out_dir / "run.log", mode="a", encoding="utf-8")
    fh.setFormatter(fmt)
    logger.addHandler(sh)
    logger.addHandler(fh)
    return logger


def _progress_bar(done: int, total: int, width: int = 20) -> str:
    if total <= 0:
        return "[?]"
    filled = int(round(width * done / total))
    return "[" + "#" * filled + "-" * (width - filled) + f"] {done}/{total} ({100.0 * done / total:5.1f}%)"


def _save_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def _ts_to_seconds(ts_str: str) -> float:
    parts = ts_str.replace(",", ".").split(":")
    if len(parts) == 3:
        return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
    return int(parts[0]) * 60 + float(parts[1])


def parse_vtt_cues(vtt_path: Path) -> List[Tuple[float, float, str]]:
    """Parse manual VTT cues into [(start_s, end_s, clean_text), ...], stripping tags & stage markers."""
    raw = vtt_path.read_text(encoding="utf-8", errors="ignore")
    ts_re = re.compile(r"((?:\d{1,2}:)?\d{2}:\d{2}[.,]\d{3})\s*-->\s*((?:\d{1,2}:)?\d{2}:\d{2}[.,]\d{3})")

    cues: List[Tuple[float, float, str]] = []
    cur_start: Optional[float] = None
    cur_end: Optional[float] = None
    cur_lines: List[str] = []

    def _flush() -> None:
        nonlocal cur_start, cur_end, cur_lines
        if cur_start is not None and cur_end is not None and cur_lines:
            joined = html.unescape(" ".join(cur_lines)).replace("\xa0", " ")
            joined = re.sub(r"<[^>]+>", " ", joined)
            # Strip non-speech annotations like [Music], [Applause], [INAUDIBLE], (Laughter)
            joined = re.sub(r"\[[^\]]*\]|\([^)]*(?:music|applause|laughter|sigh|cough|inaudible)[^)]*\)", " ", joined, flags=re.I)
            # Strip ALL-CAPS speaker prefixes in OCW transcripts (e.g. "ANA BELL:", "GILBERT STRANG:", "PROFESSOR:", "AUDIENCE:")
            joined = re.sub(
                r"(?:^|\s)(?:PROFESSOR|AUDIENCE|STUDENT|INSTRUCTOR|NARRATOR|SPEAKER|[A-Z]{2,}(?:\s+[A-Z]{2,})+):\s*",
                " ",
                joined,
            )
            joined = re.sub(r"(?:^|\s)(?:>>|-)\s+", " ", joined)
            joined = " ".join(joined.split())
            low = joined.lower()
            if cur_start < 25.0 and (
                "provided under a creative commons license" in low
                or "support will help mit opencourseware" in low
                or "continue to offer high-quality" in low
                or "continue to offer high quality" in low
            ):
                joined = ""
            if joined:
                cues.append((cur_start, cur_end, joined))
        cur_start, cur_end, cur_lines = None, None, []

    for line in raw.splitlines():
        s = line.strip()
        m = ts_re.search(s)
        if m:
            _flush()
            cur_start = _ts_to_seconds(m.group(1))
            cur_end = _ts_to_seconds(m.group(2))
            continue
        if not s or s.isdigit() or s.startswith(("WEBVTT", "Kind:", "Language:", "NOTE", "STYLE")):
            if not s:
                _flush()
            continue
        if cur_start is not None:
            cur_lines.append(s)

    _flush()
    return cues


def select_cue_aligned_window(
    cues: List[Tuple[float, float, str]],
    anchor_s: float,
    target_dur_s: float = 300.0,
) -> Tuple[float, float, str]:
    """
    Pick [t_start, t_end] ~300s (5 min) snapped cleanly to VTT cue boundaries so no
    spoken sentence/word is sliced mid-cue at either end.
    """
    if not cues:
        raise ValueError("No speech cues found in VTT")

    max_end = cues[-1][1]
    effective_anchor = anchor_s
    if max_end - effective_anchor < target_dur_s + 5.0:
        effective_anchor = max(0.0, max_end - target_dur_s - 5.0)
        if effective_anchor > 60.0:
            effective_anchor = 30.0

    # Snap t_start to first cue >= effective_anchor (preferring pause >= 0.25s if near anchor)
    start_idx = 0
    for i, (st, en, _) in enumerate(cues):
        if st >= effective_anchor:
            start_idx = i
            break
    for j in range(start_idx, min(len(cues), start_idx + 8)):
        if j > 0 and (cues[j][0] - cues[j - 1][1]) >= 0.25:
            start_idx = j
            break

    t_start = cues[start_idx][0]
    # Add tiny 0.15s pre-roll padding before cue start if gap permits
    if start_idx > 0:
        t_start = max(cues[start_idx - 1][1], t_start - 0.15)
    else:
        t_start = max(0.0, t_start - 0.15)

    # Snap t_end to last cue ending near t_start + target_dur_s
    end_idx = start_idx
    for i in range(start_idx, len(cues)):
        if cues[i][1] - t_start <= target_dur_s + 6.0:
            end_idx = i
        else:
            break

    t_end = cues[end_idx][1]
    if end_idx + 1 < len(cues):
        t_end = min(cues[end_idx + 1][0], t_end + 0.15)
    else:
        t_end = t_end + 0.15

    ref_text = " ".join(cues[k][2] for k in range(start_idx, end_idx + 1))
    return round(t_start, 2), round(t_end, 2), ref_text


def _wav_duration(path: Path) -> float:
    with wave.open(str(path), "rb") as wf:
        return wf.getnframes() / float(wf.getframerate())


def _pick_best_vtt(vtts: List[Path]) -> Optional[Path]:
    if not vtts:
        return None
    def _rank(p: Path) -> Tuple[int, str]:
        name = p.name.lower()
        if name.endswith(".en.vtt"):
            return (0, name)
        if ".en-us." in name or ".en-orig." in name:
            return (1, name)
        return (2, name)
    return sorted(vtts, key=_rank)[0]


def _prepare_one_segment(
    cand: Dict[str, Any],
    ds_dir: Path,
    ytdlp: str,
    logger: logging.Logger,
) -> Optional[Dict[str, Any]]:
    cat = cand["category"]
    seg_id = cand["id"]
    yt_id = cand.get("yt_id", "")
    mp4_url = cand.get("mp4_url")
    vtt_url = cand.get("vtt_url")
    is_direct_http = bool(mp4_url and vtt_url)
    url = f"https://www.youtube.com/watch?v={yt_id}" if yt_id else str(mp4_url or "")
    seg_dir = ds_dir / seg_id
    seg_dir.mkdir(parents=True, exist_ok=True)

    mp4_path = seg_dir / f"{seg_id}.mp4"
    wav_path = seg_dir / f"{seg_id}_16k.wav"
    ref_path = seg_dir / f"{seg_id}_ref.txt"
    meta_path = seg_dir / f"{seg_id}_meta.json"

    if meta_path.exists() and mp4_path.exists() and wav_path.exists() and ref_path.exists():
        m = json.loads(meta_path.read_text(encoding="utf-8"))
        return m

    try:
        vtt_file = _pick_best_vtt(list(seg_dir.glob("*.vtt")))
        if vtt_file is None:
            if is_direct_http:
                logger.info(f"[Phase A] Fetching OCW human EN subtitles for {seg_id}...")
                req = urllib.request.Request(str(vtt_url), headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=30) as resp:
                    vtt_bytes = resp.read()
                vtt_file = seg_dir / f"{seg_id}.en.vtt"
                vtt_file.write_bytes(vtt_bytes)
            else:
                logger.info(f"[Phase A] Downloading manual EN subtitles for {seg_id} ({yt_id})...")
                subprocess.run(
                    [
                        ytdlp, "--js-runtimes", "node",
                        "--skip-download", "--write-subs",
                        "--sub-langs", "en,en-.*", "--sub-format", "vtt",
                        "-o", str(seg_dir / f"{seg_id}.%(ext)s"),
                        url,
                    ],
                    check=True, capture_output=True, text=True, timeout=60,
                )
                vtt_file = _pick_best_vtt(list(seg_dir.glob("*.vtt")))
        if vtt_file is None:
            logger.warning(f"[Phase A] No VTT saved for {seg_id}; skipping.")
            return None

        cues = parse_vtt_cues(vtt_file)
        t_start, t_end, ref_text = select_cue_aligned_window(cues, anchor_s=cand["anchor_s"], target_dur_s=300.0)
        if t_end - t_start < 240.0:
            logger.warning(f"[Phase A] {seg_id} too short ({t_end - t_start:.1f}s); skipping.")
            return None

        if not mp4_path.exists():
            logger.info(f"[Phase A] Downloading [{t_start:.1f}s - {t_end:.1f}s] ({t_end-t_start:.1f}s) for {seg_id}...")
            if is_direct_http:
                req = urllib.request.Request(str(mp4_url), method="HEAD", headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=25) as resp:
                    resolved_mp4 = resp.geturl()
                clip_dur = max(1.0, t_end - t_start)
                subprocess.run(
                    [
                        "ffmpeg", "-y",
                        "-reconnect", "1", "-reconnect_at_eof", "1", "-reconnect_streamed", "1",
                        "-ss", f"{t_start:.2f}",
                        "-i", resolved_mp4,
                        "-t", f"{clip_dur:.2f}",
                        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "24",
                        "-c:a", "aac",
                        str(mp4_path),
                    ],
                    check=True, capture_output=True, text=True, timeout=150,
                )
            else:
                subprocess.run(
                    [
                        ytdlp, "--js-runtimes", "node",
                        "-f", "18/best[height<=480][acodec!=none][vcodec!=none]/best[height<=480]",
                        "--download-sections", f"*{t_start:.2f}-{t_end:.2f}",
                        "-o", str(mp4_path),
                        url,
                    ],
                    check=True, capture_output=True, text=True, timeout=180,
                )

        if not wav_path.exists():
            subprocess.run(
                ["ffmpeg", "-y", "-i", str(mp4_path), "-vn", "-ac", "1", "-ar", "16000", "-sample_fmt", "s16", str(wav_path)],
                check=True, capture_output=True, timeout=90,
            )

        ref_path.write_text(ref_text, encoding="utf-8")
        dur_s = round(_wav_duration(wav_path), 2)
        tech_kws = extract_slide_vocab(ref_text)[:30]
        m = {
            "id": seg_id,
            "yt_id": yt_id,
            "source_url": str(mp4_url or url),
            "category": cat,
            "domain": cand["domain"],
            "t_start": t_start,
            "t_end": t_end,
            "duration_s": dur_s,
            "video_path": str(mp4_path),
            "wav_path": str(wav_path),
            "ref_path": str(ref_path),
            "ref_words": len(ref_text.split()),
            "ref_tech_keywords": tech_kws,
        }
        _save_json(meta_path, m)
        return m
    except Exception as exc:
        for partial in (mp4_path, wav_path):
            try:
                if partial.exists():
                    partial.unlink()
            except OSError:
                pass
        logger.warning(f"[Phase A] Failed {seg_id} ({yt_id or mp4_url}): {exc}")
        return None


def prepare_10_segments(
    out_dir: Path,
    target_per_cat: int,
    logger: logging.Logger,
    candidates: Optional[List[Dict[str, Any]]] = None,
    download_workers: int = 4,
    interleave: bool = True,
) -> Dict[str, Any]:
    logger.info("=" * 80)
    logger.info(f"PHASE A: PREPARING {target_per_cat * 2} EQUAL-LENGTH (~5.0 MIN) TECHNICAL SEGMENTS (workers={download_workers})")
    logger.info("=" * 80)

    ds_dir = out_dir / "segments"
    ds_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = out_dir / "phase_a_manifest.json"
    if manifest_path.exists():
        cached = json.loads(manifest_path.read_text(encoding="utf-8"))
        items = cached.get("segments", [])
        if len(items) >= target_per_cat * 2 and all(Path(s["wav_path"]).exists() and Path(s["video_path"]).exists() for s in items):
            updated_cached = False
            for s in items:
                ref_p = Path(s["ref_path"])
                if ref_p.exists() and re.search(r"&[a-zA-Z#0-9]+;", ref_p.read_text(encoding="utf-8", errors="ignore")):
                    vtt_p = _pick_best_vtt(list((ds_dir / s["id"]).glob("*.vtt")))
                    if vtt_p is not None:
                        cues = parse_vtt_cues(vtt_p)
                        clean_ref = " ".join(
                            txt for st, en, txt in cues
                            if st >= float(s["t_start"]) - 0.05 and en <= float(s["t_end"]) + 0.05
                        )
                        if clean_ref:
                            ref_p.write_text(clean_ref, encoding="utf-8")
                            s["ref_words"] = len(clean_ref.split())
                            s["ref_tech_keywords"] = extract_slide_vocab(clean_ref)[:30]
                            meta_p = ds_dir / s["id"] / f"{s['id']}_meta.json"
                            if meta_p.exists():
                                _save_json(meta_p, s)
                            updated_cached = True
                            logger.info(f"[Phase A] Cleaned HTML entities in cached ref for {s['id']} (ref_words={s['ref_words']})")
            if updated_cached:
                _save_json(manifest_path, cached)
            logger.info(f"[Phase A] Using cached manifest with {len(items)} segments.")
            return cached

    cand_list = candidates if candidates is not None else VIDEO_CANDIDATES
    ytdlp = str(YTDLP_BIN) if YTDLP_BIN.exists() else "yt-dlp"
    t0 = time.perf_counter()

    by_cat: Dict[str, List[Dict[str, Any]]] = {"with_slide": [], "no_slide": []}
    for c in cand_list:
        if c["category"] in by_cat:
            by_cat[c["category"]].append(c)

    cat_collected: Dict[str, List[Dict[str, Any]]] = {"with_slide": [], "no_slide": []}
    cursors = {"with_slide": 0, "no_slide": 0}
    total_target = target_per_cat * 2

    def _done_count() -> int:
        return len(cat_collected["with_slide"]) + len(cat_collected["no_slide"])

    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, download_workers)) as pool:
        while _done_count() < total_target:
            batch: List[Dict[str, Any]] = []
            # Fill parallel batch up to download_workers while respecting per-category caps
            rem_slide = target_per_cat - len(cat_collected["with_slide"])
            rem_noslide = target_per_cat - len(cat_collected["no_slide"])
            while len(batch) < max(1, download_workers) and (rem_slide > 0 or rem_noslide > 0):
                added = False
                if rem_slide > 0 and cursors["with_slide"] < len(by_cat["with_slide"]):
                    batch.append(by_cat["with_slide"][cursors["with_slide"]])
                    cursors["with_slide"] += 1
                    rem_slide -= 1
                    added = True
                if len(batch) < max(1, download_workers) and rem_noslide > 0 and cursors["no_slide"] < len(by_cat["no_slide"]):
                    batch.append(by_cat["no_slide"][cursors["no_slide"]])
                    cursors["no_slide"] += 1
                    rem_noslide -= 1
                    added = True
                if not added:
                    break
            if not batch:
                break

            futures = [pool.submit(_prepare_one_segment, c, ds_dir, ytdlp, logger) for c in batch]
            for fut in futures:
                m = fut.result()
                if m is None:
                    continue
                cat = m["category"]
                if len(cat_collected[cat]) < target_per_cat:
                    cat_collected[cat].append(m)
                    logger.info(
                        f"[Phase A] {_progress_bar(_done_count(), total_target)} Ready: {m['id']} "
                        f"({cat}, dur={m['duration_s']:.1f}s, ref_words={m['ref_words']}, tech_kws={len(m['ref_tech_keywords'])})"
                    )
            _save_json(
                manifest_path,
                {
                    "phase": "phase_a_manifest",
                    "status": "in_progress",
                    "segments": cat_collected["with_slide"] + cat_collected["no_slide"],
                },
            )

    if interleave:
        collected = []
        for i in range(max(len(cat_collected["with_slide"]), len(cat_collected["no_slide"]))):
            if i < len(cat_collected["with_slide"]):
                collected.append(cat_collected["with_slide"][i])
            if i < len(cat_collected["no_slide"]):
                collected.append(cat_collected["no_slide"][i])
    else:
        collected = cat_collected["with_slide"] + cat_collected["no_slide"]

    counts = {k: len(v) for k, v in cat_collected.items()}
    if counts["with_slide"] < target_per_cat or counts["no_slide"] < target_per_cat:
        raise RuntimeError(f"Insufficient prepared segments ({counts}); needed {target_per_cat} per category.")

    payload = {
        "phase": "phase_a_manifest",
        "elapsed_s": round(time.perf_counter() - t0, 2),
        "counts": counts,
        "segments": collected,
    }
    _save_json(manifest_path, payload)
    logger.info(f"[Phase A Done] Prepared {len(collected)} segments ({counts}) in {payload['elapsed_s']:.1f}s.")
    return payload


def run_phase_b_ocr(
    out_dir: Path,
    segments_meta: List[Dict[str, Any]],
    cpu_threads: int,
    logger: logging.Logger,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    logger.info("=" * 80)
    logger.info("PHASE B: VISUAL SEGMENTATION + 480p callmelucian OCR PRE-PASS")
    logger.info("=" * 80)
    t_phase = time.perf_counter()

    cache_path = out_dir / "phase_b_ocr_cache.json"
    prev_summary_path = out_dir / "phase_b_ocr.json"
    disk_cache: Dict[str, Any] = {}
    ocr_load_s = 0.0
    if cache_path.exists():
        disk_cache = json.loads(cache_path.read_text(encoding="utf-8"))
    if prev_summary_path.exists():
        ocr_load_s = float(json.loads(prev_summary_path.read_text(encoding="utf-8")).get("ocr_load_s") or 0.0)

    helper: Optional[CallmelucianOCRHelper] = None
    ocr_cache: Dict[str, Any] = {}
    summary_rows: List[Dict[str, Any]] = []
    n_total = len(segments_meta)

    for idx, meta in enumerate(segments_meta, start=1):
        sid = meta["id"]
        cached_entry = disk_cache.get(sid)
        if cached_entry and cached_entry.get("slides") and all(Path(s["keyframe_path"]).exists() for s in cached_entry["slides"]):
            slides = [
                VideoSlideSegment(
                    index=int(s["index"]),
                    start_time=float(s["start_time"]),
                    end_time=float(s["end_time"]),
                    keyframe_path=Path(s["keyframe_path"]),
                    keyframe_hash=str(s["keyframe_hash"]),
                )
                for s in cached_entry["slides"]
            ]
            ocr_results = [
                SlideOCRResult(
                    plain_text="",
                    hotwords=str(o.get("hotwords", "")),
                    vocab_terms=list(o.get("vocab_terms", [])),
                )
                for o in cached_entry["ocr_results"]
            ]
            seg_s = float(cached_entry["seg_s"])
            ocr_s = float(cached_entry["ocr_s"])
            unique = int(cached_entry["unique_slides"])
            reused = int(cached_entry["reused_slides"])
            ocr_cache[sid] = {
                "slides": slides,
                "ocr_results": ocr_results,
                "seg_s": seg_s,
                "ocr_s": ocr_s,
                "unique_slides": unique,
                "reused_slides": reused,
            }
            summary_rows.append(cached_entry["summary_row"])
            logger.info(
                f"[Phase B] {_progress_bar(idx, n_total)} CACHED {sid} ({meta['category']}) | "
                f"slides={len(slides)} (unique={unique}, reused={reused}) | ocr={ocr_s:.2f}s"
            )
            continue

        if helper is None:
            helper = CallmelucianOCRHelper(
                mode="fast_text",
                device="cpu",
                cpu_threads=cpu_threads,
                max_width=854,
                max_height=480,
            )
            ocr_load_s = helper.load()
            logger.info(f"[Phase B] Loaded PP-OCRv6 (480p) in {ocr_load_s:.2f}s.")

        vid_path = Path(meta["video_path"])
        kf_dir = out_dir / "keyframes" / sid

        slides, seg_s = segment_video_480p(vid_path, kf_dir, threshold=8.0, min_scene_len_sec=2.0, frame_skip=12)
        hashes = [s.keyframe_hash for s in slides]
        reuse_plan = plan_ocr_reuse(hashes, max_bits=4)
        reused = sum(1 for r in reuse_plan if r is not None)
        unique = len(slides) - reused

        t_ocr = time.perf_counter()
        ocr_results = helper.extract_slides_batch([s.keyframe_path for s in slides], reuse_hashes=hashes)
        ocr_s = round(time.perf_counter() - t_ocr, 3)

        ocr_cache[sid] = {
            "slides": slides,
            "ocr_results": ocr_results,
            "seg_s": seg_s,
            "ocr_s": ocr_s,
            "unique_slides": unique,
            "reused_slides": reused,
        }
        row = {
            "id": sid,
            "category": meta["category"],
            "seg_s": seg_s,
            "ocr_s": ocr_s,
            "total_slides": len(slides),
            "unique_slides": unique,
            "reused_slides": reused,
            "s_per_unique_slide": round(ocr_s / max(1, unique), 3),
            "sample_hotwords": ocr_results[0].hotwords if ocr_results else "",
            "rss_mb": current_rss_mb(),
        }
        summary_rows.append(row)
        disk_cache[sid] = {
            "seg_s": seg_s,
            "ocr_s": ocr_s,
            "unique_slides": unique,
            "reused_slides": reused,
            "summary_row": row,
            "slides": [
                {
                    "index": s.index,
                    "start_time": s.start_time,
                    "end_time": s.end_time,
                    "keyframe_path": str(s.keyframe_path),
                    "keyframe_hash": s.keyframe_hash,
                }
                for s in slides
            ],
            "ocr_results": [
                {"hotwords": o.hotwords, "vocab_terms": o.vocab_terms}
                for o in ocr_results
            ],
        }
        _save_json(out_dir / "phase_b_ocr.json", {"phase": "phase_b_ocr", "ocr_load_s": ocr_load_s, "results": summary_rows})
        _save_json(cache_path, disk_cache)
        logger.info(
            f"[Phase B] {_progress_bar(idx, n_total)} {sid} ({meta['category']}) | "
            f"seg={seg_s:.2f}s | slides={len(slides)} (unique={unique}, reused={reused}) | "
            f"ocr={ocr_s:.2f}s ({row['s_per_unique_slide']:.2f}s/slide)"
        )

    if helper is not None:
        del helper
        gc.collect()

    payload = {
        "phase": "phase_b_ocr",
        "elapsed_s": round(time.perf_counter() - t_phase, 2),
        "ocr_load_s": ocr_load_s,
        "results": summary_rows,
    }
    _save_json(out_dir / "phase_b_ocr.json", payload)
    logger.info(f"[Phase B Done] Saved phase_b_ocr.json ({payload['elapsed_s']:.1f}s).")
    return payload, ocr_cache


def _partition_words_by_slides(
    words: List[WordItem],
    slides: List[Any],
    ocr_results: List[SlideOCRResult],
    corrector: PhoneticOCRCorrector,
) -> Tuple[str, int, List[Dict[str, Any]]]:
    if not words or not slides:
        return " ".join(w.word for w in words), 0, []

    grouped: List[List[WordItem]] = [[] for _ in slides]
    for w in words:
        assigned = len(slides) - 1
        for s_i, seg in enumerate(slides):
            if w.start < seg.end_time or s_i == len(slides) - 1:
                assigned = s_i
                break
        grouped[assigned].append(w)

    patched_parts: List[str] = []
    patches_log: List[Dict[str, Any]] = []
    for seg_w, o_res in zip(grouped, ocr_results):
        if not seg_w:
            continue
        pt, ps = corrector.correct_words(seg_w, o_res.vocab_terms)
        patched_parts.append(pt)
        for p in ps:
            patches_log.append({
                "old": p.old_text,
                "new": p.new_text,
                "score": p.score,
                "phonetic": p.phonetic_match,
                "prob": round(p.word_prob, 3),
            })

    return " ".join(patched_parts), len(patches_log), patches_log


def _sort_report_rows(rows: List[Dict[str, Any]], seg_order: Dict[str, int]) -> List[Dict[str, Any]]:
    strat_rank = {"S4-tiny": 0, "S4-base": 1}
    return sorted(rows, key=lambda r: (strat_rank.get(r["strategy"], 9), seg_order.get(r["segment"], 9999)))


def _log_checkpoint(
    out_dir: Path,
    seg_idx: int,
    total_segs: int,
    rows: List[Dict[str, Any]],
    seg_order: Dict[str, int],
    strategies: Sequence[str],
    logger: logging.Logger,
) -> None:
    cp_dir = out_dir / "checkpoints"
    cp_dir.mkdir(parents=True, exist_ok=True)
    ordered = _sort_report_rows(rows, seg_order)
    summaries = compute_group_summaries(ordered, strategies=strategies)
    cp_md = format_report_md(
        ordered,
        seg_order=seg_order,
        strategies=strategies,
        title=f"Checkpoint {seg_idx}/{total_segs}: {' vs. '.join(strategies)} ({seg_idx} Equal-Length ~5m Videos)",
    )
    _save_json(
        cp_dir / f"checkpoint_{seg_idx:02d}.json",
        {"checkpoint_segments": seg_idx, "total_segments": total_segs, "summary": summaries, "results": ordered},
    )
    (cp_dir / f"checkpoint_{seg_idx:02d}.md").write_text(cp_md, encoding="utf-8")

    logger.info("-" * 80)
    logger.info(f"[CHECKPOINT {seg_idx}/{total_segs}] Saved checkpoints/checkpoint_{seg_idx:02d}.{{json,md}}:")
    for s in summaries:
        logger.info(
            f"  {s['strategy']:7s} | {s['group']:16s} | dur={s['total_dur_s']:6.1f}s | ASR={s['total_asr_s']:6.2f}s "
            f"(RTF={s['mean_rtf_asr']:.3f}) | OCR={s['total_ocr_s']:6.2f}s | 60m~={s['mean_est_60m_min']:5.2f}m | "
            f"WER={s['mean_wer_pct']:5.2f}% (raw={s['mean_raw_wer_pct']:5.2f}%, {s['mean_sub_pct']:.1f}/{s['mean_del_pct']:.1f}/{s['mean_ins_pct']:.1f}) | "
            f"TechKW={s['tech_kw_recall_pct']:6.2f}% ({s['kw_matched']}/{s['kw_total']}) | patches={s['total_patches']}"
        )
    logger.info("-" * 80)


def run_phase_c_s4(
    out_dir: Path,
    segments_meta: List[Dict[str, Any]],
    ocr_payload: Dict[str, Any],
    ocr_cache: Dict[str, Any],
    cpu_threads: int,
    logger: logging.Logger,
    strategies: Sequence[str] = ("S4-tiny", "S4-base"),
    checkpoint_every: int = 10,
) -> Dict[str, Any]:
    logger.info("=" * 80)
    logger.info(f"PHASE C: RUNNING {' & '.join(strategies)} ACROSS ALL {len(segments_meta)} SEGMENTS (checkpoint every {checkpoint_every})")
    logger.info("=" * 80)
    t_phase = time.perf_counter()

    whisper = CPUWhisperRunner(cpu_threads=cpu_threads)
    corrector = PhoneticOCRCorrector()
    ocr_load_s = float(ocr_payload["ocr_load_s"])

    model_map = {"S4-tiny": "tiny.en", "S4-base": "base.en"}
    configs = [(s, model_map[s]) for s in strategies]
    n_segs = len(segments_meta)
    total_jobs = n_segs * len(configs)
    seg_order = {m["id"]: idx for idx, m in enumerate(segments_meta)}

    tx_dir = out_dir / "transcripts"
    tx_dir.mkdir(parents=True, exist_ok=True)
    res_path = out_dir / "phase_c_results.json"

    done_map: Dict[Tuple[str, str], Dict[str, Any]] = {}
    if res_path.exists():
        prev = json.loads(res_path.read_text(encoding="utf-8"))
        for r in prev.get("results", []):
            key = (r["segment"], r["strategy"])
            if key[0] in seg_order and (tx_dir / f"{r['segment']}_{r['strategy']}.json").exists():
                done_map[key] = r

    rows: List[Dict[str, Any]] = []
    job_i = 0

    for seg_idx, meta in enumerate(segments_meta, start=1):
        sid = meta["id"]
        wav_path = Path(meta["wav_path"])
        ref_text = Path(meta["ref_path"]).read_text(encoding="utf-8")
        dur_s = float(meta["duration_s"])
        tech_kws = meta.get("ref_tech_keywords") or []

        oc = ocr_cache[sid]
        slides = oc["slides"]
        ocr_results = oc["ocr_results"]
        seg_s = float(oc["seg_s"])
        ocr_s = float(oc["ocr_s"])
        unique_slides = int(oc["unique_slides"])

        for strat_id, model_name in configs:
            job_i += 1
            if (sid, strat_id) in done_map:
                row = done_map[(sid, strat_id)]
                rows.append(row)
                logger.info(f"[Phase C] {_progress_bar(job_i, total_jobs)} CACHED {strat_id} on {sid} (WER={row['wer_pct']:.2f}%)")
                continue

            logger.info(f"[Phase C] {_progress_bar(job_i, total_jobs)} {strat_id} ({model_name}) on {sid} ({dur_s:.1f}s)...")
            raw_txt, words, asr_s, cold_asr_load_s = whisper.transcribe(model_name, wav_path)

            t_post = time.perf_counter()
            s4_txt, patch_cnt, patches_log = _partition_words_by_slides(words, slides, ocr_results, corrector)
            post_s = round(time.perf_counter() - t_post, 4)

            raw_metrics = compute_asr_metrics(ref_text, raw_txt, entities=tech_kws)
            s4_metrics = compute_asr_metrics(ref_text, s4_txt, entities=tech_kws)

            est = estimate_60min_runtime(
                audio_dur_s=dur_s,
                load_s=whisper.load_times.get(model_name, cold_asr_load_s) + ocr_load_s,
                asr_s=asr_s,
                post_s=post_s,
                seg_s=seg_s,
                ocr_s=ocr_s,
                unique_slides=unique_slides,
                slides_per_60min=40,
            )

            _save_json(
                tx_dir / f"{sid}_{strat_id}.json",
                {
                    "id": sid,
                    "strategy": strat_id,
                    "ref": ref_text,
                    "raw_asr": raw_txt,
                    "s4_hyp": s4_txt,
                    "patches": patches_log,
                },
            )

            row = {
                "segment": sid,
                "category": meta["category"],
                "domain": meta["domain"],
                "strategy": strat_id,
                "model": model_name,
                "dur_s": dur_s,
                "seg_s": seg_s,
                "ocr_s": ocr_s,
                "asr_s": asr_s,
                "post_s": post_s,
                "unique_slides": unique_slides,
                "reused_slides": oc["reused_slides"],
                "rtf_asr": est["rtf_asr"],
                "est_60m_min": est["est_60m_total_min"],
                "wer_pct": s4_metrics.wer_pct,
                "sub_pct": s4_metrics.sub_pct,
                "del_pct": s4_metrics.del_pct,
                "ins_pct": s4_metrics.ins_pct,
                "raw_wer_pct": raw_metrics.wer_pct,
                "wer_delta_pp": round(s4_metrics.wer_pct - raw_metrics.wer_pct, 2),
                "tech_kw_recall_pct": s4_metrics.entity_recall_pct,
                "kw_matched": s4_metrics.entities_matched,
                "kw_total": s4_metrics.entities_total,
                "raw_kw_recall_pct": raw_metrics.entity_recall_pct,
                "patches": patch_cnt,
                "ref_words": s4_metrics.ref_words,
                "rss_mb": current_rss_mb(),
            }
            rows.append(row)
            ordered_now = _sort_report_rows(rows, seg_order)
            _save_json(res_path, {"phase": "phase_c_results", "status": "in_progress", "results": ordered_now})
            logger.info(
                f"  -> {strat_id} | {sid} | ASR={asr_s:.2f}s (RTF={est['rtf_asr']:.3f}) | "
                f"60m~={est['est_60m_total_min']:.2f}m | WER={s4_metrics.wer_pct:.2f}% "
                f"(raw={raw_metrics.wer_pct:.2f}%, S={s4_metrics.sub_pct:.1f} D={s4_metrics.del_pct:.1f} I={s4_metrics.ins_pct:.1f}) | "
                f"TechKW={s4_metrics.entity_recall_pct}% ({s4_metrics.entities_matched}/{s4_metrics.entities_total}) | patches={patch_cnt}"
            )

        if checkpoint_every > 0 and (seg_idx % checkpoint_every == 0 or seg_idx == n_segs):
            _log_checkpoint(out_dir, seg_idx, n_segs, rows, seg_order, strategies, logger)

    ordered_final = _sort_report_rows(rows, seg_order)
    md_text = format_report_md(ordered_final, seg_order=seg_order, strategies=strategies)
    payload = {
        "phase": "phase_c_results",
        "elapsed_s": round(time.perf_counter() - t_phase, 2),
        "results": ordered_final,
        "summary": compute_group_summaries(ordered_final, strategies=strategies),
    }
    _save_json(res_path, payload)
    (out_dir / "report.md").write_text(md_text, encoding="utf-8")
    logger.info(f"[Phase C Done] Saved phase_c_results.json & report.md ({payload['elapsed_s']:.1f}s).")
    return payload


def _avg(vals: List[float]) -> float:
    return round(sum(vals) / max(1, len(vals)), 2)


def compute_group_summaries(
    rows: List[Dict[str, Any]],
    strategies: Sequence[str] = ("S4-tiny", "S4-base"),
) -> List[Dict[str, Any]]:
    groups: List[Dict[str, Any]] = []
    for strat in strategies:
        for grp_label, pred in (
            ("with_slide", lambda r: r["category"] == "with_slide"),
            ("no_slide", lambda r: r["category"] == "no_slide"),
            ("ALL", lambda r: True),
        ):
            sub = [r for r in rows if r["strategy"] == strat and pred(r)]
            if not sub:
                continue
            tot_dur = sum(r["dur_s"] for r in sub)
            tot_asr = sum(r["asr_s"] for r in sub)
            tot_ocr = sum(r["ocr_s"] for r in sub)
            tot_post = sum(r["post_s"] for r in sub)
            tot_kw_m = sum(r["kw_matched"] for r in sub)
            tot_kw_t = sum(r["kw_total"] for r in sub)
            groups.append({
                "strategy": strat,
                "model": sub[0]["model"],
                "group": f"{grp_label} ({len(sub)})",
                "n": len(sub),
                "total_dur_s": round(tot_dur, 1),
                "total_asr_s": round(tot_asr, 2),
                "total_ocr_s": round(tot_ocr, 2),
                "total_post_s": round(tot_post, 3),
                "mean_rtf_asr": round(tot_asr / max(1e-6, tot_dur), 3),
                "mean_est_60m_min": _avg([r["est_60m_min"] for r in sub]),
                "mean_wer_pct": _avg([r["wer_pct"] for r in sub]),
                "mean_raw_wer_pct": _avg([r["raw_wer_pct"] for r in sub]),
                "mean_sub_pct": _avg([r["sub_pct"] for r in sub]),
                "mean_del_pct": _avg([r["del_pct"] for r in sub]),
                "mean_ins_pct": _avg([r["ins_pct"] for r in sub]),
                "tech_kw_recall_pct": round(100.0 * tot_kw_m / max(1, tot_kw_t), 2),
                "kw_matched": tot_kw_m,
                "kw_total": tot_kw_t,
                "total_patches": sum(r["patches"] for r in sub),
            })
    return groups


def format_report_md(
    rows: List[Dict[str, Any]],
    seg_order: Optional[Dict[str, int]] = None,
    strategies: Sequence[str] = ("S4-tiny", "S4-base"),
    title: Optional[str] = None,
) -> str:
    ordered = _sort_report_rows(rows, seg_order) if seg_order is not None else rows
    summaries = compute_group_summaries(ordered, strategies=strategies)
    n_segs = len({r["segment"] for r in ordered})
    heading = title or f"{' vs. '.join(strategies)} Evaluation Across {n_segs} Equal-Length (~5m) Technical Videos"
    lines = [
        f"# {heading}",
        "",
        "## Aggregate Summary (`with_slide` vs `no_slide` vs `ALL`)",
        "| Strategy | Model | Group | Total Dur (s) | ASR (s) | OCR (s) | Post (s) | CPU ASR RTF | Est 60m (40 slides) | Mean WER (%) | Raw WER (%) | Sub/Del/Ins (%) | Tech KW Recall (%) | Patches |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|",
    ]
    for s in summaries:
        lines.append(
            f"| **{s['strategy']}** | `{s['model']}` | {s['group']} | {s['total_dur_s']:.1f} | "
            f"{s['total_asr_s']:.2f} | {s['total_ocr_s']:.2f} | {s['total_post_s']:.3f} | "
            f"{s['mean_rtf_asr']:.3f} | {s['mean_est_60m_min']:.2f}m | **{s['mean_wer_pct']:.2f}** | "
            f"{s['mean_raw_wer_pct']:.2f} | {s['mean_sub_pct']:.1f}/{s['mean_del_pct']:.1f}/{s['mean_ins_pct']:.1f} | "
            f"{s['tech_kw_recall_pct']}% ({s['kw_matched']}/{s['kw_total']}) | {s['total_patches']} |"
        )

    lines.extend([
        "",
        "## Per-Segment Breakdown",
        "| Segment | Category | Strategy | Model | Dur (s) | Seg (s) | OCR (s) | ASR (s) | Post (s) | CPU ASR RTF | Est 60m | WER (%) | Raw WER (%) | Sub/Del/Ins (%) | Tech KW Recall (%) | Patches |",
        "|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|",
    ])
    for r in ordered:
        lines.append(
            f"| `{r['segment']}` | {r['category']} | **{r['strategy']}** | `{r['model']}` | "
            f"{r['dur_s']:.1f} | {r['seg_s']:.2f} | {r['ocr_s']:.2f} | {r['asr_s']:.2f} | "
            f"{r['post_s']:.3f} | {r['rtf_asr']:.3f} | {r['est_60m_min']:.2f}m | **{r['wer_pct']:.2f}** | "
            f"{r['raw_wer_pct']:.2f} | {r['sub_pct']:.1f}/{r['del_pct']:.1f}/{r['ins_pct']:.1f} | "
            f"{r['tech_kw_recall_pct']}% ({r['kw_matched']}/{r['kw_total']}) | {r['patches']} |"
        )
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Multi-segment 5-min S4-tiny & S4-base technical video eval")
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR)
    parser.add_argument("--cpu-threads", type=int, default=4)
    parser.add_argument("--per-category", type=int, default=5, help="Segments per category (5 => 10 total, 20 => 40 total)")
    parser.add_argument("--candidates-json", type=Path, default=None, help="Optional JSON list of candidate videos")
    parser.add_argument("--download-workers", type=int, default=4)
    parser.add_argument("--checkpoint-every", type=int, default=10)
    parser.add_argument("--strategies", nargs="+", choices=["S4-tiny", "S4-base"], default=["S4-tiny", "S4-base"])
    parser.add_argument("--no-interleave", action="store_true", help="Keep category order instead of interleaving with_slide/no_slide")
    args = parser.parse_args()

    out_dir = args.out_dir.resolve()
    logger = setup_logger(out_dir)

    candidates = None
    if args.candidates_json is not None:
        candidates = json.loads(args.candidates_json.read_text(encoding="utf-8"))

    p_a = prepare_10_segments(
        out_dir,
        target_per_cat=args.per_category,
        logger=logger,
        candidates=candidates,
        download_workers=args.download_workers,
        interleave=not args.no_interleave,
    )
    segs = p_a["segments"]
    p_b, ocr_cache = run_phase_b_ocr(out_dir, segs, cpu_threads=args.cpu_threads, logger=logger)
    run_phase_c_s4(
        out_dir,
        segs,
        p_b,
        ocr_cache,
        cpu_threads=args.cpu_threads,
        logger=logger,
        strategies=args.strategies,
        checkpoint_every=args.checkpoint_every,
    )
    logger.info("=" * 80)
    logger.info(f"{len(segs)}-SEGMENT S4 EVALUATION COMPLETE. Outputs in: {out_dir}")
    logger.info("=" * 80)


if __name__ == "__main__":
    main()
