"""Master pipeline orchestrator for Chart Processor."""

from __future__ import annotations

import json
import logging
import shutil
import time
from pathlib import Path
from typing import List, Dict, Any, Union, Optional, Tuple
import cv2
import numpy as np

from chart_processor.config.settings import PipelineSettings
from chart_processor.core.memory import setup_vram_guardrail, clear_cuda_cache
from chart_processor.core.image_ops import to_bgr_array
from chart_processor.debug import DebugReporter
from chart_processor.modules.frame_curator.selector import FrameCurator
from chart_processor.modules.frame_curator.models.yolo_person import YOLOPersonDetector
from chart_processor.modules.detector import create_detector
from chart_processor.modules.extractor.crop_manager import CropManager
from chart_processor.modules.extractor.engines import NativeOCRExtractor, create_extractor
from chart_processor.modules.extractor.segment_verifier import SigLIP2SegmentVerifier
from chart_processor.modules.schema_bridge.validator import build_segment_figure_record
from chart_processor.modules.video import (
    format_timestamp,
    is_frame_different,
    iter_sampled_video_frames,
    probe_video_metadata,
)
from chart_processor.schemas.chart_data import SegmentFigureRecord
from chart_processor.schemas.detection import SlideLayoutResult

logger = logging.getLogger(__name__)


