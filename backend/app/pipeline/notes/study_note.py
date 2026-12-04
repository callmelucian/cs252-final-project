"""
Study note generation from notebook moments (notebook feature, not an ingestion stage).

`GeminiStudyNoteGenerator` sends the saved moments (slide text, lecturer speech and up to
STUDY_NOTE_MAX_IMAGES slide keyframes) to Gemini and asks for a Markdown study note.
`OutlineStudyNoteGenerator` needs no model: it lays the same moments out as a Markdown
outline. The Gemini generator falls back to it when there is no key or every model
fails, and says so in `StudyNoteResult.warning` (the UI must not present an outline as
an AI note).
"""
from __future__ import annotations

import asyncio
import base64
import logging
import os
import re
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

from app.pipeline.base import BasePipelineStage
from app.pipeline.retrieval.claude_verifier import claude_api_key, claude_model
from app.pipeline.retrieval.verifier import FastVLMVerifier

logger = logging.getLogger("app.pipeline.study_note")

OUTLINE_ENGINE = "offline-outline"
# Per-moment text caps in the prompt: enough for one slide and its explanation, while a
# notebook of a few dozen moments stays far below the model's context window.
OCR_CHARS_PER_MOMENT = 1500
ASR_CHARS_PER_MOMENT = 2500
MAX_MOMENTS_IN_PROMPT = 60


def format_timestamp(seconds: float) -> str:
    total = max(0, int(seconds))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


@dataclass
class StudyNoteMoment:
    """One saved moment with the lecture content found at that time."""
    video_title: str
    start_time: float
    end_time: float
    ocr_text: str = ""
    asr_text: str = ""
    figure_notes: List[str] = field(default_factory=list)
    query: Optional[str] = None  # the search that found it
    keyframe_path: Optional[Path] = None

    @property
    def time_label(self) -> str:
        return f"{format_timestamp(self.start_time)}–{format_timestamp(self.end_time)}"


@dataclass
class StudyNoteResult:
    markdown: str
    engine: str
    ai_generated: bool
    warning: Optional[str] = None


class BaseStudyNoteGenerator(BasePipelineStage, ABC):
    """Contract: notebook name + moments (in lecture order) -> Markdown study note."""

    @property
    def name(self) -> str:
        return "study_note_generator"

    @abstractmethod
    async def process(self, notebook_name: str, moments: List[StudyNoteMoment]) -> StudyNoteResult:
        pass


def _clip(text: str, limit: int) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


class OutlineStudyNoteGenerator(BaseStudyNoteGenerator):
    """Model-free fallback: the saved moments as a Markdown outline, grouped by lecture."""

    async def process(self, notebook_name: str, moments: List[StudyNoteMoment]) -> StudyNoteResult:
        lines = [
            f"# {notebook_name} — study outline",
            "",
            "> This outline lists the slide text and speech of the saved moments. It was built "
            "without an AI model, so it is not summarised.",
            "",
        ]
        current_title = None
        for m in moments:
            if m.video_title != current_title:
                current_title = m.video_title
                lines += [f"## {current_title}", ""]
            lines += [f"### {m.time_label}", ""]
            if m.query:
                lines += [f"*Saved from the search:* {_clip(m.query, 200)}", ""]
            if m.ocr_text.strip():
                lines += [f"**On the slide:** {_clip(m.ocr_text, 800)}", ""]
            if m.asr_text.strip():
                lines += [f"**Lecturer:** {_clip(m.asr_text, 1200)}", ""]
            for note in m.figure_notes:
                # First line describes the figure; the rest (e.g. a Markdown table) is kept as is.
                head, _, body = note.partition("\n")
                lines += [f"**Figure:** {_clip(head, 300)}", ""]
                if body.strip():
                    lines += [body.strip()[:1500], ""]
            if not (m.ocr_text.strip() or m.asr_text.strip() or m.figure_notes):
                lines += ["*No slide text or speech was indexed for this moment.*", ""]
        return StudyNoteResult(markdown="\n".join(lines).rstrip() + "\n", engine=OUTLINE_ENGINE, ai_generated=False)


