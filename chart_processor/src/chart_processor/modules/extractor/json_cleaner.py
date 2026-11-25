"""Robust JSON extraction, markdown stripping, and error repair for VLM outputs."""

from __future__ import annotations

import json
import logging
import re
from typing import Dict, Any

logger = logging.getLogger(__name__)


def clean_markdown_fences(text: str) -> str:
    """Strip markdown code fences such as ```json ... ``` or ``` ... ```."""
    text = text.strip()
    # Match ```json ... ``` or ``` ... ```
    pattern = r"^```(?:json)?\s*([\s\S]*?)\s*```$"
    match = re.match(pattern, text, re.IGNORECASE)
    if match:
        return match.group(1).strip()

    # If code fence is embedded inside text, extract between first and last backtick blocks
    fence_search = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", text, re.IGNORECASE)
    if fence_search:
        return fence_search.group(1).strip()

    return text


def repair_trailing_commas(json_str: str) -> str:
    """Remove trailing commas before closing braces or brackets (invalid in standard JSON)."""
    # Remove comma before }
    json_str = re.sub(r",\s*\}", "}", json_str)
    # Remove comma before ]
    json_str = re.sub(r",\s*\]", "]", json_str)
    return json_str


def extract_json_object(text: str) -> str:
    """Extract substring from the first '{' to the last '}'."""
    first_brace = text.find("{")
    last_brace = text.rfind("}")
    if first_brace != -1 and last_brace != -1 and last_brace > first_brace:
        return text[first_brace : last_brace + 1]
    return text


def parse_and_repair_json(raw_text: str) -> Dict[str, Any]:
    """Parse raw VLM string into a Python dictionary with automated repair heuristics.

    Guarantees a dictionary return without raising unhandled JSONDecodeError.
    """
    if not raw_text or not raw_text.strip():
        logger.warning("Empty string passed to JSON parser; returning empty fallback.")
        return {"figure_type": "diagram", "semantic_summary": "Empty extraction."}

    # Pass 1: Clean markdown fences
    cleaned = clean_markdown_fences(raw_text)

    # Pass 2: Extract braces block
    isolated = extract_json_object(cleaned)

    # Pass 3: Direct parse attempt
    try:
        return json.loads(isolated)
    except json.JSONDecodeError:
        pass

    # Pass 4: Fix trailing commas
    repaired = repair_trailing_commas(isolated)
    try:
        return json.loads(repaired)
    except json.JSONDecodeError as e:
        logger.warning(f"JSON repair failed: {e}. Falling back to heuristic text synthesis.")

    # Pass 5: Safe fallback dictionary
    return {
        "figure_type": "diagram",
        "title": None,
        "visual_cues": {"color_palette": [], "shapes": []},
        "semantic_summary": raw_text.strip()[:300],
    }
