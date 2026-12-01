"""Configuration loaders and settings models for Chart Processor."""

from __future__ import annotations

import os
from pathlib import Path
from typing import List, Optional
import yaml
from pydantic import BaseModel, Field


class HardwareConfig(BaseModel):
    gpu_cap: float = Field(default=0.70, ge=0.10, le=0.95)
    device: str = Field(default="cuda")
    quantization: str = Field(default="4bit")
    offload_curator_to_cpu: bool = Field(default=True)


class ModelsConfig(BaseModel):
    extractor_model: str = Field(default="qwen2-vl")
    detector_model: str = Field(default="yolo")
    person_detector: str = Field(default="yolov8n")


class SamplingConfig(BaseModel):
    sample_fps: float = Field(default=1.0, gt=0.0)
    curator_method: str = Field(default="auto")
    curator_window: int = Field(default=7, ge=1)


class ResolutionConfig(BaseModel):
    detection_max_size: int = Field(default=640, ge=320, le=1920)
    extraction_max_pixels: int = Field(default=589824, ge=65536)


class ThresholdsConfig(BaseModel):
    det_conf: float = Field(default=0.45, ge=0.0, le=1.0)
    det_iou: float = Field(default=0.45, ge=0.0, le=1.0)
    target_classes: List[str] = Field(default_factory=lambda: ["chart", "diagram", "table", "flowchart"])


PACKAGE_ROOT = Path(__file__).resolve().parents[3]


class PathsConfig(BaseModel):
    output_dir: str = Field(default="output")
    save_crops: bool = Field(default=True)
    log_level: str = Field(default="INFO")

    def get_resolved_output_dir(self) -> Path:
        """Resolve output_dir relative to chart_processor package root if not absolute."""
        out = Path(self.output_dir)
        if out.is_absolute():
            return out
        # Normalize relative path so it always resolves inside PACKAGE_ROOT
        if str(out).startswith("chart_processor"):
            parts = out.parts[1:]
            return PACKAGE_ROOT.joinpath(*parts) if parts else PACKAGE_ROOT
        return PACKAGE_ROOT / out


class PipelineSettings(BaseModel):
    """Master typed configuration for the chart processing pipeline."""
    hardware: HardwareConfig = Field(default_factory=HardwareConfig)
    models: ModelsConfig = Field(default_factory=ModelsConfig)
    sampling: SamplingConfig = Field(default_factory=SamplingConfig)
    resolution: ResolutionConfig = Field(default_factory=ResolutionConfig)
    thresholds: ThresholdsConfig = Field(default_factory=ThresholdsConfig)
    paths: PathsConfig = Field(default_factory=PathsConfig)

    @classmethod
    def load_from_yaml(cls, yaml_path: Optional[str | Path] = None) -> PipelineSettings:
        """Load settings from a YAML file with fallback to defaults."""
        if yaml_path is None:
            # Look for default.yaml in chart_processor/config/
            default_path = Path(__file__).resolve().parent.parent.parent.parent / "config" / "default.yaml"
            if default_path.exists():
                yaml_path = default_path

        if yaml_path and Path(yaml_path).exists():
            with open(yaml_path, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f) or {}
            return cls(**data)
        return cls()
