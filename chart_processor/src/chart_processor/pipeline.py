"""Master pipeline orchestrator for Chart Processor."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import List, Dict, Any, Union, Optional
import cv2
import numpy as np
from PIL import Image

from chart_processor.config.settings import PipelineSettings
from chart_processor.core.memory import setup_vram_guardrail, clear_cuda_cache
from chart_processor.core.image_ops import to_bgr_array, annotate_detections
from chart_processor.modules.frame_curator.selector import FrameCurator
from chart_processor.modules.frame_curator.models.yolo_person import YOLOPersonDetector
from chart_processor.modules.detector import create_detector
from chart_processor.modules.extractor.crop_manager import CropManager
from chart_processor.modules.extractor.engines import QwenVLExtractor, SmolVLMExtractor, DePlotExtractor
from chart_processor.modules.schema_bridge.validator import build_segment_figure_record
from chart_processor.schemas.chart_data import SegmentFigureRecord

logger = logging.getLogger(__name__)


class ChartProcessingPipeline:
    """Master pipeline executing Modules 1 through 4 sequentially."""

    def __init__(self, settings: Optional[PipelineSettings] = None):
        self.settings = settings or PipelineSettings.load_from_yaml()

        import torch
        # Auto-fallback device to CPU if CUDA is requested but not available in current torch build
        if self.settings.hardware.device == "cuda" and not torch.cuda.is_available():
            logger.info("CUDA requested but not available in current torch build; defaulting to 'cpu'.")
            self.device = "cpu"
        else:
            self.device = self.settings.hardware.device

        # Enforce VRAM cap if CUDA is available
        self.vram_info = setup_vram_guardrail(
            device_id=0,
            fraction=self.settings.hardware.gpu_cap,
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

        # Initialize Module 3 (Extractor & Crop Manager)
        output_dir = self.settings.paths.get_resolved_output_dir()
        self.crop_manager = CropManager(
            max_pixels=self.settings.resolution.extraction_max_pixels,
            save_crops=self.settings.paths.save_crops,
            output_crops_dir=output_dir / "cropped_figures",
        )

        # Select extractor engine
        eng_name = self.settings.models.extractor_model.lower()
        if eng_name == "smol-vlm":
            self.extractor = SmolVLMExtractor(device=self.device)
        elif eng_name == "deplot":
            self.extractor = DePlotExtractor(device=self.device)
        else:
            self.extractor = QwenVLExtractor(
                device=self.device,
                quantization=self.settings.hardware.quantization,
            )

        self.output_dir = output_dir
        self.output_dir.mkdir(parents=True, exist_ok=True)
        (self.output_dir / "annotated_keyframes").mkdir(parents=True, exist_ok=True)

    def process_slide_frames(
        self,
        frames: List[np.ndarray],
        segment_id: str = "seg_001",
    ) -> Dict[str, Any]:
        """Process a sequence of frames for a slide segment.

        Returns:
            Dictionary containing curated keyframe metadata, detections, and SegmentFigureRecords.
        """
        # Step 1: Module 1 - Frame Curation
        clean_keyframe, curator_meta = self.curator.curate_keyframe(frames, segment_id=segment_id)

        # Step 2: Module 2 - Layout & Chart Detection
        layout_result = self.detector.detect_layout(clean_keyframe, slide_id=segment_id)

        # Early exit check: If no charts detected, skip heavy VLM
        if not layout_result.has_figure:
            logger.info(f"[{segment_id}] Early exit: No chart/diagram detected ({layout_result.processing_time_ms:.1f}ms).")
            return {
                "segment_id": segment_id,
                "has_figure": False,
                "curator": curator_meta,
                "figures": [],
                "processing_time_ms": layout_result.processing_time_ms,
            }

        # Step 3: Module 3 & 4 - Extraction & Bridge
        figure_records: List[SegmentFigureRecord] = []
        detection_annotations = []

        for idx, det in enumerate(layout_result.detections, start=1):
            fig_id = f"{segment_id}_fig_{idx:02d}"
            detection_annotations.append((det.bbox.as_tuple(), det.label, det.confidence))

            # Native-resolution crop bounded on CPU
            crop_img = self.crop_manager.extract_crop(
                clean_keyframe,
                det.bbox.as_tuple(),
                figure_id=fig_id,
            )

            # VLM Extraction
            chart_data = self.extractor.extract_chart_data(crop_img, figure_id=fig_id)

            # Module 4 Bridge
            record = build_segment_figure_record(fig_id, det, chart_data)
            figure_records.append(record)

        # Save annotated keyframe for user validation
        if self.settings.paths.save_crops:
            annotated = annotate_detections(clean_keyframe, detection_annotations)
            annot_path = self.output_dir / "annotated_keyframes" / f"{segment_id}_detected.png"
            cv2.imwrite(str(annot_path), annotated)

        clear_cuda_cache()

        return {
            "segment_id": segment_id,
            "has_figure": True,
            "curator": curator_meta,
            "detections_count": len(figure_records),
            "figures": [f.model_dump() for f in figure_records],
        }

    def process_image_file(self, image_path: Union[str, Path]) -> Dict[str, Any]:
        """Convenience method to process an individual slide image file."""
        bgr = to_bgr_array(str(image_path))
        stem = Path(image_path).stem
        result = self.process_slide_frames([bgr], segment_id=stem)

        # Save visual markdown report and chart_data.json
        self._save_results(result, stem)
        return result

    def _save_results(self, result: Dict[str, Any], stem: str):
        """Save chart_data.json and human-readable visual_report.md."""
        json_out = self.output_dir / "chart_data.json"
        with open(json_out, "w", encoding="utf-8") as f:
            json.dump(result, f, indent=2)

        # Generate Visual Report Markdown
        md_lines = [
            f"# Chart Processor Visual Report: `{stem}`",
            "",
            f"- **Has Figure:** {result.get('has_figure')}",
            f"- **Curation Strategy:** {result.get('curator', {}).get('strategy', 'N/A')}",
            "",
        ]

        if result.get("has_figure"):
            md_lines.extend([
                "## Annotated Detection Keyframe",
                f"![Annotated Detection](./annotated_keyframes/{stem}_detected.png)",
                "",
                "## Extracted Figures",
                "",
            ])
            for fig in result.get("figures", []):
                fig_id = fig.get("figure_id")
                md_lines.extend([
                    f"### Figure `{fig_id}` ({fig.get('figure_type')})",
                    f"![Cropped Figure](./cropped_figures/{fig_id}.png)",
                    "",
                    f"- **Title:** {fig.get('title')}",
                    f"- **Summary:** {fig.get('semantic_summary')}",
                    f"- **Searchable Text:** *\"{fig.get('searchable_text')}\"*",
                    "",
                ])
                vc = fig.get("visual_cues", {})
                if vc.get("color_palette"):
                    md_lines.append(f"- **Colors:** {', '.join(vc['color_palette'])}")
                if vc.get("shapes"):
                    md_lines.append(f"- **Shapes:** {', '.join(vc['shapes'])}")
                if vc.get("highlighted_element"):
                    md_lines.append(f"- **Highlighted:** {vc['highlighted_element']}")
                md_lines.append("")

        report_path = self.output_dir / "visual_report.md"
        with open(report_path, "w", encoding="utf-8") as f:
            f.write("\n".join(md_lines))
        logger.info(f"Saved visual report to {report_path}")
