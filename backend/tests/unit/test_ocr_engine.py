"""
Tests for OCR & Figure Layout Engine (Module 3 & Module 4).
Validates Markdown math splitting, device resolution, schema conformity,
shared model singleton caching, and orchestrator environment flag wiring.
"""
import os
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch
import pytest

from app.schemas.pipeline import (
    FigureRecord,
    FigureType,
    OCRBlockRecord,
    OCRResultRecord,
)
from app.pipeline.ingestion.ocr import (
    DefaultOCREngine,
    PPStructureV3OCREngine,
    _PPStructureV3Singleton,
    resolve_ocr_device,
    split_math_markdown,
)
from app.pipeline.ingestion.figures import (
    DefaultFigureDetector,
    PPStructureV3FigureDetector,
)
from app.pipeline.orchestrator import (
    PipelineOrchestrator,
    get_default_figures_stage,
    get_default_ocr_stage,
)


def test_split_math_markdown_basic():
    """Verify inline and display math extraction while cleaning HTML and headers."""
    raw_md = """# Neural Network Basics
Here is an inline equation: $y = Wx + b$ and a display formula:
$$\\mathcal{L} = \\frac{1}{N} \\sum_{i=1}^N (y_i - \\hat{y}_i)^2$$
<p>Some HTML annotation</p>
    """
    text, formulas = split_math_markdown(raw_md)

    assert "Neural Network Basics" in text
    assert "Here is an inline equation:" in text
    assert "<p>" not in text
    assert len(formulas) == 2
    assert formulas[0] == "y = Wx + b"
    assert "\\mathcal{L}" in formulas[1]


def test_resolve_ocr_device():
    """Verify fallback to CPU when CUDA is unavailable."""
    assert resolve_ocr_device("cpu") == "cpu"
    # When requesting CUDA without GPU compiled paddle, must fall back to cpu safely
    assert resolve_ocr_device("cuda") == "cpu"
    assert resolve_ocr_device("gpu") == "cpu"


def test_default_ocr_and_figures_regression():
    """Regression test ensuring Default mock engines adhere strictly to schemas."""
    ocr_engine = DefaultOCREngine()
    fig_detector = DefaultFigureDetector()

    import asyncio

    ocr_res = asyncio.run(ocr_engine.process("mock_frame.png", slide_index=1))
    assert isinstance(ocr_res, OCRResultRecord)
    assert len(ocr_res.blocks) >= 1
    for block in ocr_res.blocks:
        assert isinstance(block, OCRBlockRecord)
        assert len(block.bbox) == 4
        assert 0.0 <= block.confidence <= 1.0

    fig_res = asyncio.run(fig_detector.process("mock_frame.png", slide_index=2))
    assert isinstance(fig_res, list)
    assert len(fig_res) >= 1
    assert isinstance(fig_res[0], FigureRecord)
    assert fig_res[0].type == FigureType.DIAGRAM


def test_ppstructurev3_missing_dependency_raises_import_error():
    """When paddleocr is not installed, attempting initialization raises informative ImportError."""
    # Reset singleton state
    _PPStructureV3Singleton._engine = None
    _PPStructureV3Singleton._loaded_formula_model = None
    _PPStructureV3Singleton._loaded_device = None

    import asyncio
    engine = PPStructureV3OCREngine()

    with patch.dict(sys.modules, {"paddleocr": None}):
        with pytest.raises(ImportError) as exc_info:
            asyncio.run(engine.process("sample.png"))
        assert "paddleocr is required" in str(exc_info.value)


