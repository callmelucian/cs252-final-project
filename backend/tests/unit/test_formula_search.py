"""
Formulas recognised by OCR (LaTeX) are added to a segment's search text as plain words,
so keyword search and the relevance gate can match them.
"""
import json

from app.core.text_tokenizer import tokenize
from app.pipeline.ingestion.ocr import formula_search_text, latex_to_search_text
from app.pipeline.orchestrator import build_segment_index_text, segment_formulas
from app.schemas.pipeline import OCRBlockRecord


def test_latex_to_search_text_keeps_symbol_names():
    assert latex_to_search_text(r"\hat{\beta}_{1} = \frac{S_{xy}}{S_{xx}}") == "hat beta 1 frac S xy S xx"


def test_latex_to_search_text_drops_layout_commands():
    assert latex_to_search_text(r"\left( \mathrm{MSE} \right) \quad \sum_{i=1}^{n}") == "MSE sum i 1 n"


def test_formula_search_text_dedupes():
    assert formula_search_text([r"\alpha", r"\alpha", r"\beta", ""]) == "alpha beta"


def test_segment_formulas_reads_records_dicts_and_json():
    blocks = [
        OCRBlockRecord(text="Slide title", bbox=[0, 0, 1, 1], confidence=0.9),
        OCRBlockRecord(text="y=b_0+b_1x", bbox=[0, 0, 1, 1], confidence=0.9, is_formula=True, latex=r"y = \beta_0 + \beta_1 x"),
    ]
    assert segment_formulas(blocks) == [r"y = \beta_0 + \beta_1 x"]
    as_json = json.dumps([b.model_dump() for b in blocks])
    assert segment_formulas(as_json) == [r"y = \beta_0 + \beta_1 x"]
    assert segment_formulas("not json") == []


def test_index_text_includes_formula_words():
    text = build_segment_index_text(
        "Simple linear regression model", "the error term", [], 1, formulas=[r"y = \beta_0 + \beta_1 x + \epsilon"]
    )
    tokens = tokenize(text)
    for word in ("beta", "epsilon", "regression", "error"):
        assert word in tokens


def test_index_text_unchanged_without_formulas():
    assert build_segment_index_text("ocr words", "asr words", [], 1) == "ocr words asr words"
