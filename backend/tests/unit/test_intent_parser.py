"""DefaultIntentParser: cue words match whole words only, and only double quotes mark on-screen text."""
import pytest

from app.pipeline.retrieval.intent_parser import DefaultIntentParser
from app.schemas.pipeline import FigureType


async def _parse(prompt: str):
    return await DefaultIntentParser().process(prompt)


@pytest.mark.anyio
@pytest.mark.parametrize(
    "prompt, expected",
    [
        ("show the bar graph of accuracy", FigureType.CHART),
        ("the loss plots", FigureType.CHART),
        ("transformer architecture diagram", FigureType.DIAGRAM),
        ("comparison table of VGG variants", FigureType.TABLE),
        ("the attention equation", FigureType.EQUATION),
        ("python code for backprop", FigureType.CODE),
        ("a photo of the lab", FigureType.IMAGE),
        # substrings of other words must not trigger a figure type
        ("photosynthesis in plants", None),
        ("where does the lecturer explain the encoder", None),
        ("is the training stable", None),
        ("the first paragraph of the proof", None),
        ("arrows between layers", None),
    ],
)
async def test_figure_type_cues_match_whole_words(prompt, expected):
    assert (await _parse(prompt)).figure_type == expected


@pytest.mark.anyio
async def test_apostrophes_are_not_quotes():
    schema = await _parse("what's the professor's point about AlexNet")
    assert schema.on_screen_text is None


@pytest.mark.anyio
@pytest.mark.parametrize(
    "prompt, quote",
    [
        ('slide titled "Universal Approximation"', "Universal Approximation"),
        ("slide titled “Residual Learning”", "Residual Learning"),
        ('what\'s on the "Theorem 3.2" slide', "Theorem 3.2"),
    ],
)
async def test_double_quotes_mark_on_screen_text(prompt, quote):
    assert (await _parse(prompt)).on_screen_text == quote


@pytest.mark.anyio
async def test_colors_and_temporal_match_whole_words():
    schema = await _parse("the required predicted output, restarted later")
    assert schema.visual_attrs.colors == []
    assert schema.temporal == "second half"
    schema = await _parse("the red and blue curves at the start")
    assert schema.visual_attrs.colors == ["red", "blue"]
    assert schema.temporal == "first half"
