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
    _build_ppstructure_kwargs,
    _parse_ppstructure_result,
    _prepare_ocr_image,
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


def test_prepare_ocr_image_downscales_large_images(tmp_path):
    import cv2
    import numpy as np

    big_img = np.zeros((2160, 3840, 3), dtype=np.uint8)
    big_path = tmp_path / "4k.jpg"
    cv2.imwrite(str(big_path), big_img)

    resized, w, h = _prepare_ocr_image(big_path, max_side=1280)
    assert isinstance(resized, np.ndarray)
    assert max(w, h) == 1280
    assert (w, h) == (1280, 720)

    small_arr = np.zeros((480, 640, 3), dtype=np.uint8)
    kept, kw, kh = _prepare_ocr_image(small_arr, max_side=1280)
    assert (kw, kh) == (640, 480)
    assert kept is small_arr


def test_build_ppstructure_kwargs_table_and_region_flags(monkeypatch):
    def strict_ctor(
        text_detection_model_name=None,
        text_recognition_model_name=None,
        formula_recognition_model_name=None,
        use_doc_orientation_classify=True,
        use_doc_unwarping=True,
        use_textline_orientation=True,
        use_seal_recognition=True,
        use_chart_recognition=True,
        use_table_recognition=True,
        use_region_detection=True,
        device="cpu",
    ):
        pass

    monkeypatch.delenv("OCR_TABLE_RECOGNITION", raising=False)
    monkeypatch.delenv("OCR_REGION_DETECTION", raising=False)
    kw = _build_ppstructure_kwargs(strict_ctor, "S", "cpu", target_threads=4)
    assert kw["use_table_recognition"] is False
    assert kw["use_region_detection"] is False
    assert "cpu_threads" not in kw  # filtered out because strict_ctor has no cpu_threads

    monkeypatch.setenv("OCR_TABLE_RECOGNITION", "1")
    kw2 = _build_ppstructure_kwargs(strict_ctor, "S", "cpu", target_threads=4)
    assert kw2["use_table_recognition"] is True


def test_parse_ppstructure_result_nested_v3_schema():
    from types import SimpleNamespace

    raw_res = SimpleNamespace(
        markdown={"markdown_texts": "# Linear Models\n\n$$y = X\\beta$$"},
        json={
            "res": {
                "layout_det_res": {
                    "boxes": [
                        {"label": "table", "score": 0.91, "coordinate": [100, 200, 900, 600]},
                        {"label": "chart", "score": 0.88, "coordinate": [100, 620, 900, 950]},
                    ]
                },
                "parsing_res_list": [
                    {
                        "block_label": "paragraph_title",
                        "block_content": "Linear Models",
                        "block_bbox": [100, 50, 700, 120],
                    },
                    {
                        "block_label": "display_formula",
                        "block_content": "$$y = X\\beta$$",
                        "block_bbox": [100, 130, 500, 190],
                    },
                ],
                "table_res_list": [
                    {
                        "pred_html": "<table><tr><td>Model</td><td>Acc</td></tr><tr><td>ResNet</td><td>95%</td></tr></table>",
                        "bbox": [100, 200, 900, 600],
                    }
                ],
            }
        },
    )
    parsed = _parse_ppstructure_result(raw_res, width=1000, height=1000)
    assert len(parsed["figures"]) == 2
    assert parsed["figures"][0].type == FigureType.TABLE
    assert parsed["figures"][0].table_data == "Model Acc\nResNet 95%"
    assert parsed["figures"][1].type == FigureType.CHART
    assert len(parsed["blocks"]) == 2
    assert parsed["blocks"][0].text == "Linear Models"
    assert parsed["blocks"][0].bbox == [0.1, 0.05, 0.7, 0.12]
    assert parsed["blocks"][1].is_formula is True
    assert parsed["blocks"][1].latex == r"y = X\beta"


def test_build_ppstructure_kwargs_cpu_vs_gpu_defaults(monkeypatch):
    def varkw_ctor(**kwargs):
        pass

    for key in ("OCR_TEXT_TIER", "OCR_LAYOUT_MODEL", "OCR_REC_BATCH_SIZE", "OCR_DET_LIMIT_SIDE_LEN"):
        monkeypatch.delenv(key, raising=False)

    cpu_kw = _build_ppstructure_kwargs(varkw_ctor, "S", "cpu", target_threads=5)
    assert cpu_kw["layout_detection_model_name"] == "PP-DocLayout_plus-L"
    assert cpu_kw["text_detection_model_name"] == "PP-OCRv6_tiny_det"
    assert cpu_kw["text_recognition_model_name"] == "PP-OCRv6_tiny_rec"
    assert cpu_kw["text_recognition_batch_size"] == 6
    assert cpu_kw["text_det_limit_side_len"] == 736

    gpu_kw = _build_ppstructure_kwargs(varkw_ctor, "S", "gpu", target_threads=None)
    assert gpu_kw["layout_detection_model_name"] == "PP-DocLayout_plus-L"
    assert gpu_kw["text_detection_model_name"] == "PP-OCRv6_small_det"
    assert gpu_kw["text_recognition_model_name"] == "PP-OCRv6_small_rec"