def test_ppstructurev3_mocked_prediction_and_singleton_caching(tmp_path):
    """
    Mock PaddleOCR's PPStructureV3 to verify layout parsing, bbox normalization,
    and single-call zero-redundancy caching between OCR and Figure detector stages.
    """
    import asyncio

    # Create a dummy image path
    dummy_img = tmp_path / "slide_01.png"
    dummy_img.write_bytes(b"dummy image bytes")

    # Mock raw prediction object returned by PPStructureV3.predict()
    mock_prediction = MagicMock()
    mock_prediction.markdown = {
        "markdown_texts": "# Deep Residual Learning\n\nIdentity shortcut: $F(x) + x$."
    }
    mock_prediction.json = {
        "res": {
            "boxes": [
                {
                    "label": "text",
                    "score": 0.99,
                    "coordinate": [96, 54, 960, 162],
                    "text": "Deep Residual Learning",
                },
                {
                    "label": "formula",
                    "score": 0.95,
                    "coordinate": [192, 216, 576, 324],
                    "text": "F(x) + x",
                },
                {
                    "label": "chart",
                    "score": 0.92,
                    "coordinate": [384, 432, 1536, 972],
                },
            ]
        }
    }

    mock_paddle_engine = MagicMock()
    mock_paddle_engine.predict.return_value = [mock_prediction]

    # Reset singleton state
    _PPStructureV3Singleton._engine = mock_paddle_engine
    _PPStructureV3Singleton._loaded_formula_model = "S"
    _PPStructureV3Singleton._loaded_device = "cpu"
    _PPStructureV3Singleton._cache.clear()

    ocr_stage = PPStructureV3OCREngine()
    fig_stage = PPStructureV3FigureDetector()

    # 1. Run OCR stage
    ocr_result = asyncio.run(ocr_stage.process(str(dummy_img), slide_index=1))
    assert isinstance(ocr_result, OCRResultRecord)
    assert "Deep Residual Learning" in ocr_result.full_text
    assert len(ocr_result.blocks) == 2

    # Verify normalized bounding boxes
    text_block = ocr_result.blocks[0]
    assert text_block.text == "Deep Residual Learning"
    assert text_block.confidence == 0.99
    assert not text_block.is_formula
    for coord in text_block.bbox:
        assert 0.0 <= coord <= 1.0

    formula_block = ocr_result.blocks[1]
    assert formula_block.is_formula
    assert formula_block.latex == "F(x) + x"

    # Verify predict was called once
    assert mock_paddle_engine.predict.call_count == 1

    # 2. Run Figure Detector stage on identical keyframe image
    figures = asyncio.run(fig_stage.process(str(dummy_img), slide_index=1))
    assert len(figures) == 1
    assert figures[0].type == FigureType.CHART
    assert figures[0].confidence == 0.92
    assert figures[0].dominant_colors == []
    for coord in figures[0].bbox:
        assert 0.0 <= coord <= 1.0

    # Verify zero duplicate predict call (predict was STILL called only 1 time!)
    assert mock_paddle_engine.predict.call_count == 1


def test_orchestrator_env_flag_toggle():
    """Verify orchestrator dynamically switches stages according to USE_REAL_OCR."""
    with patch.dict(os.environ, {"USE_REAL_OCR": "0", "USE_CHART_PROCESSOR": "0"}):
        stage_ocr = get_default_ocr_stage()
        stage_fig = get_default_figures_stage()
        assert isinstance(stage_ocr, DefaultOCREngine)
        assert isinstance(stage_fig, DefaultFigureDetector)

    with patch.dict(os.environ, {"USE_REAL_OCR": "1", "USE_CHART_PROCESSOR": "0"}):
        stage_ocr_real = get_default_ocr_stage()
        stage_fig_real = get_default_figures_stage()
        assert isinstance(stage_ocr_real, PPStructureV3OCREngine)
        assert isinstance(stage_fig_real, PPStructureV3FigureDetector)

    with patch.dict(os.environ, {"USE_REAL_OCR": "1", "USE_CHART_PROCESSOR": "1"}):
        from app.pipeline.ingestion.chart_figures import ChartProcessorFigureDetector

        wrapped = get_default_figures_stage()
        assert isinstance(wrapped, ChartProcessorFigureDetector)
        assert isinstance(wrapped.base, PPStructureV3FigureDetector)
