"""
Legacy adapter for mock_pipeline imports.
Delegates execution to the modular PipelineOrchestrator in app.pipeline.orchestrator.
"""
async def run_mock_pipeline(video_id: str, job_id: str, mode: str = "basic"):
    """Adapter delegating background job execution to the PipelineOrchestrator."""
    from app.pipeline.orchestrator import default_orchestrator

    await default_orchestrator.run_ingestion_pipeline(
        video_id=video_id,
        job_id=job_id,
        mode=mode,
    )