def test_incremental_diff_ocr_crops_added_bullet_and_rejects_erasure(tmp_path, monkeypatch):
    import asyncio
    import cv2
    import numpy as np
    from types import SimpleNamespace

    img1_path = tmp_path / "seg_001.jpg"
    img2_path = tmp_path / "seg_002.jpg"
    img3_path = tmp_path / "seg_003.jpg"

    base = np.full((720, 1280, 3), 255, dtype=np.uint8)
    cv2.putText(base, "Header Title", (60, 100), cv2.FONT_HERSHEY_SIMPLEX, 2.0, (0, 0, 0), 4)
    cv2.imwrite(str(img1_path), base)

    # Slide 2 adds a small bullet at the bottom (~5% pixel change)
    slide2 = base.copy()
    cv2.putText(slide2, "New Bullet Point", (60, 620), cv2.FONT_HERSHEY_SIMPLEX, 1.5, (0, 0, 0), 3)
    cv2.imwrite(str(img2_path), slide2)

    # Slide 3 erases the added bullet (content erased -> should trigger full frame, not incremental)
    cv2.imwrite(str(img3_path), base)

    seen_shapes = []

    def fake_predict(inp):
        if isinstance(inp, np.ndarray):
            seen_shapes.append(inp.shape[:2])
            return [SimpleNamespace(markdown="New Bullet Point", json={})]
        seen_shapes.append("full")
        # Real PP-StructureV3 output places each text block; the header sits at the top.
        header = {"block_label": "text", "block_bbox": [60, 40, 600, 110], "block_content": "Header Title"}
        return [SimpleNamespace(markdown="Header Title", json={"res": {"parsing_res_list": [header]}})]

    mock_engine = MagicMock()
    mock_engine.predict.side_effect = fake_predict

    monkeypatch.setenv("OCR_DEVICE", "cpu")
    monkeypatch.setenv("OCR_FORMULA_MODEL", "S")
    monkeypatch.setenv("OCR_DIFF_MAX_RATIO", "0.18")
    _PPStructureV3Singleton._engine = mock_engine
    _PPStructureV3Singleton._loaded_formula_model = "S"
    _PPStructureV3Singleton._loaded_device = "cpu"
    _PPStructureV3Singleton._loaded_text_tier = None
    _PPStructureV3Singleton._loaded_layout_model = None
    _PPStructureV3Singleton._cache.clear()
    _PPStructureV3Singleton._prev_slides.clear()

    ocr = PPStructureV3OCREngine()
    r1 = asyncio.run(ocr.process(str(img1_path), slide_index=1))
    r2 = asyncio.run(ocr.process(str(img2_path), slide_index=2))
    r3 = asyncio.run(ocr.process(str(img3_path), slide_index=3))

    assert "Header Title" in r1.full_text
    assert "Header Title" in r2.full_text and "New Bullet Point" in r2.full_text
    assert seen_shapes[0] == "full"
    assert isinstance(seen_shapes[1], tuple) and seen_shapes[1][0] < 720  # cropped!
    assert seen_shapes[2] == "full"  # erasure fell back to full-frame OCR
    assert r3.full_text == "Header Title"


def test_parse_ppstructure_result_extracts_inline_formulas_from_text_blocks():
    from types import SimpleNamespace

    raw_res = SimpleNamespace(
        markdown={"markdown_texts": "Example: $C(x,y)=x^4+y^3$"},
        json={
            "res": {
                "parsing_res_list": [
                    {
                        "block_label": "text",
                        "block_content": "Example: $C(x,y)=x^4+y^3$",
                        "block_bbox": [50, 50, 600, 120],
                    }
                ]
            }
        },
    )
    parsed = _parse_ppstructure_result(raw_res, width=1000, height=1000)
    assert parsed["formulas"] == ["C(x,y)=x^4+y^3"]
    formula_blocks = [b for b in parsed["blocks"] if b.is_formula]
    text_blocks = [b for b in parsed["blocks"] if not b.is_formula]
    assert len(formula_blocks) == 1
    assert formula_blocks[0].latex == "C(x,y)=x^4+y^3"
    assert len(text_blocks) == 1
    assert text_blocks[0].text == "Example:"