def build_study_note_prompt(notebook_name: str, moments: List[StudyNoteMoment], image_numbers: List[int]) -> str:
    """Text part of the Gemini request. `image_numbers`: moments whose keyframe image is attached."""
    blocks = []
    for k, m in enumerate(moments, start=1):
        parts = [f"Moment {k} — lecture \"{m.video_title}\", {m.time_label}"]
        if m.query:
            parts.append(f"Saved from the search: {_clip(m.query, 200)!r}")
        parts.append(f"Slide text (OCR): {_clip(m.ocr_text, OCR_CHARS_PER_MOMENT) or '(none)'}")
        parts.append(f"Lecturer speech (ASR transcript): {_clip(m.asr_text, ASR_CHARS_PER_MOMENT) or '(none)'}")
        for note in m.figure_notes:
            parts.append(f"Figure on the slide: {_clip(note, 400)}")
        if k in image_numbers:
            parts.append("(The slide image of this moment is attached above, labelled with its number.)")
        blocks.append("\n".join(parts))

    return (
        "You are a teaching assistant. A student collected the following moments from recorded "
        f"lectures into a notebook called {notebook_name!r}. Write a study note that helps the "
        "student review and understand this material.\n\n"
        + "\n\n".join(blocks)
        + "\n\nInstructions:\n"
        "- Write in Markdown only: headings, paragraphs, bullet lists, numbered lists, bold, "
        "inline code, fenced code blocks and simple tables. No HTML.\n"
        "- Start with a level-1 heading naming the topic, then a short overview paragraph.\n"
        "- Organise the content by concept (not by moment). For each concept explain the idea "
        "clearly, include definitions, formulas, algorithms or examples that the moments show, "
        "and cite where it comes from as (Lecture title, mm:ss).\n"
        "- Write formulas in LaTeX between $...$ (inline) or $$...$$ (own line).\n"
        "- The OCR and speech transcripts are machine-generated and may contain errors: fix "
        "obvious recognition mistakes silently, but do not invent content the moments do not "
        "support. You may add a brief standard explanation when the lecture only names a "
        "concept; mark such additions with '(background)'.\n"
        "- End with '## Key takeaways' (3–7 bullets) and '## Self-check questions' (3–6 "
        "questions, each followed by a short answer).\n"
        "- Do not wrap the whole answer in a code block."
    )


_FENCE_RE = re.compile(r"^\s*```(?:markdown|md)?\s*\n(.*)\n```\s*$", re.DOTALL)


def strip_outer_fence(text: str) -> str:
    """Models sometimes wrap the whole note in ```markdown ... ```; unwrap it."""
    m = _FENCE_RE.match(text or "")
    return (m.group(1) if m else (text or "")).strip() + "\n"


