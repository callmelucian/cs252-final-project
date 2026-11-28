"""chart_processor integration: figure merging, safe VLM text, and chart text reaching search."""
import asyncio
import json
from types import SimpleNamespace

import numpy as np
import pytest

from app.core.database import SessionLocal, UPLOADS_DIR
from app.models.db_models import JobModel, SegmentModel, VideoModel, generate_id
from app.pipeline.ingestion.chart_figures import (
    ChartProcessorFigureDetector,
    figure_search_text,
    merge_figures,
)
from app.pipeline.ingestion.figures import BaseFigureDetector, DefaultFigureDetector
from app.pipeline.ingestion.segmenter import BaseVisualSegmenter, generate_placeholder_keyframe
from app.pipeline.orchestrator import PipelineOrchestrator, build_segment_index_text
from app.schemas.pipeline import FigureRecord, FigureType, SegmentRecord
from app.schemas.search import SearchRequest, SearchTarget


def _fig(bbox, **kw):
    return FigureRecord(bbox=bbox, **kw)


def test_merge_figures_combines_overlapping_regions():
    base = [_fig([0.1, 0.1, 0.5, 0.5], type=FigureType.DIAGRAM, dominant_colors=["#112233"], table_data="| a |")]
    extra = [
        _fig([0.12, 0.1, 0.5, 0.52], type=FigureType.CHART, subtype="bar_chart", title="Error rates",
             description="Error rates bar chart", confidence=0.6),
        _fig([0.6, 0.6, 0.9, 0.9], type=FigureType.TABLE, subtype="table"),
    ]
    merged = merge_figures(base, extra)
    assert len(merged) == 2
    first = merged[0]
    assert first.type == FigureType.CHART and first.subtype == "bar_chart"
    assert first.title == "Error rates" and first.description == "Error rates bar chart"
    assert first.dominant_colors == ["#112233"] and first.table_data == "| a |"  # base data kept
    assert merged[1].type == FigureType.TABLE
    assert base[0].type == FigureType.DIAGRAM  # inputs are not mutated


def test_figure_search_text_from_records_and_json():
    recs = [_fig([0, 0, 1, 1], title="Loss curve", description="Training loss falls over epochs"),
            _fig([0, 0, 1, 1], title="Only title"), _fig([0, 0, 1, 1])]
    assert figure_search_text(recs) == ["Loss curve. Training loss falls over epochs", "Only title"]
    as_json = json.loads(json.dumps([r.model_dump(mode="json") for r in recs]))
    assert figure_search_text(as_json) == figure_search_text(recs)


def test_index_text_includes_figure_text():
    text = build_segment_index_text("slide words", "spoken words", ["chart"], 3, figure_texts=["solar wind hydro"])
    assert "solar wind hydro" in text and "slide words" in text and "spoken words" in text
    # A slide with only a read chart is indexed by that text, not the placeholder.
    assert build_segment_index_text("", "", ["chart"], 4, figure_texts=["solar wind"]) == "solar wind"


def _layout(detections):
    return SimpleNamespace(detections=detections, has_figure=bool(detections))


def _det(x1, y1, x2, y2, subtype="diagram", conf=0.3):
    bbox = SimpleNamespace(x1=x1, y1=y1, x2=x2, y2=y2, as_tuple=lambda: (x1, y1, x2, y2))
    return SimpleNamespace(bbox=bbox, figure_type=SimpleNamespace(value=subtype), confidence=conf, label="picture")


def _loaded_detector(detections, extractor=None, vlm_ready=False):
    det = ChartProcessorFigureDetector(base=DefaultFigureDetector(), extractor_model="none")
    det._loaded = True
    det._detector = SimpleNamespace(detect_layout=lambda frame, slide_id: _layout(detections))
    det._crop_manager = SimpleNamespace(extract_crop=lambda frame, bbox, figure_id: "crop")
    det._extractor = extractor
    det._vlm_ready = vlm_ready
    return det


def test_detection_only_adds_regions_without_text():
    det = _loaded_detector([_det(0.5, 0.1, 0.95, 0.9)])
    figs = asyncio.run(det.process(keyframe_image=np.zeros((72, 128, 3), dtype=np.uint8), slide_index=99))
    assert len(figs) == 1
    assert figs[0].type == FigureType.DIAGRAM and figs[0].title is None and figs[0].description is None


def test_vlm_text_is_used_when_the_model_is_real(monkeypatch):
    pytest.importorskip("pydantic")
    import sys
    import types

    # Minimal stand-in for chart_processor.modules.schema_bridge.validator.
    validator = types.ModuleType("chart_processor.modules.schema_bridge.validator")

    def build_segment_figure_record(fig_id, det, chart):
        return SimpleNamespace(figure_type=SimpleNamespace(value="bar_chart"), title=chart["title"],
                               searchable_text=f"{chart['title']} Series: solar, wind.")

    validator.build_segment_figure_record = build_segment_figure_record
    for name in ("chart_processor", "chart_processor.modules", "chart_processor.modules.schema_bridge"):
        monkeypatch.setitem(sys.modules, name, sys.modules.get(name) or types.ModuleType(name))
    monkeypatch.setitem(sys.modules, "chart_processor.modules.schema_bridge.validator", validator)

    extractor = SimpleNamespace(extract_chart_data=lambda crop, figure_id: {"title": "Renewable growth"})
    det = _loaded_detector([_det(0.5, 0.1, 0.95, 0.9)], extractor=extractor, vlm_ready=True)
    figs = asyncio.run(det.process(keyframe_image=np.zeros((72, 128, 3), dtype=np.uint8), slide_index=99))
    assert figs[0].type == FigureType.CHART and figs[0].subtype == "bar_chart"
    assert figs[0].title == "Renewable growth"
    assert figs[0].description == "Renewable growth Series: solar, wind."