def test_parse_ppstructure_result_harvests_table_text_from_overall_ocr():
    from types import SimpleNamespace

    raw_res = SimpleNamespace(
        markdown={"markdown_texts": "# Benchmarks"},
        json={
            "res": {
                "layout_det_res": {
                    "boxes": [
                        {"label": "table", "score": 0.98, "coordinate": [100, 200, 900, 600]},
                        {"label": "chart", "score": 0.90, "coordinate": [100, 650, 900, 950]},
                    ]
                },
                "parsing_res_list": [
                    {"block_label": "paragraph_title", "block_content": "Benchmarks", "block_bbox": [100, 50, 500, 110]}
                ],
                "overall_ocr_res": {
                    "rec_texts": ["Row1", "99%", "AxisTick"],
                    "rec_boxes": [[150, 250, 250, 280], [400, 250, 480, 280], [150, 700, 220, 730]],
                    "rec_scores": [0.95, 0.96, 0.90],
                },
            }
        },
    )
    parsed = _parse_ppstructure_result(raw_res, width=1000, height=1000)
    assert "Row1" in parsed["full_text"]
    assert "99%" in parsed["full_text"]
    assert "AxisTick" not in parsed["full_text"]  # chart noise excluded
    assert parsed["figures"][0].type == FigureType.TABLE
    assert parsed["figures"][0].table_data == "Row1\n99%"


def test_incremental_diff_ocr_reocrs_whole_slide_when_text_is_edited_in_place(tmp_path, monkeypatch):
    """A word changed inside existing text must not leave the old line behind as ghost text."""
    import asyncio
    import cv2
    import numpy as np
    from types import SimpleNamespace

    img1_path = tmp_path / "seg_001.jpg"
    img2_path = tmp_path / "seg_002.jpg"

    slide1 = np.full((720, 1280, 3), 255, dtype=np.uint8)
    cv2.putText(slide1, "Header Title", (60, 100), cv2.FONT_HERSHEY_SIMPLEX, 2.0, (0, 0, 0), 4)
    cv2.imwrite(str(img1_path), slide1)

    # Same layout, but the header text is replaced in place (small change, < OCR_DIFF_MAX_RATIO).
    slide2 = np.full((720, 1280, 3), 255, dtype=np.uint8)
    cv2.putText(slide2, "Hidden Tables", (60, 100), cv2.FONT_HERSHEY_SIMPLEX, 2.0, (0, 0, 0), 4)
    cv2.imwrite(str(img2_path), slide2)

    full_texts = iter(["Header Title", "Hidden Tables"])
    calls = []

    def fake_predict(inp):
        if isinstance(inp, np.ndarray):
            calls.append("crop")
            return [SimpleNamespace(markdown="Hidden Tables", json={})]
        calls.append("full")
        text = next(full_texts)
        block = {"block_label": "text", "block_bbox": [60, 40, 600, 110], "block_content": text}
        return [SimpleNamespace(markdown=text, json={"res": {"parsing_res_list": [block]}})]

    mock_engine = MagicMock()
    mock_engine.predict.side_effect = fake_predict

    monkeypatch.setenv("OCR_DEVICE", "cpu")
    monkeypatch.setenv("OCR_FORMULA_MODEL", "S")
    monkeypatch.setenv("OCR_DIFF_MAX_RATIO", "0.18")
    _PPStructureV3Singleton._engine = mock_engine
    _PPStructureV3Singleton._loaded_formula_model = "S"
    _PPStructureV3Singleton._loaded_device = "cpu"
    _PPStructureV3Singleton._loaded_text_tier = None
    _PPStructureV3Singleton._loaded_layout_model = None
    _PPStructureV3Singleton._cache.clear()
    _PPStructureV3Singleton._prev_slides.clear()

    ocr = PPStructureV3OCREngine()
    asyncio.run(ocr.process(str(img1_path), slide_index=1))
    r2 = asyncio.run(ocr.process(str(img2_path), slide_index=2))

    assert calls == ["full", "full"]  # the edit overlapped existing text: no crop merge
    assert r2.full_text == "Hidden Tables"
    assert "Header Title" not in r2.full_text


def test_prepare_ocr_image_reads_non_ascii_paths_and_caps_4_3_at_720p(tmp_path):
    import cv2
    import numpy as np

    # Space + Vietnamese letters: cv2.imread returns None for such paths on Windows.
    path = tmp_path / "bài giảng 01.jpg"
    ok, buf = cv2.imencode(".jpg", np.full((1500, 2000, 3), 200, dtype=np.uint8))
    assert ok
    buf.tofile(str(path))

    resized, w, h = _prepare_ocr_image(path, max_side=1280)
    assert isinstance(resized, np.ndarray)
    assert (w, h) == (960, 720)  # 4:3 slide fits 720p, not 1280x960
