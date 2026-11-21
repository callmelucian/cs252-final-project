"""Item 5: backend/scripts/eval_search.py metrics and an in-process run on a mock-ingested video."""
import asyncio
import importlib.util
import json
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"


def _load_script():
    spec = importlib.util.spec_from_file_location("eval_search", SCRIPTS / "eval_search.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["eval_search"] = mod  # dataclasses look the module up while it loads
    spec.loader.exec_module(mod)
    return mod


ev = _load_script()


def test_metrics_from_fake_search():
    canned = {
        "rank1": [{"timestamp": 12.0}, {"timestamp": 300.0}],
        "rank2": [{"timestamp": 500.0}, {"timestamp": 101.0}],
        "miss": [{"timestamp": 900.0}],
        "empty": [],
        "noisy": [{"timestamp": 5.0}],
    }
    entries = [
        {"query": "rank1", "video_id": "v", "gold_start": 10, "gold_end": 20},
        {"query": "rank2", "video_id": "v", "gold_start": 100, "gold_end": 120},
        {"query": "miss", "video_id": "v", "gold_start": 0, "gold_end": 50},
        {"query": "empty", "video_id": "v", "gold_start": None, "gold_end": None},
        {"query": "noisy", "video_id": "v", "gold_start": None, "gold_end": None},
        {"query": "draft", "video_id": "v", "gold_start": "TODO", "gold_end": "TODO"},
        {"query": "no video yet", "video_id": "TODO", "gold_start": 1, "gold_end": 2},
    ]
    results = ev.run_eval(entries, lambda q, vid: canned[q])
    s = ev.summarize(results)
    assert (s["positives"], s["negatives"], s["unlabelled"], s["errors"]) == (3, 2, 2, 0)
    assert s["hit@1"] == pytest.approx(1 / 3, abs=1e-3)
    assert s["hit@5"] == pytest.approx(2 / 3, abs=1e-3)
    assert s["mrr"] == pytest.approx((1 + 0.5 + 0) / 3, abs=1e-3)
    assert s["not_found_correct_rate"] == 0.5
    assert s["mean_latency_s"] is not None


def test_gold_span_is_inclusive_and_errors_are_reported():
    assert ev.first_hit_rank([{"timestamp": 20.0}], 10, 20) == 1
    assert ev.first_hit_rank([{"timestamp": 20.1}], 10, 20) is None

    def boom(q, vid):
        raise RuntimeError("server down")

    r = ev.run_eval([{"query": "x", "video_id": "v", "gold_start": 0, "gold_end": 1}], boom)
    assert r[0].kind == "error" and "server down" in r[0].note


def test_sample_file_is_a_marked_draft_without_invented_timestamps():
    raw = json.loads((SCRIPTS / "eval_queries.sample.json").read_text())
    assert "NEEDS HUMAN REVIEW" in raw["_review_status"]
    entries = ev.load_queries(SCRIPTS / "eval_queries.sample.json")
    assert 8 <= len(entries) <= 12
    for e in entries:
        assert e["gold_start"] in ("TODO", None) and e["gold_end"] in ("TODO", None)
    # Until reviewed, nothing in it is scored.
    assert all(r.kind == "unlabelled" for r in ev.run_eval(entries, lambda q, v: []))


def test_end_to_end_in_process_on_mock_video(client, tmp_path, capsys):
    from app.services.mock_pipeline import run_mock_pipeline

    up = client.post("/api/v1/videos/upload", files={"file": ("e.mp4", b"x", "video/mp4")},
                     data={"title": "Eval mock lecture"}).json()
    asyncio.run(run_mock_pipeline(video_id=up["video_id"], job_id=up["job_id"]))

    qfile = tmp_path / "q.json"
    qfile.write_text(json.dumps({"queries": [
        # Mock slide 3 (VGGNet) spans 360-540 s.
        {"query": "VGG convolutional filters 19 layers", "video_title": "Eval mock lecture",
         "video_id": "TODO", "gold_start": 360, "gold_end": 540},
        {"query": "photosynthesis chlorophyll", "video_title": "Eval mock lecture",
         "video_id": "TODO", "gold_start": None, "gold_end": None},
    ]}))
    out = tmp_path / "out.json"
    assert ev.main([str(qfile), "--json-out", str(out)]) == 0
    summary = json.loads(out.read_text())["summary"]
    assert summary["positives"] == 1 and summary["negatives"] == 1
    assert summary["hit@5"] == 1.0
    assert summary["not_found_correct_rate"] == 1.0
    assert "Hit@1" in capsys.readouterr().out
