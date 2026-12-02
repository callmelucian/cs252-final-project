"""Isolated debug output reporter for visual inspection and frame diagnostics."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np

from chart_processor.core.image_ops import annotate_detections


class DebugReporter:
    """Writes optional visual verification artifacts (yes/no frames, markdown, annotated keyframes).

    When `enabled=False`, all methods are fast no-ops so production throughput is unaffected.
    """

    def __init__(self, output_dir: Path, enabled: bool = False):
        self.output_dir = Path(output_dir)
        self.enabled = enabled

    def prepare_video_dirs(self, video_stem: str, tag: str = "run") -> Path:
        run_dir = self.output_dir / video_stem / tag
        if not self.enabled:
            return run_dir
        for sub in ("yes", "no"):
            d = run_dir / sub
            if d.exists():
                shutil.rmtree(d)
            d.mkdir(parents=True, exist_ok=True)
        return run_dir

    def save_video_frame(
        self,
        run_dir: Path,
        frame_bgr: np.ndarray,
        filename: str,
        is_positive: bool,
        detections: Optional[List[Tuple[Tuple[float, float, float, float], str, float]]] = None,
    ) -> None:
        if not self.enabled:
            return
        sub = "yes" if is_positive else "no"
        img_to_write = (
            annotate_detections(frame_bgr, detections)
            if (is_positive and detections)
            else frame_bgr
        )
        cv2.imwrite(str(run_dir / sub / filename), img_to_write)

    def write_video_reports(
        self,
        run_dir: Path,
        video_name: str,
        strategy: str,
        benchmark_lines: List[str],
        yes_entries: List[Tuple[str, int, str, float, str, str]],
        no_entries: List[Tuple[str, int, str, str]],
        verified_segments: List[Dict[str, Any]],
    ) -> None:
        if not self.enabled:
            return
        run_dir.mkdir(parents=True, exist_ok=True)

        yes_lines = [
            f"# Frames With Charts — `{video_name}` (`{strategy}`)",
            "",
            *benchmark_lines,
            f"- **Matched Frames (`yes`):** {len(yes_entries)}",
            f"- **Verified Output Segments:** {len(verified_segments)}",
            "",
            "| Frame File | Frame # | Timestamp | Source | Confidence | Detected Regions (x1,y1,x2,y2) |",
            "| :--- | ---: | :--- | :--- | ---: | :--- |",
        ]
        for fname, fnum, ts, conf, bboxes, src in yes_entries:
            yes_lines.append(f"| `{fname}` | {fnum} | {ts} | {src} | {conf:.2f} | `{bboxes}` |")
        (run_dir / "yes.md").write_text("\n".join(yes_lines) + "\n", encoding="utf-8")

        no_lines = [
            f"# Frames Without Charts — `{video_name}` (`{strategy}`)",
            "",
            *benchmark_lines,
            f"- **Matched Frames (`no`):** {len(no_entries)}",
            "",
            "| Frame File | Frame # | Timestamp | Source / Reason |",
            "| :--- | ---: | :--- | :--- |",
        ]
        for fname, fnum, ts, src in no_entries:
            no_lines.append(f"| `{fname}` | {fnum} | {ts} | {src} |")
        (run_dir / "no.md").write_text("\n".join(no_lines) + "\n", encoding="utf-8")

        (run_dir / "segments_debug.json").write_text(
            json.dumps(
                {
                    "video": video_name,
                    "strategy": strategy,
                    "segment_count": len(verified_segments),
                    "segments": verified_segments,
                },
                indent=2,
            ) + "\n",
            encoding="utf-8",
        )

    def save_annotated_keyframe(
        self,
        frame_bgr: np.ndarray,
        detection_annotations: List[Tuple[Tuple[float, float, float, float], str, float]],
        segment_id: str,
    ) -> None:
        if not self.enabled or not detection_annotations:
            return
        annot_dir = self.output_dir / "annotated_keyframes"
        annot_dir.mkdir(parents=True, exist_ok=True)
        annotated = annotate_detections(frame_bgr, detection_annotations)
        cv2.imwrite(str(annot_dir / f"{segment_id}_detected.png"), annotated)

    def save_image_visual_report(self, result: Dict[str, Any], stem: str) -> None:
        if not self.enabled:
            return
        self.output_dir.mkdir(parents=True, exist_ok=True)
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
        report_path.write_text("\n".join(md_lines), encoding="utf-8")
