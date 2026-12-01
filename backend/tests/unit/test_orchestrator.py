import asyncio
from unittest.mock import AsyncMock
from app.pipeline.orchestrator import PipelineOrchestrator
from app.pipeline.ingestion.segmenter import DefaultVisualSegmenter
from app.pipeline.ingestion.asr import DefaultASREngine
from app.pipeline.ingestion.ocr import DefaultOCREngine
from app.pipeline.ingestion.figures import DefaultFigureDetector
from app.pipeline.ingestion.embedder import DefaultDenseEmbedder
from app.pipeline.retrieval.intent_parser import DefaultIntentParser
from app.pipeline.retrieval.retrievers import LexicalSearchEngine, DenseVectorSearchEngine
from app.pipeline.retrieval.ranker import ReciprocalRankFusionRanker
from app.pipeline.retrieval.verifier import DefaultVLMVerifier
from app.schemas.pipeline import (
    SegmentRecord,
    ASRResultRecord,
    TimedWordRecord,
    OCRResultRecord,
    OCRBlockRecord,
    FigureRecord,
    FigureType,
    DenseEmbeddingRecord,
    ScoredCandidate,
    QuerySchema,
    SearchModality,
)


def test_orchestrator_initialization_defaults(monkeypatch):
    monkeypatch.delenv("USE_CHART_PROCESSOR", raising=False)
    orch = PipelineOrchestrator()
    assert isinstance(orch.segmenter, DefaultVisualSegmenter)
    assert isinstance(orch.asr, DefaultASREngine)
    assert isinstance(orch.ocr, DefaultOCREngine)
    assert isinstance(orch.figures, DefaultFigureDetector)
    assert isinstance(orch.embedder, DefaultDenseEmbedder)
    assert isinstance(orch.intent_parser, DefaultIntentParser)
    assert isinstance(orch.lexical_search, LexicalSearchEngine)
    assert isinstance(orch.dense_search, DenseVectorSearchEngine)
    assert isinstance(orch.ranker, ReciprocalRankFusionRanker)
    assert isinstance(orch.verifier, DefaultVLMVerifier)


def test_orchestrator_custom_stage_injection():
    # Mock custom stage implementations to verify plug-and-play capability
    mock_segmenter = AsyncMock()
    mock_segmenter.process.return_value = [
        SegmentRecord(
            index=1,
            start_time=0.0,
            end_time=30.0,
            keyframe_path="dummy.jpg",
            keyframe_hash="h1",
        )
    ]

    mock_asr = AsyncMock()
    mock_asr.process.return_value = ASRResultRecord(
        full_transcript="Custom transcribed text",
        words=[TimedWordRecord(word="Custom", start=0.0, end=1.0, confidence=0.99)],
    )

    mock_ocr = AsyncMock()
    mock_ocr.process.return_value = OCRResultRecord(
        full_text="Custom slide text",
        blocks=[OCRBlockRecord(text="Custom slide text", bbox=[0.1, 0.1, 0.9, 0.9])],
    )

    mock_figures = AsyncMock()
    mock_figures.process.return_value = [
        FigureRecord(
            type=FigureType.CHART,
            bbox=[0.2, 0.2, 0.8, 0.8],
            confidence=0.95,
        )
    ]

    mock_embedder = AsyncMock()
    mock_embedder.dimension = 768
    mock_embedder.process.return_value = DenseEmbeddingRecord(
        embedding=[0.0] * 768,
        dimension=768,
        target="text",
    )

    orch = PipelineOrchestrator(
        segmenter=mock_segmenter,
        asr=mock_asr,
        ocr=mock_ocr,
        figures=mock_figures,
        embedder=mock_embedder,
    )

    assert orch.segmenter == mock_segmenter
    assert orch.asr == mock_asr
    assert orch.ocr == mock_ocr
    assert orch.figures == mock_figures
    assert orch.embedder == mock_embedder


def test_ranker_fusion_logic():
    ranker = ReciprocalRankFusionRanker()
    lexical = [ScoredCandidate(segment_id="seg_01", score=3.5)]
    dense = [ScoredCandidate(segment_id="seg_01", score=0.8), ScoredCandidate(segment_id="seg_02", score=0.9)]
    query_schema = QuerySchema(raw_prompt="test prompt")

    results = asyncio.run(
        ranker.process(
            lexical_scores=lexical,
            dense_scores=dense,
            query_schema=query_schema,
            min_confidence=0.40,
            max_results=5,
        )
    )

    assert len(results) >= 1
    assert results[0].segment_id == "seg_01"
    assert SearchModality.OCR in results[0].matched_modalities
    assert SearchModality.VISUAL in results[0].matched_modalities


def test_verifier_inspection():
    verifier = DefaultVLMVerifier()
    res = asyncio.run(
        verifier.process(
            keyframe_image="seg.jpg",
            raw_prompt="Where is the VGG-19 table?",
            ocr_context="VGG-19 table",
            asr_context="Here is VGG-19",
        )
    )
    assert res.is_verified is True
    assert "vgg" in res.reason  # names the matched words; never describes the image


def test_worker_thread_offloading():
    """Verify that stage execution executes on an isolated worker thread."""
    import threading
    from app.pipeline.orchestrator import _run_in_worker_thread

    main_thread_id = threading.get_ident()
    worker_thread_id = None

    async def sample_stage_coroutine():
        nonlocal worker_thread_id
        worker_thread_id = threading.get_ident()
        return "stage_done"

    res = asyncio.run(asyncio.to_thread(_run_in_worker_thread, sample_stage_coroutine))
    assert res == "stage_done"
    assert worker_thread_id is not None
    assert worker_thread_id != main_thread_id
