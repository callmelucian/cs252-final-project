import os
import shutil
from pathlib import Path
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import INDICES_DIR, KEYFRAMES_DIR, UPLOADS_DIR, get_db
from app.core.deps import get_current_user, require_admin
from app.core.hardware import EFFORT_LEVELS, EffortLevel, all_budgets, cpu_count, default_effort
from app.pipeline.ingestion.asr import default_asr_model
from app.models.db_models import UserModel, VideoModel
from app.services.access_service import filter_viewable_videos

router = APIRouter(prefix="/system", tags=["System"])


class EffortLevelInfo(BaseModel):
    level: EffortLevel
    label: str
    description: str
    cpu_share: float
    cpu_threads: Dict[str, int]  # total, asr, ocr, embed, video on this machine


class HardwareInfo(BaseModel):
    cpu_count: int
    default_effort: EffortLevel
    effort_levels: List[EffortLevelInfo]


@router.get(
    "/hardware",
    response_model=HardwareInfo,
    status_code=status.HTTP_200_OK,
    summary="Hardware Effort Levels",
    description=(
        "Admin-only: CPU threads available to the server and, for each hardware effort level an "
        "administrator can pick on upload/reprocess, how many threads an ingestion job may use per "
        "engine on this machine."
    ),
)
def get_hardware_info(_user: UserModel = Depends(require_admin)):
    return HardwareInfo(
        cpu_count=cpu_count(),
        default_effort=default_effort(),
        effort_levels=[
            EffortLevelInfo(
                level=b.level,
                label=EFFORT_LEVELS[b.level].label,
                description=EFFORT_LEVELS[b.level].description,
                cpu_share=EFFORT_LEVELS[b.level].cpu_share,
                cpu_threads=b.as_dict(),
            )
            for b in all_budgets()
        ],
    )


class PipelineStageInfo(BaseModel):
    stage: str  # segmenter, asr, ocr, figures, embedder, verifier
    label: str
    engine: str  # human-readable engine name
    real: bool  # False: lightweight mock engine (USE_REAL_*=0)
    detail: Optional[str] = None


class StorageInfo(BaseModel):
    videos: int
    used_bytes: int  # uploads + keyframes + indices
    quota_bytes: int
    disk_free_bytes: Optional[int] = None
    disk_total_bytes: Optional[int] = None


class AIProviderInfo(BaseModel):
    id: str  # gemini, claude, hf_local, none
    label: str
    available: bool
    model: Optional[str] = None
    unavailable_reason: Optional[str] = None


class SystemInfo(BaseModel):
    cpu_count: int
    default_effort: EffortLevel
    max_upload_bytes: int
    allowed_extensions: List[str]
    pipeline: List[PipelineStageInfo]
    storage: StorageInfo
    ai_providers: List[AIProviderInfo] = []


def _dir_size(root: Path) -> int:
    total = 0
    stack = [root]
    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as entries:
                for entry in entries:
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            stack.append(Path(entry.path))
                        elif entry.is_file(follow_symlinks=False):
                            total += entry.stat(follow_symlinks=False).st_size
                    except OSError:
                        continue
        except OSError:
            continue
    return total


def _stage(stage: str, label: str, obj, mock_names: tuple, engine: str, detail: Optional[str] = None):
    real = type(obj).__name__ not in mock_names
    return PipelineStageInfo(
        stage=stage, label=label, engine=engine if real else "Mock (demo data)", real=real,
        detail=detail if real else "Set USE_REAL_* = 1 on the server for real processing.",
    )


