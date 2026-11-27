from typing import Dict, List

from fastapi import APIRouter, status
from pydantic import BaseModel

from app.core.hardware import EFFORT_LEVELS, EffortLevel, all_budgets, cpu_count, default_effort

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
        "CPU threads available to the server and, for each hardware effort level a user can pick "
        "on upload/reprocess, how many threads an ingestion job may use per engine on this machine."
    ),
)
def get_hardware_info():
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
