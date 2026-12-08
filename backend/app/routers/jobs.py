import asyncio
import os
import time

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.core.database import SessionLocal, get_db
from app.core.deps import get_current_user, resolve_session_user
from app.core.security import SESSION_COOKIE_NAME
from app.models.db_models import UserModel
from app.schemas.common import TERMINAL_JOB_STATUSES
from app.schemas.job import JobStatusResponse
from app.services.job_service import JobService

router = APIRouter(prefix="/jobs", tags=["Jobs"])

# How often the event stream re-reads the job, and how often it sends a keep-alive
# comment when nothing changed (keeps proxies from closing an idle connection).
SSE_POLL_S = float(os.getenv("JOB_EVENTS_POLL_S", "0.5"))
SSE_HEARTBEAT_S = float(os.getenv("JOB_EVENTS_HEARTBEAT_S", "15"))


@router.get(
    "/{job_id}",
    response_model=JobStatusResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Job Status",
    description="Poll the execution status of a background ingestion (indexing) job.",
)
def get_job_status(
    job_id: str,
    user: UserModel = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return JobService.get_job_status(db=db, job_id=job_id, user=user)


def _snapshot(job_id: str, raw_token: Optional[str]) -> JobStatusResponse:
    # A short session per read: the stream can stay open for the whole ingestion,
    # and resolves the user cookie per poll so logout/disable takes effect mid-stream.
    db = SessionLocal()
    try:
        user = resolve_session_user(db, raw_token)
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={
                    "code": "UNAUTHENTICATED",
                    "message": "Authentication required. Please sign in to continue.",
                },
            )
        return JobService.get_job_status(db=db, job_id=job_id, user=user)
    finally:
        db.close()


@router.get(
    "/{job_id}/events",
    summary="Stream Job Progress",
    description=(
        "Server-Sent Events stream of the job's status (same body as GET /jobs/{job_id}). "
        "An `event: progress` is sent whenever the job or one of its stages changes; the stream "
        "ends after the job completes or fails, with `event: gone` if the job is deleted."
    ),
    responses={200: {"content": {"text/event-stream": {}}}, 404: {"description": "Job not found"}},
)
async def stream_job_events(job_id: str, request: Request):
    raw_token = request.cookies.get(SESSION_COOKIE_NAME)
    first = await run_in_threadpool(_snapshot, job_id, raw_token)  # 404 before the stream starts

    async def events():
        snap, last_payload, last_sent = first, None, time.monotonic()
        while True:
            payload = snap.model_dump_json()
            if payload != last_payload:
                yield f"event: progress\ndata: {payload}\n\n"
                last_payload, last_sent = payload, time.monotonic()
                if snap.status.value in TERMINAL_JOB_STATUSES:
                    return
            elif time.monotonic() - last_sent >= SSE_HEARTBEAT_S:
                yield ": keep-alive\n\n"
                last_sent = time.monotonic()
            if await request.is_disconnected():
                return
            await asyncio.sleep(SSE_POLL_S)
            try:
                snap = await run_in_threadpool(_snapshot, job_id, raw_token)
            except HTTPException:
                yield "event: gone\ndata: {}\n\n"
                return

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},  # no nginx buffering
    )
