from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session
from app.core.database import get_db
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
def get_job_status(job_id: str, db: Session = Depends(get_db)):
    return JobService.get_job_status(db=db, job_id=job_id)
