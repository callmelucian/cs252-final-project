from fastapi import APIRouter, status
from app.schemas.job import JobStatusResponse
from app.services.job_service import JobService

router = APIRouter(prefix="/jobs", tags=["Jobs"])

@router.get(
    "/{job_id}",
    response_model=JobStatusResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Job Status",
    description="Poll the execution status of background indexing or reprocessing pipelines.",
)
def get_job_status(job_id: str):
    return JobService.get_job_status(job_id=job_id)