class GeminiStudyNoteGenerator(BaseStudyNoteGenerator):
    """
    Study notes with Gemini (google-genai SDK), on the same model ladder and per-model
    quota cooldowns as the search verifier (GEMINI_MODELS / GEMINI_MODEL): quotas are per
    model, so a model the verifier found exhausted is skipped here too.

    Settings:
      STUDY_NOTE_TIMEOUT_S     per-request cap in seconds (default 90; notes are long answers)
      STUDY_NOTE_MAX_IMAGES    slide keyframes attached to the request (default 8; 0 = text only)
      STUDY_NOTE_LADDER_BUDGET_S  stop trying further models after this many seconds (default 150,
                               below the UI's 180 s request timeout)
    """

    def __init__(self, fallback: Optional[BaseStudyNoteGenerator] = None):
        self.models = FastVLMVerifier._ladder_from_env()
        self.timeout_s = float(os.getenv("STUDY_NOTE_TIMEOUT_S", "90"))
        self.max_images = max(0, int(os.getenv("STUDY_NOTE_MAX_IMAGES", "8")))
        self.ladder_budget_s = float(os.getenv("STUDY_NOTE_LADDER_BUDGET_S", "150"))
        self.fallback = fallback or OutlineStudyNoteGenerator()

    @staticmethod
    def api_key() -> Optional[str]:
        return os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or None

    async def _fallback(self, why: str, notebook_name: str, moments: List[StudyNoteMoment]) -> StudyNoteResult:
        logger.warning(f"[Study note] Falling back to an outline: {why}")
        result = await self.fallback.process(notebook_name, moments)
        result.warning = f"The AI study note could not be generated ({why}); this is an outline of the saved moments instead."
        return result

    async def _generate_once(self, client, model: str, contents, config) -> str:
        """One Gemini call; returns the Markdown text (raises on any failure)."""
        response = await asyncio.wait_for(
            client.aio.models.generate_content(model=model, contents=contents, config=config),
            timeout=self.timeout_s,
        )
        text = (response.text or "").strip()
        if not text:
            raise RuntimeError("empty response")
        return text

    async def process(self, notebook_name: str, moments: List[StudyNoteMoment]) -> StudyNoteResult:
        moments = list(moments)[:MAX_MOMENTS_IN_PROMPT]
        key = self.api_key()
        if not key:
            return await self._fallback("GEMINI_API_KEY is not set on the server", notebook_name, moments)
        try:
            from google import genai  # type: ignore
            from google.genai import types  # type: ignore
        except ImportError:
            return await self._fallback("the google-genai package is not installed", notebook_name, moments)

        # Attach keyframes (read off the event loop) for the first moments that have one.
        contents: list = []
        image_numbers: List[int] = []
        for k, m in enumerate(moments, start=1):
            if len(image_numbers) >= self.max_images:
                break
            if m.keyframe_path is None:
                continue
            loaded = await asyncio.to_thread(FastVLMVerifier._load_image, m.keyframe_path)
            if loaded is None:
                continue
            contents.append(f"Slide image of moment {k}:")
            contents.append(types.Part.from_bytes(data=loaded[0], mime_type=loaded[1]))
            image_numbers.append(k)
        contents.append(build_study_note_prompt(notebook_name, moments, image_numbers))

        client = genai.Client(
            api_key=key,
            http_options=types.HttpOptions(
                timeout=int(self.timeout_s * 1000),
                retry_options=types.HttpRetryOptions(attempts=1),  # the ladder is the retry
            ),
        )
        config = types.GenerateContentConfig(temperature=0.3)

        failures: List[str] = []
        t_start = time.monotonic()
        for model in self.models:
            left = FastVLMVerifier._cooldown_left(model)
            if left > 0:
                failures.append(f"{model}: paused ({left:.0f}s left)")
                continue
            if failures and time.monotonic() - t_start > self.ladder_budget_s:
                failures.append(f"time budget of {self.ladder_budget_s:.0f}s used up")
                break
            t0 = time.monotonic()
            try:
                text = await self._generate_once(client, model, contents, config)
            except Exception as exc:
                why = FastVLMVerifier._classify_error(model, exc)
                failures.append(why)
                logger.warning(f"[Study note] {why}; trying next model")
                continue
            logger.info(
                f"[Study note] model={model} moments={len(moments)} images={len(image_numbers)} "
                f"chars={len(text)} in {time.monotonic() - t0:.1f}s"
            )
            return StudyNoteResult(markdown=strip_outer_fence(text), engine=model, ai_generated=True)

        return await self._fallback("every Gemini model failed: " + " | ".join(failures), notebook_name, moments)