class ChartProcessingPipeline:
    """Master pipeline executing Modules 1 through 4 sequentially."""

    def __init__(self, settings: Optional[PipelineSettings] = None):
        self.settings = settings or PipelineSettings.load_from_yaml()

        import torch
        if self.settings.hardware.device == "cuda" and not torch.cuda.is_available():
            logger.info("CUDA requested but not available in current torch build; defaulting to 'cpu'.")
            self.device = "cpu"
        elif self.settings.hardware.device == "auto":
            self.device = "cuda" if torch.cuda.is_available() else "cpu"
        else:
            self.device = self.settings.hardware.device

        # Enforce VRAM cap only when CUDA is actually selected
        self.vram_info = (
            setup_vram_guardrail(device_id=0, fraction=self.settings.hardware.gpu_cap)
            if self.device == "cuda"
            else {"cuda_available": False, "device": "cpu"}
        )

        # Initialize Module 1 (Curator)
        person_det = None
        if self.settings.models.person_detector != "none":
            person_det = YOLOPersonDetector(
                model_name=self.settings.models.person_detector,
                device="cpu" if self.settings.hardware.offload_curator_to_cpu else self.device,
            )
        self.curator = FrameCurator(
            method=self.settings.sampling.curator_method,
            person_detector=person_det,
            offload_to_cpu=self.settings.hardware.offload_curator_to_cpu,
        )

        # Initialize Module 2 (Detector)
        self.detector = create_detector(
            detector_model=self.settings.models.detector_model,
            device=self.device,
            conf_threshold=self.settings.thresholds.det_conf,
            target_classes=self.settings.thresholds.target_classes,
            max_detection_size=self.settings.resolution.detection_max_size,
        )

        # Initialize Module 3 (Crop Manager, Segment Verifier, & VLM Extractor)
        output_dir = self.settings.paths.get_resolved_output_dir()
        self.crop_manager = CropManager(
            max_pixels=self.settings.resolution.extraction_max_pixels,
            save_crops=(self.settings.paths.save_crops or self.settings.paths.debug),
            output_crops_dir=output_dir / "cropped_figures",
        )
        self.verifier: Optional[SigLIP2SegmentVerifier] = (
            SigLIP2SegmentVerifier(device=self.device)
            if self.settings.models.verify_segments
            else None
        )

        self.extractor = create_extractor(
            extractor_model=self.settings.models.extractor_model,
            device=self.device,
            quantization=self.settings.hardware.quantization,
        )

        self.output_dir = output_dir
        self.output_dir.mkdir(parents=True, exist_ok=True)

        # Separate Debug Module (writes visual reports / yes-no dumps only when enabled)
        debug_enabled = self.settings.paths.debug
        debug_dir = (
            self.settings.paths.get_resolved_debug_dir()
            if self.settings.paths.debug_dir is not None
            else self.output_dir
        )
        self.debug_reporter = DebugReporter(output_dir=debug_dir, enabled=debug_enabled)
        # Preserve legacy save_crops visual report behavior for single-image API callers
        self._image_debug_reporter = DebugReporter(
            output_dir=self.output_dir,
            enabled=(debug_enabled or self.settings.paths.save_crops),
        )

    def _sync_shared_clip(self) -> None:
        """Share TinyCLIP weights from TwoStageChartDetector with NativeOCRExtractor."""
        if isinstance(self.extractor, NativeOCRExtractor):
            clip_m = getattr(self.detector, "_clip_model", None)
            if clip_m is not None:
                self.extractor.share_clip_components(clip_m, getattr(self.detector, "_clip_proc", None))

    def process_slide_frames(
        self,
        frames: List[np.ndarray],
        segment_id: str = "seg_001",
    ) -> Dict[str, Any]:
        """Process a sequence of frames for a slide segment."""
        clean_keyframe, curator_meta = self.curator.curate_keyframe(frames, segment_id=segment_id)
        layout_result = self.detector.detect_layout(clean_keyframe, slide_id=segment_id)
        self._sync_shared_clip()

        if not layout_result.has_figure:
            logger.info(f"[{segment_id}] Early exit: No chart/diagram detected ({layout_result.processing_time_ms:.1f}ms).")
            return {
                "segment_id": segment_id,
                "has_figure": False,
                "curator": curator_meta,
                "figures": [],
                "processing_time_ms": layout_result.processing_time_ms,
            }

        figure_records: List[SegmentFigureRecord] = []
        detection_annotations = []

        for idx, det in enumerate(layout_result.detections, start=1):
            fig_id = f"{segment_id}_fig_{idx:02d}"

            crop_img = self.crop_manager.extract_crop(
                clean_keyframe,
                det.bbox.as_tuple(),
                figure_id=fig_id,
            )

            # Last-module semantic verifier: filter out false-positive non-charts
            if self.verifier is not None:
                is_chart, pred_lbl, chart_prob = self.verifier.verify_crop(crop_img)
                if not is_chart:
                    logger.info(
                        f"[{fig_id}] Filtered false positive by segment verifier: "
                        f"pred='{pred_lbl}' (chart_p={chart_prob:.2f})."
                    )
                    continue

            detection_annotations.append((det.bbox.as_tuple(), det.label, det.confidence))
            chart_data = self.extractor.extract_chart_data(crop_img, figure_id=fig_id)
            record = build_segment_figure_record(fig_id, det, chart_data)
            figure_records.append(record)

        if not figure_records:
            return {
                "segment_id": segment_id,
                "has_figure": False,
                "curator": curator_meta,
                "figures": [],
                "rejected_by_verifier": True,
            }

        self._image_debug_reporter.save_annotated_keyframe(
            clean_keyframe, detection_annotations, segment_id=segment_id
        )
        clear_cuda_cache()

        return {
            "segment_id": segment_id,
            "has_figure": True,
            "curator": curator_meta,
            "detections_count": len(figure_records),
            "figures": [f.model_dump() for f in figure_records],
        }

    def process_image_file(self, image_path: Union[str, Path]) -> Dict[str, Any]:
        """Process an individual slide image file."""
        bgr = to_bgr_array(str(image_path))
        stem = Path(image_path).stem
        result = self.process_slide_frames([bgr], segment_id=stem)

        json_out = self.output_dir / "chart_data.json"
        with open(json_out, "w", encoding="utf-8") as f:
            json.dump(result, f, indent=2)

        self._image_debug_reporter.save_image_visual_report(result, stem)
        return result

    def process_video_file(
        self,
        video_path: Union[str, Path],
        interval_sec: Optional[float] = None,
        scene_gate: bool = True,
        run_extractor: bool = False,
        prefer_ffmpeg: bool = True,
    ) -> Dict[str, Any]:
        """Process a video with FFmpeg interval sampling, scene-change gating, segment merging,
        and segment-level verification (outputting nothing for rejected false-positive segments).
        """
        vpath = Path(video_path)
        interval = interval_sec or self.settings.sampling.sample_interval_sec
        diff_mad = self.settings.sampling.scene_diff_mad
        diff_pixels = self.settings.sampling.scene_diff_pixels
        strategy = self.settings.models.detector_model

        if hasattr(self.detector, "_load_model"):
            self.detector._load_model()
        self._sync_shared_clip()
        if self.verifier is not None:
            self.verifier._load_model()

        _, _, fps, total_frames = probe_video_metadata(vpath)
        run_dir = self.debug_reporter.prepare_video_dirs(vpath.stem, tag=strategy)

        sampled_count = 0
        unique_eval_count = 0
        cached_copy_count = 0
        unique_detect_time = 0.0
        stage1_yolo_time = 0.0
        stage2_tinyclip_time = 0.0
        stage2_tinyclip_calls = 0
        verifier_time = 0.0
        verifier_calls = 0
        extractor_time = 0.0
        extractor_calls = 0
        rejected_segments_count = 0

        last_small_gray: Optional[np.ndarray] = None
        last_result: Optional[SlideLayoutResult] = None

        yes_entries: List[Tuple[str, int, str, float, str, str]] = []
        no_entries: List[Tuple[str, int, str, str]] = []
        verified_segments: List[Dict[str, Any]] = []

        # Track the currently active candidate segment so we can verify its representative
        # frame once it ends and either commit it or reject it cleanly.
        active_seg: Optional[Dict[str, Any]] = None

        def _finalize_segment(seg: Dict[str, Any]) -> None:
            nonlocal verifier_time, verifier_calls, extractor_time, extractor_calls, rejected_segments_count
            rep_bgr = seg["rep_frame"]
            rep_det = seg["rep_det"]
            crop_img = self.crop_manager.extract_crop(
                rep_bgr,
                rep_det.bbox.as_tuple(),
                figure_id=f"{vpath.stem}_{seg['start_frame_name']}",
            )

            is_chart = True
            pred_label = "chart"
            ver_prob = float(rep_det.confidence)

            if self.verifier is not None:
                t_v = time.perf_counter()
                is_chart, pred_label, ver_prob = self.verifier.verify_crop(crop_img)
                verifier_time += time.perf_counter() - t_v
                verifier_calls += 1

            if not is_chart:
                rejected_segments_count += 1
                for item in seg["items"]:
                    fname, fnum, ts_str, _, _, src_tag, raw_bgr, _ = item
                    no_entries.append((fname, fnum, ts_str, f"{src_tag} -> REJECTED({pred_label})"))
                    if self.debug_reporter.enabled:
                        # Remove previously saved yes/ frame and move to no/ without box
                        y_file = run_dir / "yes" / fname
                        if y_file.exists():
                            y_file.unlink()
                        self.debug_reporter.save_video_frame(
                            run_dir, raw_bgr, fname, is_positive=False
                        )
                return

            # Segment verified! Commit to yes_entries and optionally run Module 3 extraction
            for item in seg["items"]:
                fname, fnum, ts_str, conf, bboxes, src_tag, _, _ = item
                yes_entries.append((fname, fnum, ts_str, conf, bboxes, src_tag))

            seg_record: Dict[str, Any] = {
                "start_time": seg["start_time"],
                "end_time": seg["end_time"],
                "start_sec": round(seg["start_sec"], 3),
                "end_sec": round(seg["end_sec"], 3),
                "representative_frame": seg["rep_frame_name"],
                "frame_count": len(seg["items"]),
                "detector_confidence": round(float(rep_det.confidence), 3),
                "verifier_label": pred_label,
                "verifier_chart_prob": round(ver_prob, 3),
                "bbox": [
                    round(rep_det.bbox.x1, 4),
                    round(rep_det.bbox.y1, 4),
                    round(rep_det.bbox.x2, 4),
                    round(rep_det.bbox.y2, 4),
                ],
            }
            if run_extractor:
                fig_id = f"{vpath.stem}_seg_{len(verified_segments) + 1:03d}"
                t_ext = time.perf_counter()
                chart_data = self.extractor.extract_chart_data(crop_img, figure_id=fig_id)
                extractor_time += time.perf_counter() - t_ext
                extractor_calls += 1
                seg_record["figure"] = build_segment_figure_record(
                    fig_id, rep_det, chart_data
                ).model_dump()

            verified_segments.append(seg_record)

        t_wall_start = time.perf_counter()
        t_cpu_start = time.process_time()

        for frame_num_1, ts_sec, frame in iter_sampled_video_frames(
            vpath, interval_sec=interval, prefer_ffmpeg=prefer_ffmpeg
        ):
            ts_str = format_timestamp(ts_sec)
            frame_filename = f"frame_{frame_num_1:06d}.jpg"

            if scene_gate:
                changed, small_gray, _, _ = is_frame_different(
                    frame, last_small_gray, diff_mad=diff_mad, diff_pixels=diff_pixels
                )
            else:
                changed, small_gray = True, None

            if changed or last_result is None:
                t0 = time.perf_counter()
                result = self.detector.detect_layout(frame, slide_id=f"frame_{frame_num_1:06d}")
                unique_detect_time += time.perf_counter() - t0
                if hasattr(self.detector, "last_stage1_ms"):
                    stage1_yolo_time += getattr(self.detector, "last_stage1_ms", 0.0) / 1000.0
                if hasattr(self.detector, "last_stage2_ms") and getattr(self.detector, "last_stage2_ms", 0.0) > 0.0:
                    stage2_tinyclip_time += getattr(self.detector, "last_stage2_ms", 0.0) / 1000.0
                    stage2_tinyclip_calls += 1
                unique_eval_count += 1
                last_small_gray = small_gray
                last_result = result
                source_tag = "INFER"
            else:
                result = last_result
                cached_copy_count += 1
                source_tag = "CACHED"

            detections = result.detections
            if result.has_figure and detections:
                top_det = max(detections, key=lambda d: d.confidence)
                top_conf = float(top_det.confidence)
                bbox_summary = "; ".join(
                    f"{d.label}[{d.bbox.x1:.2f},{d.bbox.y1:.2f},{d.bbox.x2:.2f},{d.bbox.y2:.2f}]"
                    for d in detections
                )
                det_tuples = [(d.bbox.as_tuple(), d.label, d.confidence) for d in detections]

                if self.debug_reporter.enabled:
                    self.debug_reporter.save_video_frame(
                        run_dir, frame, frame_filename, is_positive=True, detections=det_tuples
                    )

                item_tuple = (
                    frame_filename,
                    frame_num_1,
                    ts_str,
                    top_conf,
                    bbox_summary,
                    source_tag,
                    frame if self.debug_reporter.enabled else None,
                    det_tuples,
                )
                if active_seg is None:
                    active_seg = {
                        "start_time": ts_str,
                        "end_time": ts_str,
                        "start_sec": ts_sec,
                        "end_sec": ts_sec,
                        "start_frame_name": frame_filename,
                        "rep_frame_name": frame_filename,
                        "rep_frame": frame.copy(),
                        "rep_det": top_det,
                        "items": [item_tuple],
                    }
                else:
                    active_seg["end_time"] = ts_str
                    active_seg["end_sec"] = ts_sec
                    if top_conf > float(active_seg["rep_det"].confidence):
                        active_seg["rep_frame_name"] = frame_filename
                        active_seg["rep_frame"] = frame.copy()
                        active_seg["rep_det"] = top_det
                    active_seg["items"].append(item_tuple)
            else:
                if active_seg is not None:
                    _finalize_segment(active_seg)
                    active_seg = None
                no_entries.append((frame_filename, frame_num_1, ts_str, source_tag))
                if self.debug_reporter.enabled:
                    self.debug_reporter.save_video_frame(
                        run_dir, frame, frame_filename, is_positive=False
                    )

            sampled_count += 1

        if active_seg is not None:
            _finalize_segment(active_seg)

        wall_total = time.perf_counter() - t_wall_start
        cpu_total = time.process_time() - t_cpu_start
        unique_fps = (unique_eval_count / unique_detect_time) if unique_detect_time > 0 else 0.0
        avg_unique_ms = (unique_detect_time * 1000.0 / unique_eval_count) if unique_eval_count > 0 else 0.0
        yolo_ms = (stage1_yolo_time * 1000.0 / unique_eval_count) if unique_eval_count > 0 else 0.0
        yolo_fps = (unique_eval_count / stage1_yolo_time) if stage1_yolo_time > 0 else 0.0
        tinyclip_ms = (stage2_tinyclip_time * 1000.0 / stage2_tinyclip_calls) if stage2_tinyclip_calls > 0 else 0.0
        tinyclip_fps = (stage2_tinyclip_calls / stage2_tinyclip_time) if stage2_tinyclip_time > 0 else 0.0
        verifier_ms = (verifier_time * 1000.0 / verifier_calls) if verifier_calls > 0 else 0.0
        verifier_fps = (verifier_calls / verifier_time) if verifier_time > 0 else 0.0
        extractor_ms = (extractor_time * 1000.0 / extractor_calls) if extractor_calls > 0 else 0.0
        extractor_fps = (extractor_calls / extractor_time) if extractor_time > 0 else 0.0
        effective_wall_fps = (sampled_count / wall_total) if wall_total > 0 else 0.0
        cache_rate = (100.0 * cached_copy_count / sampled_count) if sampled_count > 0 else 0.0

        benchmark_lines = [
            f"- **Strategy:** `{strategy}` | **Extractor:** `{self.settings.models.extractor_model}` | **Device:** `{self.device}` | **Segment Verifier:** `{'SigLIP-2' if self.verifier else 'OFF'}`",
            f"- **Sampling:** interval={interval:.2f}s (FFmpeg={'ON' if prefer_ffmpeg else 'OFF'}) | **Total Sampled:** {sampled_count} (out of ~{total_frames} frames @ {fps:.2f} FPS)",
            f"- **Scene-Change Gate:** {'ON' if scene_gate else 'OFF'} (`diff_mad={diff_mad}`, `diff_pixels={diff_pixels}`) -> **{unique_eval_count} different frames evaluated**, **{cached_copy_count} unchanged copied ({cache_rate:.1f}% cache hit)**",
            f"- **Model 1 (Stage 1 YOLO Proposal):** `{yolo_ms:.1f} ms/frame` (**{yolo_fps:.2f} FPS**, `{stage1_yolo_time:.2f}s` across {unique_eval_count} frames)",
            f"- **Model 2 (Stage 2 TinyCLIP Classifier):** `{tinyclip_ms:.1f} ms/call` (**{tinyclip_fps:.2f} FPS**, `{stage2_tinyclip_time:.2f}s` across {stage2_tinyclip_calls} calls)",
            f"- **Combined Different-Frame Detector:** `{avg_unique_ms:.1f} ms/frame` (**{unique_fps:.2f} FPS**)",
            f"- **Model 3 (Last-Module SigLIP-2 Segment Verifier):** `{verifier_ms:.1f} ms/segment` (**{verifier_fps:.2f} FPS**, `{verifier_time:.2f}s` across {verifier_calls} segments -> **{len(verified_segments)} verified**, **{rejected_segments_count} false-positive segments dropped**)",
            f"- **Extractor (`{self.settings.models.extractor_model}`):** `{extractor_ms:.1f} ms/segment` (**{extractor_fps:.2f} FPS**, `{extractor_time:.2f}s` across {extractor_calls} segments)",
            f"- **End-to-End Stream Benchmark:** `{wall_total:.2f}s` wall | `{cpu_total:.2f}s` CPU | **{effective_wall_fps:.2f} FPS** across {sampled_count} sampled frames",
        ]

        if self.debug_reporter.enabled:
            self.debug_reporter.write_video_reports(
                run_dir=run_dir,
                video_name=vpath.name,
                strategy=strategy,
                benchmark_lines=benchmark_lines,
                yes_entries=yes_entries,
                no_entries=no_entries,
                verified_segments=verified_segments,
            )

        summary = {
            "video": vpath.name,
            "device": self.device,
            "strategy": strategy,
            "extractor_model": self.settings.models.extractor_model,
            "interval_sec": interval,
            "sampled_frames": sampled_count,
            "unique_frames_evaluated": unique_eval_count,
            "cached_frames": cached_copy_count,
            "cache_hit_pct": round(cache_rate, 2),
            "stage1_yolo_ms_per_frame": round(yolo_ms, 2),
            "stage1_yolo_fps": round(yolo_fps, 2),
            "stage1_yolo_time_sec": round(stage1_yolo_time, 2),
            "stage2_tinyclip_ms_per_call": round(tinyclip_ms, 2),
            "stage2_tinyclip_fps": round(tinyclip_fps, 2),
            "stage2_tinyclip_calls": stage2_tinyclip_calls,
            "stage2_tinyclip_time_sec": round(stage2_tinyclip_time, 2),
            "unique_detect_ms_per_frame": round(avg_unique_ms, 2),
            "unique_detect_fps": round(unique_fps, 2),
            "verifier_calls": verifier_calls,
            "verifier_ms_per_segment": round(verifier_ms, 2),
            "verifier_fps": round(verifier_fps, 2),
            "verifier_time_sec": round(verifier_time, 2),
            "extractor_calls": extractor_calls,
            "extractor_ms_per_segment": round(extractor_ms, 2),
            "extractor_fps": round(extractor_fps, 2),
            "extractor_time_sec": round(extractor_time, 2),
            "rejected_segments": rejected_segments_count,
            "verified_segments_count": len(verified_segments),
            "yes_frames": len(yes_entries),
            "no_frames": len(no_entries),
            "wall_time_sec": round(wall_total, 2),
            "cpu_time_sec": round(cpu_total, 2),
            "effective_stream_fps": round(effective_wall_fps, 2),
            "segments": verified_segments,
        }

        video_out_dir = self.output_dir / vpath.stem
        video_out_dir.mkdir(parents=True, exist_ok=True)
        out_json = video_out_dir / "segments.json"
        out_json.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        return summary
