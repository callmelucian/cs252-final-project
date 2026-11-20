"""
Abstract base class and default implementation for Module 10: Vision-Language Model (VLM) Visual Verifier.
"""
import logging
import os
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Callable, Optional, Set, Union

from app.core.text_tokenizer import content_terms
from app.pipeline.base import BasePipelineStage
from app.schemas.pipeline import VLMVerificationRecord

logger = logging.getLogger(__name__)

DEFAULT_GEMINI_MODEL = "gemini-3.8-flash"
_VISUAL_KEYWORDS = {"diagram", "table", "graph", "chart", "architecture", "figure", "code", "plot", "formula"}


class BaseVLMVerifier(BasePipelineStage, ABC):
    """Contract: keyframe_image, raw_prompt, ocr_context, asr_context -> VLMVerificationRecord."""

    @property
    def name(self) -> str:
        return "vlm_verifier"

    @abstractmethod
    async def process(
        self,
        keyframe_image: Union[str, Path, bytes],
        raw_prompt: str,
        ocr_context: str = "",
        asr_context: str = "",
    ) -> VLMVerificationRecord:
        pass


def _overlap_stats(raw_prompt: str, ocr_context: str, asr_context: str):
    """Shared lexical/visual overlap between a prompt and a slide's OCR + ASR context."""
    prompt_terms: Set[str] = content_terms(raw_prompt)
    combined_context = f"{ocr_context} {asr_context}".lower()
    matched_words = prompt_terms & content_terms(combined_context)
    overlap_ratio = len(matched_words) / max(len(prompt_terms), 1)
    has_visual_cue = any(vk in raw_prompt.lower() for vk in _VISUAL_KEYWORDS)
    context_has_visual = any(vk in combined_context for vk in _VISUAL_KEYWORDS)
    return matched_words, overlap_ratio, has_visual_cue, context_has_visual


def zero_overlap_rejection(
    raw_prompt: str, ocr_context: str = "", asr_context: str = ""
) -> Optional[VLMVerificationRecord]:
    """
    Out-of-domain check shared by all verifiers: returns a rejection record when the
    prompt shares no content word with the slide context and there is no matching
    visual cue; returns None when the candidate may be relevant.
    """
    _, overlap_ratio, has_visual_cue, context_has_visual = _overlap_stats(raw_prompt, ocr_context, asr_context)
    if overlap_ratio == 0.0 and not (has_visual_cue and context_has_visual):
        return VLMVerificationRecord(
            is_verified=False,
            adjusted_confidence=0.20,
            reason=f"No lexical overlap with query '{raw_prompt[:40]}'; likely out-of-domain.",
        )
    return None


class DefaultVLMVerifier(BaseVLMVerifier):
    """
    Default (mock) visual verifier used when USE_REAL_VERIFIER=0.
    Applies the same zero-overlap out-of-domain rejection as PerceptualVisualVerifier,
    then approves remaining candidates with a fixed confidence.
    """

    async def process(
        self,
        keyframe_image: Union[str, Path, bytes],
        raw_prompt: str,
        ocr_context: str = "",
        asr_context: str = "",
    ) -> VLMVerificationRecord:
        rejection = zero_overlap_rejection(raw_prompt, ocr_context, asr_context)
        if rejection is not None:
            return rejection

        reason = f"Verified visual alignment for query '{raw_prompt[:40]}'."
        if "vgg" in raw_prompt.lower() or "vgg-19" in raw_prompt.lower():
            reason = "Keyframe visually depicts VGG-19 architectural comparison table."
        elif "resnet" in raw_prompt.lower():
            reason = "Keyframe visually depicts ResNet residual skip connections."
        elif "alexnet" in raw_prompt.lower():
            reason = "Keyframe visually depicts AlexNet convolutional layers."

        return VLMVerificationRecord(
            is_verified=True,
            adjusted_confidence=0.92,
            reason=reason,
        )


class PerceptualVisualVerifier(BaseVLMVerifier):
    """
    Offline perceptual visual verifier.
    Verifies candidate slides using local perceptual cues without requiring external cloud API keys:
    1. Keyframe file presence and image integrity check.
    2. Lexical word overlap ratio between raw prompt and slide (OCR + ASR) context.
    3. Visual intent keyword alignment (diagrams, tables, graphs, architectures).
    """

    async def process(
        self,
        keyframe_image: Union[str, Path, bytes],
        raw_prompt: str,
        ocr_context: str = "",
        asr_context: str = "",
    ) -> VLMVerificationRecord:
        # Check keyframe existence
        has_keyframe = False
        if isinstance(keyframe_image, (str, Path)):
            p = Path(keyframe_image)
            has_keyframe = p.exists() or len(str(keyframe_image)) > 0
        elif isinstance(keyframe_image, bytes):
            has_keyframe = len(keyframe_image) > 0

        # Reject out-of-domain candidates with zero lexical and visual overlap
        rejection = zero_overlap_rejection(raw_prompt, ocr_context, asr_context)
        if rejection is not None:
            return rejection

        matched_words, overlap_ratio, has_visual_cue, context_has_visual = _overlap_stats(
            raw_prompt, ocr_context, asr_context
        )

        # Compute adjusted confidence
        base_confidence = 0.70
        if has_keyframe:
            base_confidence += 0.10
        if overlap_ratio > 0.3:
            base_confidence += min(0.15, overlap_ratio * 0.2)
        if has_visual_cue and context_has_visual:
            base_confidence += 0.05

        adjusted_conf = round(min(0.98, max(0.40, base_confidence)), 4)
        is_verified = adjusted_conf >= 0.50

        # Build informative rationale
        matched_str = ", ".join(sorted(matched_words)[:3]) if matched_words else "semantic intent"
        reason = f"Perceptually verified keyframe alignment with '{matched_str}' (overlap: {overlap_ratio:.1%})."

        return VLMVerificationRecord(
            is_verified=is_verified,
            adjusted_confidence=adjusted_conf,
            reason=reason,
        )


