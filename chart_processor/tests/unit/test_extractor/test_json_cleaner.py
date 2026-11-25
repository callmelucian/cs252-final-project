"""Unit tests for JSON cleaning and repair logic (Module 3)."""

from chart_processor.modules.extractor.json_cleaner import (
    clean_markdown_fences,
    repair_trailing_commas,
    parse_and_repair_json,
)


def test_clean_markdown_fences():
    """Verify markdown code fences ```json ... ``` are cleanly stripped."""
    raw = "```json\n{\"title\": \"Normal Distribution\"}\n```"
    cleaned = clean_markdown_fences(raw)
    assert cleaned == '{"title": "Normal Distribution"}'


def test_repair_trailing_commas():
    """Verify trailing commas before closing braces are safely removed."""
    bad_json = '{"items": ["a", "b",], "count": 2,}'
    repaired = repair_trailing_commas(bad_json)
    assert repaired == '{"items": ["a", "b"], "count": 2}'


def test_parse_and_repair_json_success():
    """Verify valid JSON with code fence parses into dict."""
    raw = "```json\n{\"figure_type\": \"bar_chart\", \"title\": \"VGG Accuracy\"}\n```"
    parsed = parse_and_repair_json(raw)
    assert parsed["figure_type"] == "bar_chart"
    assert parsed["title"] == "VGG Accuracy"


def test_parse_and_repair_json_fallback_on_corrupted_input():
    """Verify that completely unparseable garbage text returns safe fallback dictionary without crashing."""
    corrupted = "This is not JSON at all, just model rambling commentary."
    parsed = parse_and_repair_json(corrupted)
    assert isinstance(parsed, dict)
    assert "figure_type" in parsed
    assert "semantic_summary" in parsed
