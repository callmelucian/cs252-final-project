"""
Chart text read by chart_processor (figure title/description) survives the metadata API
and an export/import round trip, so it stays searchable.

Before the fix FigureDetail only had type/bbox/dominant_colors/confidence: the export
dropped title and description, an import rebuilt the index without them, and
GET /videos/{id}/metadata never showed them.
"""
import json

from app.core.database import SessionLocal
from app.core.search_index import SearchIndexManager
from app.models.db_models import SegmentModel

CHART = {
    "type": "chart",
    "bbox": [0.1, 0.1, 0.9, 0.8],
    "confidence": 0.9,
    "dominant_colors": [],
    "subtype": "bar_chart",
    "title": "Quarterly enrollment",
    "description": "Bar chart of enrollment per quarter, peaking in autumn.",
}


def test_figure_text_survives_export_and_import(client, monkeypatch):
    res = client.post("/api/v1/videos/upload", files={"file": ("chart.mp4", b"fake video", "video/mp4")})
    video_id = res.json()["video_id"]

    db = SessionLocal()
    try:
        seg = db.query(SegmentModel).filter(SegmentModel.video_id == video_id).order_by(SegmentModel.start_time).first()
        seg.figures_json = json.dumps([CHART])
        seg.has_figures = True
        db.commit()
    finally:
        db.close()

    shown = client.get(f"/api/v1/videos/{video_id}/metadata").json()["segments"][0]["figures"][0]
    assert shown["title"] == CHART["title"] and shown["description"] == CHART["description"]

    exported = client.get(f"/api/v1/videos/{video_id}/metadata/export").json()
    assert exported["segments"][0]["figures"][0]["description"] == CHART["description"]

    monkeypatch.setenv("ENABLE_ADMIN_ENDPOINTS", "1")
    res = client.post(f"/api/v1/videos/{video_id}/metadata/import", json=exported)
    assert res.status_code == 200, res.text

    texts = SearchIndexManager(index_name=video_id).corpus_texts
    assert any("peaking in autumn" in t for t in texts), "imported chart text must be indexed"
