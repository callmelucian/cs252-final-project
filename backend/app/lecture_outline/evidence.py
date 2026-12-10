"""Read existing OCR and timed ASR without importing model runtimes."""

import json
from collections.abc import Iterable
from typing import Any

from app.models.db_models import SegmentModel
from app.pipeline.ingestion.asr import MOCK_SPEECH_DATA
from app.pipeline.ingestion.ocr import MOCK_OCR_PER_INDEX

from .algorithm import Evidence, content_words

_DEMO_SLIDES = {item["full_text"] for item in MOCK_OCR_PER_INDEX.values()}
_DEMO_WORDS = {(word["word"], word["start"], word["end"]) for item in MOCK_SPEECH_DATA for word in item["words"]}


def _objects(raw_json: str | None) -> list[dict[str, Any]]:
    try:
        value = json.loads(raw_json or "[]")
    except ValueError:
        return []
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def _heading(text: str, blocks: list[dict[str, Any]]) -> str:
    # OCR may store several lines in one block. A short line near the top is a better
    # title candidate than an arbitrary paragraph or a LaTeX formula.
    candidates = []
    for block in blocks:
        box = block.get("bbox")
        value = block.get("text")
        if not block.get("is_formula") and isinstance(value, str) and isinstance(box, list) and len(box) == 4:
            if isinstance(box[1], (int, float)) and box[1] <= 0.35:
                candidates.append((box[1], value))
    for line in [value for _, value in sorted(candidates)] + text.splitlines()[:4]:
        first_line = line.strip().split("\n", 1)[0].strip()
        terms = {term for term in content_words(first_line) if term.isalpha() and len(term) >= 3}
        if 5 <= len(first_line) <= 96 and 2 <= len(terms) <= 10 and first_line.count("?") <= 1:
            return first_line
    return ""


def collect_evidence(segments: Iterable[SegmentModel]) -> list[Evidence]:
    evidence: list[Evidence] = []
    words: dict[tuple[str, float, float], str] = {}
    for segment in segments:
        slide_text = (segment.ocr_text or "").strip()
        if slide_text and slide_text not in _DEMO_SLIDES:
            heading = _heading(slide_text, _objects(segment.ocr_json))
            evidence.append(Evidence(
                segment.start_time, slide_text[:2_000], "slide", heading,
                segment_id=segment.id, end_time=segment.end_time,
            ))

        # Flags describe the running instance, not the producer of an old transcript.
        # Legacy rows lack provenance, so recognize the exact timed demo fixtures.
        for word in _objects(segment.asr_words_json):
            text, start, end = word.get("word"), word.get("start"), word.get("end")
            if isinstance(text, str) and isinstance(start, (int, float)) and isinstance(end, (int, float)):
                if segment.start_time <= start <= segment.end_time and end >= start:
                    words.setdefault((text, start, end), segment.id)

    timed_words = sorted((word for word in words if word not in _DEMO_WORDS), key=lambda item: item[1])
    sentence: list[str] = []
    first_time = 0.0
    last_time = 0.0
    segment_id: str | None = None

    def append_sentence() -> None:
        evidence.append(Evidence(
            first_time, " ".join(sentence), "speech", segment_id=segment_id, end_time=last_time,
        ))
        sentence.clear()

    for text, start, end in timed_words:
        if sentence and start - first_time >= 18:
            append_sentence()
        if not sentence:
            first_time = start
            last_time = end
            segment_id = words[(text, start, end)]
        last_time = max(last_time, end)
        sentence.append(text.strip())
        if text.rstrip().endswith((".", "?", "!", "。", "！", "？")) and len(sentence) >= 5:
            append_sentence()
    if sentence:
        append_sentence()
    return evidence
