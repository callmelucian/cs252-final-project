"""
Phase-by-phase CPU ASR + 480p OCR-assist benchmark runner.

Runs strategies in requested order: S2, S1, S3, S4, S5
  - S2: tiny.en (CPU int8, no OCR)
  - S1: base.en (CPU int8, no OCR)
  - S3: tiny.en / base.en + 480p OCR hotwords
  - S4: tiny.en / base.en + 480p OCR phonetic post-correction
  - S5: tiny.en / base.en + 480p OCR hotwords + phonetic post-correction

Logs progress, ETA, runtime, accuracy (WER + S/D/I + Entity Recall), and saves
incremental JSON + Markdown results after EVERY phase under output/asr_benchmark/.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# Ensure repo root is importable when invoked as a script
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from asr_benchmark.asr_pipeline import (
    CPUWhisperRunner,
    PhoneticOCRCorrector,
    WordItem,
    compute_asr_metrics,
    current_rss_mb,
    estimate_60min_runtime,
    segment_video_480p,
)
from asr_benchmark.ocr_helper import CallmelucianOCRHelper, SlideOCRResult, plan_ocr_reuse
from asr_benchmark.prepare_datasets import DEFAULT_OUT_DIR, prepare_all

sys.stdout.reconfigure(line_buffering=True)


def setup_logger(out_dir: Path) -> logging.Logger:
    out_dir.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("asr_benchmark")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()

    fmt = logging.Formatter("[%(asctime)s] %(message)s", datefmt="%H:%M:%S")
    sh = logging.StreamHandler(sys.stdout)
    sh.setFormatter(fmt)
    fh = logging.FileHandler(out_dir / "benchmark.log", mode="a", encoding="utf-8")
    fh.setFormatter(fmt)
    logger.addHandler(sh)
    logger.addHandler(fh)
    return logger


def save_phase(out_dir: Path, stem: str, payload: Dict[str, Any], md_text: Optional[str] = None) -> None:
    (out_dir / f"{stem}.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    if md_text is not None:
        (out_dir / f"{stem}.md").write_text(md_text, encoding="utf-8")


def _progress_bar(done: int, total: int, width: int = 20) -> str:
    if total <= 0:
        return "[?]"
    filled = int(round(width * done / total))
    return "[" + "#" * filled + "-" * (width - filled) + f"] {done}/{total} ({100.0 * done / total:5.1f}%)"


# ---------------------------------------------------------------------------
# Phase 0: Environment Verification
# ---------------------------------------------------------------------------
def run_phase_0(out_dir: Path, cpu_threads: int, logger: logging.Logger) -> Dict[str, Any]:
    logger.info("=" * 80)
    logger.info("PHASE 0: ENVIRONMENT & HARDWARE VERIFICATION")
    logger.info("=" * 80)
    t0 = time.perf_counter()

    import ctranslate2
    import faster_whisper
    import jiwer
    import paddleocr
    import rapidfuzz
    import scenedetect

    payload = {
        "phase": "phase_0_env",
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "python_version": sys.version.split()[0],
        "cpu_cores_total": os.cpu_count(),
        "cpu_threads_budget": cpu_threads,
        "rss_mb_start": current_rss_mb(),
        "packages": {
            "faster_whisper": getattr(faster_whisper, "__version__", "installed"),
            "ctranslate2": getattr(ctranslate2, "__version__", "installed"),
            "paddleocr": getattr(paddleocr, "__version__", "installed"),
            "jiwer": getattr(jiwer, "__version__", "installed"),
            "rapidfuzz": getattr(rapidfuzz, "__version__", "installed"),
            "scenedetect": getattr(scenedetect, "__version__", "installed"),
        },
        "elapsed_s": round(time.perf_counter() - t0, 3),
    }
    save_phase(out_dir, "phase_0_env", payload)
    logger.info(
        f"[Phase 0 Done] Python {payload['python_version']} | CPU cores={payload['cpu_cores_total']} "
        f"(budget={cpu_threads} threads) | RSS={payload['rss_mb_start']} MB"
    )
    return payload


# ---------------------------------------------------------------------------
# Phase 2: Tier 1 Pure-Audio Baseline (S2: tiny.en, S1: base.en)
# ---------------------------------------------------------------------------
def run_phase_2_tier1(
    out_dir: Path,
    datasets: Dict[str, Any],
    whisper: CPUWhisperRunner,
    logger: logging.Logger,
) -> Dict[str, Any]:
    logger.info("=" * 80)
    logger.info("PHASE 2: TIER 1 PURE-AUDIO CPU BASELINE (S2: tiny.en, S1: base.en)")
    logger.info("=" * 80)
    t_phase = time.perf_counter()

    tier1_keys = [k for k in ("acl6060", "tedlium") if k in datasets]
    configs = [("S2", "tiny.en"), ("S1", "base.en")]
    total_jobs = len(tier1_keys) * len(configs)
    job_idx = 0
    rows: List[Dict[str, Any]] = []

    for ds_key in tier1_keys:
        ds = datasets[ds_key]
        wav_path = Path(ds["wav_path"])
        ref_text = Path(ds["ref_path"]).read_text(encoding="utf-8")
        dur_s = float(ds["duration_s"])

        for strat_id, model_name in configs:
            job_idx += 1
            logger.info(f"[Phase 2] {_progress_bar(job_idx, total_jobs)} Running {strat_id} ({model_name}) on {ds_key} ({dur_s:.1f}s)...")
            hyp_text, words, infer_s, load_s = whisper.transcribe(model_name, wav_path)
            metrics = compute_asr_metrics(ref_text, hyp_text)
            est = estimate_60min_runtime(
                audio_dur_s=dur_s,
                load_s=whisper.load_times.get(model_name, load_s),
                asr_s=infer_s,
            )

            # Save raw transcript artifact
            tx_path = out_dir / "transcripts" / f"tier1_{ds_key}_{strat_id}_{model_name}.txt"
            tx_path.parent.mkdir(parents=True, exist_ok=True)
            tx_path.write_text(hyp_text, encoding="utf-8")

            row = {
                "dataset": ds_key,
                "strategy": strat_id,
                "model": model_name,
                "audio_dur_s": dur_s,
                "cold_load_s": load_s,
                "asr_infer_s": infer_s,
                "rtf": est["rtf_asr"],
                "est_60m_min": est["est_60m_total_min"],
                "wer_pct": metrics.wer_pct,
                "sub_pct": metrics.sub_pct,
                "del_pct": metrics.del_pct,
                "ins_pct": metrics.ins_pct,
                "ref_words": metrics.ref_words,
                "hyp_words": metrics.hyp_words,
                "word_tokens": len(words),
                "rss_mb": current_rss_mb(),
            }
            rows.append(row)
            save_phase(out_dir, "phase_2_tier1", {"phase": "phase_2_tier1", "status": "in_progress", "results": rows})
            logger.info(
                f"  -> {strat_id} ({model_name}) | time={infer_s:.2f}s (load={load_s:.2f}s) | "
                f"RTF={est['rtf_asr']:.3f} | 60m~={est['est_60m_total_min']:.2f}m | "
                f"WER={metrics.wer_pct:.2f}% (S={metrics.sub_pct:.1f} D={metrics.del_pct:.1f} I={metrics.ins_pct:.1f})"
            )

    md_lines = [
        "# Phase 2: Tier 1 Pure-Audio CPU Baseline (S2 & S1)",
        "",
        "| Dataset | Strategy | Model | Dur (s) | Load (s) | ASR Time (s) | CPU RTF | Est 60m (min) | WER (%) | Sub (%) | Del (%) | Ins (%) |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in rows:
        md_lines.append(
            f"| {r['dataset']} | {r['strategy']} | `{r['model']}` | {r['audio_dur_s']:.1f} | "
            f"{r['cold_load_s']:.2f} | {r['asr_infer_s']:.2f} | {r['rtf']:.3f} | {r['est_60m_min']:.2f} | "
            f"{r['wer_pct']:.2f} | {r['sub_pct']:.2f} | {r['del_pct']:.2f} | {r['ins_pct']:.2f} |"
        )
    md_text = "\n".join(md_lines) + "\n"

    payload = {
        "phase": "phase_2_tier1",
        "elapsed_s": round(time.perf_counter() - t_phase, 2),
        "results": rows,
    }
    save_phase(out_dir, "phase_2_tier1", payload, md_text)
    logger.info(f"[Phase 2 Saved] phase_2_tier1.json & phase_2_tier1.md ({payload['elapsed_s']:.1f}s)")
    return payload


# ---------------------------------------------------------------------------
# Phase 3: Tier 2A 480p OCR Pre-Pass (callmelucian fast_text vs structure)
# ---------------------------------------------------------------------------
def run_phase_3_ocr(
    out_dir: Path,
    datasets: Dict[str, Any],
    cpu_threads: int,
    logger: logging.Logger,
    run_structure_check: bool = True,
) -> Tuple[Dict[str, Any], Dict[str, List[SlideOCRResult]]]:
    logger.info("=" * 80)
    logger.info("PHASE 3: TIER 2A 480p OCR PRE-PASS (callmelucian Helper)")
    logger.info("=" * 80)
    t_phase = time.perf_counter()

    ds = datasets["slideasr_bench"]
    items = ds["items"]
    slides = [Path(it["slide_path"]) for it in items]

    modes = ["fast_text", "structure"] if run_structure_check else ["fast_text"]
    ocr_cache: Dict[str, List[SlideOCRResult]] = {}
    summary_rows: List[Dict[str, Any]] = []

    for mode in modes:
        helper = CallmelucianOCRHelper(
            mode=mode,
            device="cpu",
            cpu_threads=cpu_threads,
            max_width=854,
            max_height=480,
        )
        load_s = helper.load()
        logger.info(f"[Phase 3] OCR mode='{mode}' loaded in {load_s:.2f}s (480p max downscale).")

        def _on_slide(done: int, total: int, res: SlideOCRResult) -> None:
            logger.info(
                f"  [{mode}] {_progress_bar(done, total)} {res.orig_shape}->{res.resized_shape} | "
                f"{res.elapsed_s:.2f}s | hotwords={res.hotwords[:60]}..."
            )

        t_inf = time.perf_counter()
        results = helper.extract_slides_batch(slides, progress_cb=_on_slide)
        ocr_s = round(time.perf_counter() - t_inf, 3)
        ocr_cache[mode] = results

        per_slide = ocr_s / max(1, len(results))
        # Check entity coverage directly inside OCR output (upper bound of visual glossary recall)
        all_hits = 0
        all_ents = 0
        for item, res in zip(items, results):
            ocr_low = res.combined_text.lower()
            for ent in item.get("entity_list", []):
                all_ents += 1
                if ent.lower() in ocr_low:
                    all_hits += 1

        row = {
            "ocr_mode": mode,
            "slides_count": len(results),
            "cold_load_s": load_s,
            "ocr_infer_s": ocr_s,
            "s_per_slide_480p": round(per_slide, 3),
            "est_40slides_s": round(per_slide * 40, 1),
            "est_40slides_min": round(per_slide * 40 / 60.0, 2),
            "entity_present_in_ocr_pct": round(100.0 * all_hits / max(1, all_ents), 2),
            "rss_mb": current_rss_mb(),
            "per_slide": [
                {
                    "uniq_id": it["uniq_id"],
                    "elapsed_s": r.elapsed_s,
                    "orig_shape": list(r.orig_shape),
                    "resized_shape": list(r.resized_shape),
                    "hotwords": r.hotwords,
                    "formulas_count": len(r.formulas),
                    "plain_text": r.plain_text,
                }
                for it, r in zip(items, results)
            ],
        }
        summary_rows.append(row)
        logger.info(
            f"  -> OCR mode='{mode}' summary: {ocr_s:.2f}s for {len(results)} slides "
            f"({per_slide:.2f}s/slide @ 480p, 40 slides~={row['est_40slides_min']:.2f}m, "
            f"entities found in OCR={row['entity_present_in_ocr_pct']:.1f}%)"
        )

    md_lines = [
        "# Phase 3: Tier 2A 480p OCR Pre-Pass (callmelucian Helper)",
        "",
        "| OCR Mode | Slides | Load (s) | Infer Total (s) | s/Slide @480p | Est 40 Slides (min) | Entities in OCR (%) | RSS (MB) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in summary_rows:
        md_lines.append(
            f"| `{r['ocr_mode']}` | {r['slides_count']} | {r['cold_load_s']:.2f} | {r['ocr_infer_s']:.2f} | "
            f"{r['s_per_slide_480p']:.2f} | {r['est_40slides_min']:.2f} | {r['entity_present_in_ocr_pct']:.1f} | {r['rss_mb']:.1f} |"
        )
    payload = {
        "phase": "phase_3_ocr_prepass",
        "elapsed_s": round(time.perf_counter() - t_phase, 2),
        "results": summary_rows,
    }
    save_phase(out_dir, "phase_3_ocr_prepass", payload, "\n".join(md_lines) + "\n")
    logger.info(f"[Phase 3 Saved] phase_3_ocr_prepass.json & phase_3_ocr_prepass.md")
    return payload, ocr_cache


# ---------------------------------------------------------------------------
# Phase 4: Tier 2A Strategy Matrix (S2, S1, S3, S4, S5 on SlideASR-Bench)
# ---------------------------------------------------------------------------
def run_phase_4_tier2a(
    out_dir: Path,
    datasets: Dict[str, Any],
    ocr_phase_payload: Dict[str, Any],
    ocr_results: List[SlideOCRResult],
    whisper: CPUWhisperRunner,
    logger: logging.Logger,
    ocr_mode_used: str = "fast_text",
) -> Dict[str, Any]:
    logger.info("=" * 80)
    logger.info("PHASE 4: TIER 2A STRATEGY MATRIX (S2, S1, S3, S4, S5 on SlideASR-Bench)")
    logger.info("=" * 80)
    t_phase = time.perf_counter()

    ds = datasets["slideasr_bench"]
    items = ds["items"]
    total_dur_s = float(ds["duration_s"])
    corrector = PhoneticOCRCorrector()

    ocr_meta = next(r for r in ocr_phase_payload["results"] if r["ocr_mode"] == ocr_mode_used)
    ocr_load_s = float(ocr_meta["cold_load_s"])
    ocr_infer_s = float(ocr_meta["ocr_infer_s"])

    # Exact requested order: S2, S1, S3, S4, S5
    # Test S3/S4/S5 on both tiny.en (upgrading S2) and base.en (upgrading S1)
    strategy_plan = [
        ("S2", "tiny.en", False, False, "tiny.en baseline (no OCR)"),
        ("S1", "base.en", False, False, "base.en baseline (no OCR)"),
        ("S3-tiny", "tiny.en", True, False, "tiny.en + 480p OCR hotwords"),
        ("S3-base", "base.en", True, False, "base.en + 480p OCR hotwords"),
        ("S4-tiny", "tiny.en", False, True, "tiny.en + 480p OCR phonetic post-correct"),
        ("S4-base", "base.en", False, True, "base.en + 480p OCR phonetic post-correct"),
        ("S5-tiny", "tiny.en", True, True, "tiny.en + OCR hotwords + phonetic post-correct"),
        ("S5-base", "base.en", True, True, "base.en + OCR hotwords + phonetic post-correct"),
    ]

    # Cache raw ASR outputs per (model, use_hotwords) so S4 reuses S2/S1 raw ASR cleanly
    asr_cache: Dict[Tuple[str, bool], Dict[str, Any]] = {}
    rows: List[Dict[str, Any]] = []
    n_clips = len(items)

    for s_idx, (strat_id, model_name, use_hw, use_post, desc) in enumerate(strategy_plan, start=1):
        logger.info(f"[Phase 4] Strategy [{s_idx}/{len(strategy_plan)}] {strat_id}: {desc}")
        cache_key = (model_name, use_hw)

        if cache_key not in asr_cache:
            clip_outputs: List[Tuple[str, List[WordItem], float]] = []
            asr_total_s = 0.0
            cold_asr_load_s = 0.0
            for c_idx, (it, ocr_res) in enumerate(zip(items, ocr_results), start=1):
                hw = ocr_res.hotwords if (use_hw and ocr_res.hotwords) else None
                txt, words, inf_s, ld_s = whisper.transcribe(
                    model_name, Path(it["wav_path"]), hotwords=hw
                )
                asr_total_s += inf_s
                cold_asr_load_s = max(cold_asr_load_s, ld_s)
                clip_outputs.append((txt, words, inf_s))
                logger.info(
                    f"  [{strat_id}] {_progress_bar(c_idx, n_clips)} {it['uniq_id']} "
                    f"asr={inf_s:.2f}s (hw={'yes' if hw else 'no'})"
                )
            asr_cache[cache_key] = {
                "clip_outputs": clip_outputs,
                "asr_total_s": round(asr_total_s, 4),
                "cold_load_s": whisper.load_times.get(model_name, cold_asr_load_s),
            }

        cached = asr_cache[cache_key]
        asr_s = float(cached["asr_total_s"])
        asr_load_s = float(cached["cold_load_s"])

        t_post0 = time.perf_counter()
        ref_all: List[str] = []
        hyp_all: List[str] = []
        all_entities: List[str] = []
        total_patches = 0
        per_clip_records: List[Dict[str, Any]] = []

        for it, ocr_res, (raw_txt, words, inf_s) in zip(items, ocr_results, cached["clip_outputs"]):
            patches_log: List[Dict[str, Any]] = []
            if use_post:
                final_txt, patches = corrector.correct_words(words, ocr_res.vocab_terms)
                total_patches += len(patches)
                patches_log = [
                    {"old": p.old_text, "new": p.new_text, "score": p.score, "phonetic": p.phonetic_match, "prob": p.word_prob}
                    for p in patches
                ]
            else:
                final_txt = raw_txt

            ref_all.append(it["text"])
            hyp_all.append(final_txt)
            all_entities.extend(it.get("entity_list") or [])
            per_clip_records.append({
                "uniq_id": it["uniq_id"],
                "ref": it["text"],
                "raw_asr": raw_txt,
                "final_hyp": final_txt,
                "patches": patches_log,
            })

        post_s = round(time.perf_counter() - t_post0, 4) if use_post else 0.0
        metrics = compute_asr_metrics(" ".join(ref_all), " ".join(hyp_all), entities=all_entities)

        uses_ocr = use_hw or use_post
        est = estimate_60min_runtime(
            audio_dur_s=total_dur_s,
            load_s=asr_load_s + (ocr_load_s if uses_ocr else 0.0),
            asr_s=asr_s,
            post_s=post_s,
            ocr_s=ocr_infer_s if uses_ocr else 0.0,
            unique_slides=len(items) if uses_ocr else 0,
            slides_per_60min=40,
        )

        # Save detailed per-strategy transcripts + patches
        detail_path = out_dir / "transcripts" / f"tier2a_{strat_id}.json"
        detail_path.parent.mkdir(parents=True, exist_ok=True)
        detail_path.write_text(json.dumps(per_clip_records, indent=2), encoding="utf-8")

        row = {
            "strategy": strat_id,
            "model": model_name,
            "ocr_mode": ocr_mode_used if uses_ocr else "none",
            "use_hotwords": use_hw,
            "use_post_correct": use_post,
            "audio_dur_s": total_dur_s,
            "asr_infer_s": asr_s,
            "ocr_infer_s": ocr_infer_s if uses_ocr else 0.0,
            "post_s": post_s,
            "rtf_asr": est["rtf_asr"],
            "est_60m_min_40slides": est["est_60m_total_min"],
            "est_60m_min_range_30_50": est["est_60m_total_min_range_30_50slides"],
            "wer_pct": metrics.wer_pct,
            "sub_pct": metrics.sub_pct,
            "del_pct": metrics.del_pct,
            "ins_pct": metrics.ins_pct,
            "entity_recall_pct": metrics.entity_recall_pct,
            "entities_matched": metrics.entities_matched,
            "entities_total": metrics.entities_total,
            "patches_applied": total_patches,
            "rss_mb": current_rss_mb(),
        }
        rows.append(row)
        save_phase(out_dir, "phase_4_tier2a", {"phase": "phase_4_tier2a", "status": "in_progress", "ocr_mode": ocr_mode_used, "results": rows})
        logger.info(
            f"  -> {strat_id} | ASR={asr_s:.2f}s (RTF={est['rtf_asr']:.3f}) | "
            f"60m~={est['est_60m_total_min']:.2f}m | WER={metrics.wer_pct:.2f}% "
            f"(S={metrics.sub_pct:.1f} D={metrics.del_pct:.1f} I={metrics.ins_pct:.1f}) | "
            f"EntityRecall={metrics.entity_recall_pct}% ({metrics.entities_matched}/{metrics.entities_total}) | "
            f"patches={total_patches}"
        )

    md_lines = [
        f"# Phase 4: Tier 2A Strategy Matrix (`SlideASR-Bench`, 10 EN clips = {total_dur_s:.1f}s, OCR=`{ocr_mode_used}` @ 480p)",
        "",
        "| Strategy | Model | OCR Assist | ASR (s) | OCR (s) | Post (s) | CPU ASR RTF | Est 60m (40 slides) | WER (%) | Sub/Del/Ins (%) | Entity Recall (%) | Patches |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---|---:|---:|",
    ]
    for r in rows:
        assist = "hotwords+post" if (r["use_hotwords"] and r["use_post_correct"]) else ("hotwords" if r["use_hotwords"] else ("post-correct" if r["use_post_correct"] else "none"))
        md_lines.append(
            f"| **{r['strategy']}** | `{r['model']}` | {assist} | {r['asr_infer_s']:.2f} | "
            f"{r['ocr_infer_s']:.2f} | {r['post_s']:.3f} | {r['rtf_asr']:.3f} | "
            f"{r['est_60m_min_40slides']:.2f}m | {r['wer_pct']:.2f} | "
            f"{r['sub_pct']:.1f}/{r['del_pct']:.1f}/{r['ins_pct']:.1f} | "
            f"{r['entity_recall_pct']}% ({r['entities_matched']}/{r['entities_total']}) | {r['patches_applied']} |"
        )
    payload = {
        "phase": "phase_4_tier2a",
        "elapsed_s": round(time.perf_counter() - t_phase, 2),
        "ocr_mode": ocr_mode_used,
        "results": rows,
    }
    save_phase(out_dir, "phase_4_tier2a", payload, "\n".join(md_lines) + "\n")
    logger.info(f"[Phase 4 Saved] phase_4_tier2a.json & phase_4_tier2a.md")
    return payload


# ---------------------------------------------------------------------------
# Phase 5: Tier 2B/2C End-to-End Video Pipeline (if lecture_video available)
# ---------------------------------------------------------------------------
def run_phase_5_video(
    out_dir: Path,
    datasets: Dict[str, Any],
    whisper: CPUWhisperRunner,
    cpu_threads: int,
    logger: logging.Logger,
) -> Optional[Dict[str, Any]]:
    if "lecture_video" not in datasets:
        logger.info("[Phase 5] No lecture_video slice in datasets; skipping video E2E phase.")
        return None

    logger.info("=" * 80)
    logger.info("PHASE 5: END-TO-END LECTURE VIDEO PIPELINE (Segmenter -> 480p OCR -> S2,S1,S3,S4,S5)")
    logger.info("=" * 80)
    t_phase = time.perf_counter()

    ds = datasets["lecture_video"]
    video_path = Path(ds["video_path"])
    wav_path = Path(ds["wav_path"])
    ref_text = Path(ds["ref_path"]).read_text(encoding="utf-8")
    dur_s = float(ds["duration_s"])

    kf_dir = out_dir / "keyframes_phase5"
    logger.info(f"[Phase 5] Running PySceneDetect segmentation @ 480p on {video_path.name} ({dur_s:.1f}s)...")
    segments, seg_s = segment_video_480p(video_path, kf_dir)
    logger.info(f"  -> Extracted {len(segments)} slide segments in {seg_s:.2f}s.")

    helper = CallmelucianOCRHelper(mode="fast_text", device="cpu", cpu_threads=cpu_threads, max_width=854, max_height=480)
    ocr_load_s = helper.load()
    hashes = [s.keyframe_hash for s in segments]
    reuse_plan = plan_ocr_reuse(hashes)
    reused_count = sum(1 for x in reuse_plan if x is not None)
    unique_count = len(segments) - reused_count

    t_ocr = time.perf_counter()
    ocr_results = helper.extract_slides_batch(
        [s.keyframe_path for s in segments],
        reuse_hashes=hashes,
        progress_cb=lambda d, tot, res: logger.info(
            f"  [Video OCR] {_progress_bar(d, tot)} "
            + ("REUSED" if res.reused_from is not None else f"{res.elapsed_s:.2f}s")
        ),
    )
    ocr_s = round(time.perf_counter() - t_ocr, 3)

    # Extract slide glossary words present in reference to compute technical-term recall
    slide_vocab_all: List[str] = []
    for r in ocr_results:
        for term in r.vocab_terms:
            if term not in slide_vocab_all:
                slide_vocab_all.append(term)

    corrector = PhoneticOCRCorrector()
    strategy_plan = [
        ("S2", "tiny.en", False, False),
        ("S1", "base.en", False, False),
        ("S3-tiny", "tiny.en", True, False),
        ("S3-base", "base.en", True, False),
        ("S4-tiny", "tiny.en", False, True),
        ("S4-base", "base.en", False, True),
        ("S5-tiny", "tiny.en", True, True),
        ("S5-base", "base.en", True, True),
    ]

    rows: List[Dict[str, Any]] = []
    raw_cache: Dict[Tuple[str, bool], Tuple[str, List[WordItem], float]] = {}

    for idx, (strat_id, model_name, use_hw, use_post) in enumerate(strategy_plan, start=1):
        logger.info(f"[Phase 5] {_progress_bar(idx, len(strategy_plan))} Running {strat_id} ({model_name})...")
        ck = (model_name, use_hw)
        if ck not in raw_cache:
            if not use_hw:
                raw_txt, words, asr_s, ld_s = whisper.transcribe(model_name, wav_path)
            else:
                # Per-slide float32 numpy slice (keeps Silero VAD active and avoids repeated file decode)
                import wave
                import numpy as np
                with wave.open(str(wav_path), "rb") as wf:
                    raw_pcm = wf.readframes(wf.getnframes())
                audio_f32 = np.frombuffer(raw_pcm, dtype=np.int16).astype(np.float32) / 32768.0

                t_asr0 = time.perf_counter()
                all_words: List[WordItem] = []
                txt_parts: List[str] = []
                for seg, o_res in zip(segments, ocr_results):
                    if seg.end_time - seg.start_time < 0.4:
                        continue
                    s_idx = max(0, int(round(seg.start_time * 16000)))
                    e_idx = min(len(audio_f32), int(round(seg.end_time * 16000)))
                    if e_idx - s_idx < 3200:
                        continue
                    t_seg, w_seg, _, _ = whisper.transcribe(
                        model_name,
                        audio_f32[s_idx:e_idx],
                        hotwords=o_res.hotwords or None,
                        time_offset_s=seg.start_time,
                    )
                    if t_seg:
                        txt_parts.append(t_seg)
                    all_words.extend(w_seg)
                asr_s = round(time.perf_counter() - t_asr0, 4)
                raw_txt, words = " ".join(txt_parts), all_words
            raw_cache[ck] = (raw_txt, words, asr_s)

        raw_txt, words, asr_s = raw_cache[ck]
        t_post0 = time.perf_counter()
        if use_post and words:
            # Partition every word into exactly one slide segment so no word is dropped or duplicated
            grouped_words: List[List[WordItem]] = [[] for _ in segments]
            for w in words:
                assigned = len(segments) - 1
                for s_i, seg in enumerate(segments):
                    if w.start < seg.end_time or s_i == len(segments) - 1:
                        assigned = s_i
                        break
                grouped_words[assigned].append(w)

            patched_parts: List[str] = []
            patch_count = 0
            for seg_w, o_res in zip(grouped_words, ocr_results):
                if seg_w:
                    pt, ps = corrector.correct_words(seg_w, o_res.vocab_terms)
                    patched_parts.append(pt)
                    patch_count += len(ps)
            final_txt = " ".join(patched_parts) if patched_parts else raw_txt
            post_s = round(time.perf_counter() - t_post0, 4)
        else:
            final_txt = raw_txt
            patch_count = 0
            post_s = 0.0

        metrics = compute_asr_metrics(ref_text, final_txt, entities=slide_vocab_all)
        uses_ocr = use_hw or use_post
        est = estimate_60min_runtime(
            audio_dur_s=dur_s,
            load_s=whisper.load_times.get(model_name, 0.0) + (ocr_load_s if uses_ocr else 0.0),
            asr_s=asr_s,
            post_s=post_s,
            seg_s=seg_s,
            ocr_s=ocr_s if uses_ocr else 0.0,
            unique_slides=unique_count if uses_ocr else 0,
            slides_per_60min=40,
        )
        row = {
            "strategy": strat_id,
            "model": model_name,
            "dur_s": dur_s,
            "seg_s": seg_s,
            "ocr_s": ocr_s if uses_ocr else 0.0,
            "asr_s": asr_s,
            "post_s": post_s,
            "unique_slides": unique_count,
            "reused_slides": reused_count,
            "est_60m_min": est["est_60m_total_min"],
            "wer_pct": metrics.wer_pct,
            "sub_pct": metrics.sub_pct,
            "del_pct": metrics.del_pct,
            "ins_pct": metrics.ins_pct,
            "slide_keyword_recall_pct": metrics.entity_recall_pct,
            "patches": patch_count,
        }
        rows.append(row)
        save_phase(out_dir, "phase_4_tier2a", {"phase": "phase_4_tier2a", "status": "in_progress", "ocr_mode": ocr_mode_used, "results": rows})
        logger.info(
            f"  -> {strat_id} | seg={seg_s:.2f}s ocr={row['ocr_s']:.2f}s asr={asr_s:.2f}s | "
            f"60m~={est['est_60m_total_min']:.2f}m | WER={metrics.wer_pct:.2f}% | "
            f"SlideKWRecall={metrics.entity_recall_pct}%"
        )

    md_lines = [
        f"# Phase 5: Real Lecture Video E2E (`{ds['source']}`, {dur_s:.1f}s, {len(segments)} slides / {unique_count} unique)",
        "",
        "| Strategy | Model | Seg (s) | OCR (s) | ASR (s) | Est 60m (40 slides) | WER (%) | Slide KW Recall (%) | Patches |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in rows:
        md_lines.append(
            f"| **{r['strategy']}** | `{r['model']}` | {r['seg_s']:.2f} | {r['ocr_s']:.2f} | "
            f"{r['asr_s']:.2f} | {r['est_60m_min']:.2f}m | {r['wer_pct']:.2f} | {r['slide_keyword_recall_pct']}% | {r['patches']} |"
        )
    payload = {
        "phase": "phase_5_video_e2e",
        "elapsed_s": round(time.perf_counter() - t_phase, 2),
        "source": ds["source"],
        "results": rows,
    }
    save_phase(out_dir, "phase_5_video_e2e", payload, "\n".join(md_lines) + "\n")
    logger.info("[Phase 5 Saved] phase_5_video_e2e.json & phase_5_video_e2e.md")
    return payload


# ---------------------------------------------------------------------------
# Final Ranking Summary (Accuracy 0.55 + Speed 0.45, no Memory weight)
# ---------------------------------------------------------------------------
def build_final_summary(out_dir: Path, p2: Dict[str, Any], p3: Dict[str, Any], p4: Dict[str, Any], p5: Optional[Dict[str, Any]]) -> None:
    rows = p4["results"]
    wers = [r["wer_pct"] for r in rows]
    times = [r["est_60m_min_40slides"] for r in rows]
    min_wer, max_wer = min(wers), max(wers)
    min_t, max_t = min(times), max(times)

    scored_rows = []
    for r in rows:
        # Normalize accuracy (combination of 100-WER & Entity Recall) and speed (inverse 60m time)
        acc_wer = 1.0 - ((r["wer_pct"] - min_wer) / max(1e-6, max_wer - min_wer)) if max_wer > min_wer else 1.0
        ent_pct = (r["entity_recall_pct"] or 0.0) / 100.0
        acc_score = 0.6 * acc_wer + 0.4 * ent_pct
        speed_score = 1.0 - ((r["est_60m_min_40slides"] - min_t) / max(1e-6, max_t - min_t)) if max_t > min_t else 1.0
        weighted = round(0.55 * acc_score + 0.45 * speed_score, 4)
        scored_rows.append({**r, "weighted_score": weighted})

    scored_rows.sort(key=lambda x: x["weighted_score"], reverse=True)
    md = [
        "# CPU ASR + 480p OCR-Assist Benchmark Summary",
        "",
        "Weighted Score: `0.55 * Accuracy (WER + Entity Recall) + 0.45 * Speed (60m Runtime)` (Memory weight omitted per CPU config).",
        "",
        "## Ranked Tier 2A Strategies (`SlideASR-Bench`)",
        "| Rank | Strategy | Model | WER (%) | Entity Recall (%) | CPU ASR RTF | Est 60m (40 slides) | Score |",
        "|---:|---|---|---:|---:|---:|---:|---:|",
    ]
    for rank, r in enumerate(scored_rows, start=1):
        md.append(
            f"| {rank} | **{r['strategy']}** | `{r['model']}` | {r['wer_pct']:.2f} | "
            f"{r['entity_recall_pct']}% | {r['rtf_asr']:.3f} | {r['est_60m_min_40slides']:.2f}m | **{r['weighted_score']:.4f}** |"
        )

    payload = {
        "ranked_tier2a": scored_rows,
        "tier1": p2["results"],
        "ocr_prepass": p3["results"],
        "video_e2e": p5["results"] if p5 else None,
    }
    save_phase(out_dir, "final_summary", payload, "\n".join(md) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="CPU ASR + 480p OCR benchmark runner")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--cpu-threads", type=int, default=4, help="Fixed CPU thread budget for Whisper & PaddleOCR")
    parser.add_argument("--skip-structure-ocr", action="store_true", help="Skip PPStructureV3 comparison in Phase 3")
    parser.add_argument("--skip-video", action="store_true", help="Skip Phase 5 real lecture video download/E2E")
    args = parser.parse_args()

    out_dir = args.out_dir.resolve()
    logger = setup_logger(out_dir)

    run_phase_0(out_dir, args.cpu_threads, logger)
    p1 = prepare_all(out_dir=out_dir, include_video=not args.skip_video)
    datasets = p1["datasets"]

    whisper = CPUWhisperRunner(cpu_threads=args.cpu_threads)
    p2 = run_phase_2_tier1(out_dir, datasets, whisper, logger)
    p3, ocr_cache = run_phase_3_ocr(out_dir, datasets, args.cpu_threads, logger, run_structure_check=not args.skip_structure_ocr)
    p4 = run_phase_4_tier2a(out_dir, datasets, p3, ocr_cache["fast_text"], whisper, logger, ocr_mode_used="fast_text")
    p5 = None if args.skip_video else run_phase_5_video(out_dir, datasets, whisper, args.cpu_threads, logger)

    build_final_summary(out_dir, p2, p3, p4, p5)
    logger.info("=" * 80)
    logger.info(f"ALL PHASES COMPLETED. Results saved under: {out_dir}")
    logger.info("=" * 80)


if __name__ == "__main__":
    main()
