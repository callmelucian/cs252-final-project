import pytest
from pydantic import ValidationError
from app.schemas.pipeline import (
    SegmentRecord,
    TimedWordRecord,
    ASRResultRecord,
    OCRBlockRecord,
    OCRResultRecord,
    FigureRecord,
    FigureType,
    DenseEmbeddingRecord,
    QuerySchema,
    CandidateRecord,
    VLMVerificationRecord,
    SearchModality,
)


def test_segment_record_valid():
    seg = SegmentRecord(
        index=1,
        start_time=0.0,
        end_time=12.5,
        keyframe_path="keyframes/vid_1/seg_1.jpg",
        keyframe_hash="a1b2c3d4e5",
    )
    assert seg.index == 1
    assert seg.start_time == 0.0
    assert seg.end_time == 12.5


def test_segment_record_invalid_duration():
    with pytest.raises(ValidationError):
        SegmentRecord(
            index=1,
            start_time=15.0,
            end_time=10.0,  # Invalid: end < start
            keyframe_path="keyframes/vid_1/seg_1.jpg",
            keyframe_hash="a1b2c3",
        )


def test_ocr_block_record_bbox_validation():
    # Valid normalized box [0, 1]
    block = OCRBlockRecord(
        text="Convolutional Layer",
        bbox=[0.1, 0.2, 0.8, 0.9],
        confidence=0.98,
        is_formula=False,
    )
    assert block.confidence == 0.98

    # Invalid out of bounds
    with pytest.raises(ValidationError):
        OCRBlockRecord(
            text="Invalid",
            bbox=[-0.1, 0.2, 1.2, 0.9],
        )

    # Invalid inversion (x2 < x1)
    with pytest.raises(ValidationError):
        OCRBlockRecord(
            text="Invalid",
            bbox=[0.8, 0.2, 0.1, 0.9],
        )


def test_timed_word_record():
    word = TimedWordRecord(word="neural", start=1.5, end=2.0, confidence=0.99)
    assert word.word == "neural"

    with pytest.raises(ValidationError):
        TimedWordRecord(word="error", start=2.0, end=1.0)


def test_figure_record():
    fig = FigureRecord(
        type=FigureType.CHART,
        bbox=[0.1, 0.1, 0.9, 0.9],
        confidence=0.95,
        dominant_colors=["#FFFFFF", "#000000"],
        table_data="| Layer | Params |\n|---|---|\n| Conv1 | 100 |",
    )
    assert fig.type == FigureType.CHART
    assert fig.table_data is not None


def test_dense_embedding_record():
    emb = DenseEmbeddingRecord(
        embedding=[0.1] * 768,
        dimension=768,
        target="multimodal",
    )
    assert len(emb.embedding) == 768
    assert emb.target == "multimodal"

    # Dimension mismatch should raise ValidationError
    with pytest.raises(ValidationError):
        DenseEmbeddingRecord(
            embedding=[0.1] * 128,
            dimension=768,
            target="text",
        )


def test_candidate_record():
    cand = CandidateRecord(
        segment_id="seg_001",
        confidence=0.88,
        matched_modalities=[SearchModality.OCR, SearchModality.VISUAL],
    )
    assert cand.confidence == 0.88
    assert len(cand.matched_modalities) == 2


def test_vlm_verification_record():
    vlm = VLMVerificationRecord(
        is_verified=True,
        adjusted_confidence=0.94,
        reason="Keyframe clearly contains the requested VGG-19 architecture chart.",
    )
    assert vlm.is_verified is True
    assert "VGG-19" in vlm.reason