@pytest.mark.parametrize("weights_loaded", [False, True])
def test_extractor_is_used_only_with_real_weights(monkeypatch, weights_loaded):
    """chart_processor extractors answer with canned demo charts when their weights are missing."""
    import sys
    import types

    class _Extractor:
        def __init__(self, device="cpu"):
            self._model = self._processor = None

        def _load_engine(self):
            if weights_loaded:
                self._model, self._processor = object(), object()

    engines = types.ModuleType("chart_processor.modules.extractor.engines")
    engines.QwenVLExtractor = engines.SmolVLMExtractor = engines.DePlotExtractor = _Extractor
    for name in ("chart_processor", "chart_processor.modules", "chart_processor.modules.extractor"):
        monkeypatch.setitem(sys.modules, name, types.ModuleType(name))
    monkeypatch.setitem(sys.modules, "chart_processor.modules.extractor.engines", engines)

    det = ChartProcessorFigureDetector(base=DefaultFigureDetector(), extractor_model="qwen2-vl")
    extractor = det._make_extractor()
    assert det.vlm_ready is weights_loaded
    assert (extractor is not None) is weights_loaded


def test_unavailable_chart_processor_falls_back_to_base(tmp_path):
    det = ChartProcessorFigureDetector(base=DefaultFigureDetector(), layout_weights=tmp_path / "missing.pt")
    figs = asyncio.run(det.process(keyframe_image="unused.jpg", slide_index=2))
    assert figs == asyncio.run(DefaultFigureDetector().process(keyframe_image="unused.jpg", slide_index=2))
    assert "unavailable" in det.describe()


def test_detection_errors_never_fail_the_slide():
    det = _loaded_detector([])
    det._detector = SimpleNamespace(detect_layout=lambda frame, slide_id: (_ for _ in ()).throw(RuntimeError("boom")))
    figs = asyncio.run(det.process(keyframe_image=np.zeros((8, 8, 3), dtype=np.uint8), slide_index=2))
    assert figs == asyncio.run(DefaultFigureDetector().process(keyframe_image="x", slide_index=2))


# ---- end to end: chart text read on slide 2 makes it searchable --------------------------

class _ThreeSlides(BaseVisualSegmenter):
    async def process(self, video_path, keyframe_dir, video_id, min_duration=5.0, max_duration=180.0):
        keyframe_dir.mkdir(parents=True, exist_ok=True)
        out = []
        for i in (1, 2, 3):
            kf = keyframe_dir / f"seg_{i:03d}.jpg"
            generate_placeholder_keyframe(str(kf), f"Slide {i}", "", i)
            out.append(SegmentRecord(index=i, start_time=(i - 1) * 60.0, end_time=i * 60.0,
                                     keyframe_path=str(kf), keyframe_hash=f"h{i}"))
        return out


class _ChartOnSlideTwo(BaseFigureDetector):
    async def process(self, keyframe_image, slide_index=1):
        if slide_index != 2:
            return []
        return [FigureRecord(type=FigureType.CHART, subtype="bar_chart", bbox=[0.5, 0.1, 0.95, 0.9],
                             title="Photovoltaic heliostat output",
                             description="Photovoltaic heliostat output bar chart per quarter")]


def test_chart_text_is_indexed_and_searchable():
    db = SessionLocal()
    try:
        vid, job = generate_id("vid"), generate_id("job")
        path = UPLOADS_DIR / f"{vid}.mp4"
        path.write_bytes(b"fake")
        db.add(VideoModel(id=vid, title="Energy lecture", filename=path.name, file_path=str(path), status="processing"))
        db.add(JobModel(id=job, video_id=vid, status="queued", progress_percent=0))
        db.commit()
    finally:
        db.close()

    orch = PipelineOrchestrator(segmenter=_ThreeSlides(), figures=_ChartOnSlideTwo())
    asyncio.run(orch.run_ingestion_pipeline(video_id=vid, job_id=job))

    db = SessionLocal()
    try:
        seg2 = db.query(SegmentModel).filter(SegmentModel.video_id == vid, SegmentModel.segment_index == 2).one()
        stored = json.loads(seg2.figures_json)
        assert stored[0]["subtype"] == "bar_chart" and stored[0]["title"] == "Photovoltaic heliostat output"

        req = SearchRequest(query="photovoltaic heliostat output", target=SearchTarget(type="video", id=vid),
                            enable_vlm_verification=False, min_confidence=0.0)
        res = asyncio.run(orch.execute_search(db, req))
        assert res.hits, "chart text should make slide 2 searchable"
        assert res.hits[0].segment_id == seg2.id
        assert "ocr" in [m.value for m in res.hits[0].matched_modalities]  # slide-side text, not speech

        # Reindex rebuilds the same text from figures_json.
        asyncio.run(orch.reindex_video(db, vid))
        res = asyncio.run(orch.execute_search(db, req))
        assert res.hits and res.hits[0].segment_id == seg2.id
    finally:
        db.close()