class ClaudeStudyNoteGenerator(BaseStudyNoteGenerator):
    """
    Study notes with Claude (Haiku by default), same prompt and keyframe limit as Gemini.
    Failures give the outline with a warning; they never go to another cloud model.
    Settings: ANTHROPIC_API_KEY, CLAUDE_MODEL, STUDY_NOTE_TIMEOUT_S, STUDY_NOTE_MAX_IMAGES.
    """

    MAX_TOKENS = 16000  # thinking counts toward this

    def __init__(self, fallback: Optional[BaseStudyNoteGenerator] = None):
        self.model = claude_model()
        self.timeout_s = float(os.getenv("STUDY_NOTE_TIMEOUT_S", "90"))
        self.max_images = max(0, int(os.getenv("STUDY_NOTE_MAX_IMAGES", "8")))
        self.fallback = fallback or OutlineStudyNoteGenerator()

    async def _fallback(self, why: str, notebook_name: str, moments: List[StudyNoteMoment]) -> StudyNoteResult:
        logger.warning(f"[Study note] Falling back to an outline: {why}")
        result = await self.fallback.process(notebook_name, moments)
        result.warning = f"The AI study note could not be generated ({why}); this is an outline of the saved moments instead."
        return result

    async def _generate_once(self, api_key: str, content: list) -> str:
        """One Claude call; returns the Markdown text (raises on any failure)."""
        from anthropic import AsyncAnthropic

        async with AsyncAnthropic(api_key=api_key, timeout=self.timeout_s, max_retries=0) as client:
            response = await asyncio.wait_for(
                client.messages.create(
                    model=self.model,
                    max_tokens=self.MAX_TOKENS,
                    messages=[{"role": "user", "content": content}],
                ),
                timeout=self.timeout_s,
            )
        if response.stop_reason != "end_turn":
            raise RuntimeError(f"incomplete answer (stop_reason={response.stop_reason})")
        text = "".join(block.text for block in response.content if block.type == "text").strip()
        if not text:
            raise RuntimeError("empty response")
        return text

    async def process(self, notebook_name: str, moments: List[StudyNoteMoment]) -> StudyNoteResult:
        moments = list(moments)[:MAX_MOMENTS_IN_PROMPT]
        key = claude_api_key()
        if not key:
            return await self._fallback("ANTHROPIC_API_KEY is not set on the server", notebook_name, moments)

        content: list = []
        image_numbers: List[int] = []
        for k, m in enumerate(moments, start=1):
            if len(image_numbers) >= self.max_images:
                break
            if m.keyframe_path is None:
                continue
            loaded = await asyncio.to_thread(FastVLMVerifier._load_image, m.keyframe_path)
            if loaded is None:
                continue
            data, mime = loaded
            content.append({"type": "text", "text": f"Slide image of moment {k}:"})
            content.append({
                "type": "image",
                "source": {"type": "base64", "media_type": mime, "data": base64.standard_b64encode(data).decode()},
            })
            image_numbers.append(k)
        content.append({"type": "text", "text": build_study_note_prompt(notebook_name, moments, image_numbers)})

        try:
            text = await self._generate_once(key, content)
        except Exception as exc:
            return await self._fallback(f"Claude failed: {type(exc).__name__}: {str(exc)[:160]}", notebook_name, moments)
        return StudyNoteResult(markdown=strip_outer_fence(text), engine=self.model, ai_generated=True)


class NoModelStudyNoteGenerator(OutlineStudyNoteGenerator):
    """The user chose no text-writing AI model: the outline, saying so."""

    def __init__(self, choice_label: str = "None"):
        self.choice_label = choice_label

    async def process(self, notebook_name: str, moments: List[StudyNoteMoment]) -> StudyNoteResult:
        result = await super().process(notebook_name, moments)
        if self.choice_label == "None":
            result.warning = "AI model is set to None, so this is an outline of the saved moments."
        else:
            result.warning = (f"AI model is set to {self.choice_label}, which only checks search results "
                              "and cannot write notes, so this is an outline of the saved moments.")
        return result


def study_note_generator_for(provider: Optional[str]) -> BaseStudyNoteGenerator:
    """`provider` is the user's AI model choice; omitted or "gemini" is the default generator."""
    if provider == "claude":
        return ClaudeStudyNoteGenerator()
    if provider == "none":
        return NoModelStudyNoteGenerator()
    if provider == "hf_local":
        return NoModelStudyNoteGenerator("Local (Hugging Face)")
    return default_study_note_generator()


def default_study_note_generator() -> BaseStudyNoteGenerator:
    """Gemini; without a key it returns the outline with a warning saying why."""
    return GeminiStudyNoteGenerator()