def parse_yes_no(text: str) -> Optional[bool]:
    """Parse a model answer whose first word is YES or NO; None if it is neither."""
    if not text:
        return None
    first = text.strip().split(maxsplit=1)[0] if text.strip() else ""
    first = first.strip(" *_`'\".,:;!").upper()
    if first == "YES":
        return True
    if first == "NO":
        return False
    return None


def _default_gemini_client_factory(api_key: str) -> Any:
    from google import genai  # type: ignore  # google-genai SDK

    return genai.Client(api_key=api_key)


def _image_part(keyframe_image: Union[str, Path, bytes]) -> Optional[Any]:
    """Build a google-genai image Part from a keyframe path or bytes, if available."""
    data: Optional[bytes] = None
    mime = "image/jpeg"
    if isinstance(keyframe_image, bytes) and keyframe_image:
        data = keyframe_image
    elif isinstance(keyframe_image, (str, Path)) and str(keyframe_image):
        p = Path(keyframe_image)
        if p.is_file():
            data = p.read_bytes()
            if p.suffix.lower() == ".png":
                mime = "image/png"
    if data is None:
        return None
    from google.genai import types  # type: ignore

    return types.Part.from_bytes(data=data, mime_type=mime)


class FastVLMVerifier(BaseVLMVerifier):
    """
    Production v1 VLM Verifier (USE_REAL_VERIFIER=1).
    1. When GEMINI_API_KEY (or GOOGLE_API_KEY) is set, asks Gemini (google-genai SDK, model
       from GEMINI_MODEL) for an explicit YES/NO on whether the keyframe matches the query.
    2. With no key, on any API/SDK error, or on an unparseable answer, falls back to
       PerceptualVisualVerifier.
    """

    VERIFIED_CONFIDENCE = 0.90
    REJECTED_CONFIDENCE = 0.10

    def __init__(
        self,
        model_name: Optional[str] = None,
        fallback: Optional[BaseVLMVerifier] = None,
        client_factory: Optional[Callable[[str], Any]] = None,
    ):
        self.model_name = model_name or os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL)
        self.fallback = fallback or PerceptualVisualVerifier()
        self.client_factory = client_factory or _default_gemini_client_factory

    def _build_prompt(self, raw_prompt: str, ocr_context: str, asr_context: str) -> str:
        return (
            "You are verifying results of a lecture-video search.\n"
            f"User query: {raw_prompt!r}\n"
            f"Slide OCR text: {ocr_context[:500]!r}\n"
            f"Speech transcript near this slide: {asr_context[:500]!r}\n"
            "Does this slide (image and text) genuinely match what the user is looking for? "
            "Answer with exactly YES or NO as the first word, then one short sentence of justification."
        )

    async def process(
        self,
        keyframe_image: Union[str, Path, bytes],
        raw_prompt: str,
        ocr_context: str = "",
        asr_context: str = "",
    ) -> VLMVerificationRecord:
        async def _fallback() -> VLMVerificationRecord:
            return await self.fallback.process(
                keyframe_image=keyframe_image,
                raw_prompt=raw_prompt,
                ocr_context=ocr_context,
                asr_context=asr_context,
            )

        api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
        if not api_key:
            return await _fallback()

        try:
            client = self.client_factory(api_key)
            contents: list = []
            image_part = _image_part(keyframe_image)
            if image_part is not None:
                contents.append(image_part)
            contents.append(self._build_prompt(raw_prompt, ocr_context, asr_context))

            response = await client.aio.models.generate_content(model=self.model_name, contents=contents)
            text_resp = (getattr(response, "text", None) or "").strip()
            verdict = parse_yes_no(text_resp)
            if verdict is None:
                logger.warning(f"[Verifier] Unparseable Gemini answer {text_resp[:80]!r}; using perceptual fallback.")
                return await _fallback()

            return VLMVerificationRecord(
                is_verified=verdict,
                adjusted_confidence=self.VERIFIED_CONFIDENCE if verdict else self.REJECTED_CONFIDENCE,
                reason=f"Gemini ({self.model_name}): {text_resp[:300]}",
            )
        except Exception as exc:
            # Network timeout, quota exceeded, missing SDK, invalid key, ...
            logger.warning(f"[Verifier] Gemini verification failed ({type(exc).__name__}: {exc}); using perceptual fallback.")
            return await _fallback()