def pipeline_info() -> List[PipelineStageInfo]:
    """Which engine each stage of the running pipeline actually uses (read from the live instances)."""
    from app.pipeline.orchestrator import default_orchestrator as orch

    seg_engine = "FastFFmpeg + GridDiff" if type(orch.segmenter).__name__ == "FastVisualSegmenter" else "PySceneDetect"
    stages = [
        _stage("segmenter", "Slide segmentation", orch.segmenter, ("DefaultVisualSegmenter",), seg_engine,
               f"threshold {getattr(orch.segmenter, 'threshold', '?')}"),
        _stage("asr", "Speech recognition", orch.asr, ("DefaultASREngine",), "faster-whisper",
               f"model {getattr(orch.asr, '_model_size', os.getenv('ASR_MODEL') or default_asr_model())}, "
               f"device {getattr(orch.asr, '_device', os.getenv('ASR_DEVICE', 'cuda'))}"),
        _stage("ocr", "Slide text & formulas", orch.ocr, ("DefaultOCREngine",), "PP-StructureV3",
               f"formula model {os.getenv('OCR_FORMULA_MODEL', 'S')}, device {os.getenv('OCR_DEVICE', 'cuda')}"),
    ]
    figures = orch.figures
    fig_name = type(figures).__name__
    if fig_name == "ChartProcessorFigureDetector":
        base_real = type(figures.base).__name__ != "DefaultFigureDetector"
        stages.append(PipelineStageInfo(
            stage="figures", label="Figures & charts",
            engine="chart_processor" + (" + PP-StructureV3 layout" if base_real else " (+ mock base figures)"),
            real=True,
            detail=figures.describe(),
        ))
    else:
        stages.append(_stage("figures", "Figures & charts", figures, ("DefaultFigureDetector",), "PP-StructureV3 layout"))
    stages.append(_stage("embedder", "Embeddings", orch.embedder, ("DefaultDenseEmbedder",), "SigLIP 2",
                         getattr(orch.embedder, "model_name", None)))

    verifier = orch.verifier
    v_name = type(verifier).__name__
    if v_name == "FastVLMVerifier":
        if getattr(verifier, "sees_images", False):
            stages.append(PipelineStageInfo(
                stage="verifier", label="AI verification", engine="Gemini", real=True,
                detail=", ".join(getattr(verifier, "models", [])) or None,
            ))
        else:
            stages.append(PipelineStageInfo(
                stage="verifier", label="AI verification", engine="Local text check", real=True,
                detail="No GEMINI_API_KEY: a local text-overlap check verifies results.",
            ))
    else:
        stages.append(_stage("verifier", "AI verification", verifier, ("DefaultVLMVerifier",), v_name))
    return stages


def _ai_providers() -> List[AIProviderInfo]:
    from app.pipeline.orchestrator import default_orchestrator
    from app.pipeline.retrieval.providers import provider_options

    return [AIProviderInfo(**o) for o in provider_options(default_orchestrator.verifier)]


@router.get(
    "/info",
    response_model=SystemInfo,
    status_code=status.HTTP_200_OK,
    summary="Server Pipeline & Storage",
    description=(
        "What the server runs and holds: the engine behind each pipeline stage (real model or mock), "
        "upload limits, the default hardware effort level, and storage used by lectures."
    ),
)
def get_system_info(
    user: UserModel = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from app.services.video_service import ALLOWED_VIDEO_EXTENSIONS, max_upload_bytes, storage_quota_bytes

    used = sum(_dir_size(d) for d in (UPLOADS_DIR, KEYFRAMES_DIR, INDICES_DIR))
    try:
        disk = shutil.disk_usage(UPLOADS_DIR)
        free, total = disk.free, disk.total
    except OSError:
        free = total = None
    return SystemInfo(
        cpu_count=cpu_count(),
        default_effort=default_effort(),
        max_upload_bytes=max_upload_bytes(),
        allowed_extensions=list(ALLOWED_VIDEO_EXTENSIONS),
        pipeline=pipeline_info(),
        ai_providers=_ai_providers(),
        storage=StorageInfo(
            videos=filter_viewable_videos(db.query(VideoModel.id), user).count(),
            used_bytes=used,
            quota_bytes=storage_quota_bytes(),
            disk_free_bytes=free,
            disk_total_bytes=total,
        ),
    )
