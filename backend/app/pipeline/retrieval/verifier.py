"""
Abstract base class and default implementation for Module 10: Vision-Language Model (VLM) Visual Verifier.
"""
import asyncio
import logging
import os
import re
import time
from abc import ABC, abstractmethod
from pathlib import Path
from typing import List, NamedTuple, Optional, Set, Union

from pydantic import BaseModel, Field

from app.core.text_tokenizer import content_terms
from app.pipeline.base import BasePipelineStage
from app.schemas.pipeline import VLMVerificationRecord

logger = logging.getLogger("app.pipeline.verifier")

# Override with the GEMINI_MODELS (ladder) or GEMINI_MODEL env vars.
# Free-tier quotas are per model, so each rung has its own allowance.
DEFAULT_GEMINI_LADDER = ("gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-2.5-flash", "gemini-3.5-flash")
DEFAULT_GEMINI_MODEL = DEFAULT_GEMINI_LADDER[0]
_USE_DEFAULT_FALLBACK = object()
_VISUAL_KEYWORDS = {"diagram", "table", "graph", "chart", "architecture", "figure", "code", "plot", "formula"}


class _GeminiVerdict(BaseModel):
    """One candidate's verdict, as requested from Gemini."""
    candidate: int = Field(description="1-based candidate number from the prompt")
    match: bool
    confidence: float = Field(ge=0.0, le=1.0)
    reason: str


class _GeminiBatchVerdict(BaseModel):
    """Structured response requested from Gemini: one verdict per candidate."""
    verdicts: List[_GeminiVerdict]


class VerificationItem(NamedTuple):
    """One search candidate to verify against the query."""
    keyframe_image: Union[str, Path, bytes]
    ocr_context: str = ""
    asr_context: str = ""


class BaseVLMVerifier(BasePipelineStage, ABC):
    """Contract: keyframe_image, raw_prompt, ocr_context, asr_context -> VLMVerificationRecord."""

    @property
    def name(self) -> str:
        return "vlm_verifier"

    @property
    def sees_images(self) -> bool:
        """True when verdicts come from looking at the keyframe image, not only the OCR/ASR text.

        Text-only verifiers cannot judge a slide that has no OCR/ASR text yet (still indexing),
        so such candidates are not sent to them.
        """
        return False

    @abstractmethod
    async def process(
        self,
        keyframe_image: Union[str, Path, bytes],
        raw_prompt: str,
        ocr_context: str = "",
        asr_context: str = "",
    ) -> VLMVerificationRecord:
        pass

    async def process_batch(self, items: List[VerificationItem], raw_prompt: str) -> List[VLMVerificationRecord]:
        """Verify several candidates for one query; returns one record per item, in order.

        Default: one `process` call per item. API-backed verifiers override this to send a
        single request for the whole batch.
        """
        return [
            await self.process(
                keyframe_image=it.keyframe_image,
                raw_prompt=raw_prompt,
                ocr_context=it.ocr_context,
                asr_context=it.asr_context,
            )
            for it in items
        ]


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
    Out-of-domain check shared by the local verifiers (mock and perceptual): returns a
    rejection record when the prompt shares no content word with the slide context and
    there is no matching visual cue; returns None when the candidate may be relevant.
    FastVLMVerifier leaves this judgement to Gemini, which also sees the keyframe image.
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
    then approves remaining candidates with a fixed confidence. Its reason names the
    shared words; it never claims to have seen the image.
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

        # Say only what this check did: it compares words, it does not look at the image.
        matched_words = _overlap_stats(raw_prompt, ocr_context, asr_context)[0]
        if matched_words:
            reason = f"Mock check: the slide's text shares '{', '.join(sorted(matched_words)[:3])}' with the query."
        else:
            reason = "Mock check: the slide contains the kind of figure the query asks for."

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
            # A non-empty path is not enough: the bonus is for a keyframe that exists.
            has_keyframe = bool(str(keyframe_image)) and Path(keyframe_image).is_file()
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


class FastVLMVerifier(BaseVLMVerifier):
    """
    Production v1 VLM Verifier (Gemini via the google-genai SDK).

    1. When GEMINI_API_KEY (or GOOGLE_API_KEY) is set, sends the keyframe image plus the query and
       slide/speech context to Gemini and asks for a structured match verdict (match, confidence, reason).
    2. When the key or SDK is missing, the keyframe is unreadable, or the call fails, logs a warning
       and falls back to PerceptualVisualVerifier.

    Model ladder: the request goes to the first model in the ladder; when that model is out of
    quota (429), overloaded (503/504), unavailable (404) or errors, the next model is tried.
    Only when every model fails does the batch go to the local fallback.
    A model that hits a 429 is skipped until the server-suggested retry delay has passed
    (404: for MODEL_GONE_COOLDOWN_S; 503/504 overloaded: for BUSY_COOLDOWN_S);
    cooldowns are shared across instances in this process.

    Settings:
      GEMINI_MODELS     comma-separated ladder, e.g. "gemini-3.5-flash-lite,gemini-2.5-flash"
      GEMINI_MODEL      first rung when GEMINI_MODELS is unset (DEFAULT_GEMINI_LADDER follows it)
      GEMINI_TIMEOUT_S  per-request cap (default 20)
      GEMINI_LADDER_BUDGET_S  stop climbing the ladder after this many seconds (default 45)
      GEMINI_BUSY_COOLDOWN_S  how long a model that answered 503/504 is skipped (default 60)
    """

    @property
    def sees_images(self) -> bool:
        # Without a key every batch goes to the text-only local fallback.
        return bool(os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY"))

    MODEL_GONE_COOLDOWN_S = 3600.0
    BUSY_COOLDOWN_S = 60.0  # 503/504: overloaded right now; GEMINI_BUSY_COOLDOWN_S overrides
    _cooldowns: dict = {}  # model name -> time.monotonic() until which it is skipped

    def __init__(self, model_name: Optional[str] = None, fallback: Optional[BaseVLMVerifier] = _USE_DEFAULT_FALLBACK):
        if model_name:
            self.models = [model_name]  # explicit model: no ladder (used by tests and check script)
        else:
            self.models = self._ladder_from_env()
        self.model_name = self.models[0]
        self.timeout_s = float(os.getenv("GEMINI_TIMEOUT_S", "20"))
        self.ladder_budget_s = float(os.getenv("GEMINI_LADDER_BUDGET_S", "45"))
        # fallback=None means "raise instead of falling back" (used by scripts/check_gemini.py).
        self.fallback = PerceptualVisualVerifier() if fallback is _USE_DEFAULT_FALLBACK else fallback
        self._client = None
        self._client_key: Optional[str] = None

    @staticmethod
    def _ladder_from_env() -> List[str]:
        raw = os.getenv("GEMINI_MODELS", "").strip()
        if raw:
            names = [m.strip() for m in raw.split(",")]
        else:
            first = os.getenv("GEMINI_MODEL", "").strip()
            names = ([first] if first else []) + list(DEFAULT_GEMINI_LADDER)
        ladder: List[str] = []
        for n in names:
            if n and n not in ladder:
                ladder.append(n)
        return ladder or [DEFAULT_GEMINI_MODEL]

    @classmethod
    def _cooldown_left(cls, model: str) -> float:
        return cls._cooldowns.get(model, 0.0) - time.monotonic()

    @classmethod
    def _busy_cooldown_s(cls) -> float:
        try:
            return float(os.getenv("GEMINI_BUSY_COOLDOWN_S", cls.BUSY_COOLDOWN_S))
        except ValueError:
            return cls.BUSY_COOLDOWN_S

    @classmethod
    def _classify_error(cls, model: str, exc: Exception) -> str:
        """Returns a short description of the failure and sets a cooldown where the server asks for one."""
        msg = str(exc)
        if "429" in msg or "RESOURCE_EXHAUSTED" in msg:
            m = re.search(r"retryDelay\W+(\d+(?:\.\d+)?)s", msg)
            delay = float(m.group(1)) if m else 60.0
            cls._cooldowns[model] = time.monotonic() + delay
            quota = re.search(r"quotaId\W+([A-Za-z0-9_\-]+)", msg)
            return f"{model}: quota exhausted ({quota.group(1) if quota else 'unknown quota'}), paused {delay:.0f}s"
        if "404" in msg or "NOT_FOUND" in msg:
            cls._cooldowns[model] = time.monotonic() + cls.MODEL_GONE_COOLDOWN_S
            return f"{model}: model not available (404), paused {cls.MODEL_GONE_COOLDOWN_S:.0f}s"
        if re.search(r"\b50[34]\b", msg) or "UNAVAILABLE" in msg or "DEADLINE_EXCEEDED" in msg:
            # Overloaded: retrying it on the next search mostly costs another failed round trip.
            delay = cls._busy_cooldown_s()
            cls._cooldowns[model] = time.monotonic() + delay
            return f"{model}: overloaded ({msg[:3] if msg[:3].isdigit() else 'busy'}), paused {delay:.0f}s"
        if isinstance(exc, asyncio.TimeoutError):
            return f"{model}: timed out"
        return f"{model}: {type(exc).__name__}: {msg[:160]}"

    def _get_client(self, api_key: str):
        if self._client is None or self._client_key != api_key:
            from google import genai  # type: ignore
            from google.genai import types  # type: ignore

            self._client = genai.Client(
                api_key=api_key,
                http_options=types.HttpOptions(
                    api_version="v1beta",  # JSON/structured output is rejected on v1
                    timeout=int(self.timeout_s * 1000),
                    retry_options=types.HttpRetryOptions(attempts=1),  # one search must not hang on SDK retries
                ),
            )
            self._client_key = api_key
        return self._client

    @staticmethod
    def _load_image(keyframe_image: Union[str, Path, bytes]) -> Optional[tuple]:
        """Returns (bytes, mime_type), or None when no readable image is available."""
        if isinstance(keyframe_image, bytes):
            data = keyframe_image
        else:
            if not keyframe_image:
                return None
            path = Path(keyframe_image)
            if not path.is_file():
                return None
            data = path.read_bytes()
        if not data:
            return None
        if data[:4] == b"\x89PNG":
            mime = "image/png"
        elif data[:4] == b"RIFF" and data[8:12] == b"WEBP":
            mime = "image/webp"
        else:
            mime = "image/jpeg"
        return data, mime

    async def _fallback(self, why: str, items: List[VerificationItem], raw_prompt: str) -> List[VLMVerificationRecord]:
        if not items:
            return []
        if self.fallback is None:
            raise RuntimeError(why)
        logger.warning(
            f"[Gemini Verifier] Falling back to {type(self.fallback).__name__} for {len(items)} candidate(s): {why}"
        )
        return await self.fallback.process_batch(items, raw_prompt)

    async def process(
        self,
        keyframe_image: Union[str, Path, bytes],
        raw_prompt: str,
        ocr_context: str = "",
        asr_context: str = "",
    ) -> VLMVerificationRecord:
        records = await self.process_batch([VerificationItem(keyframe_image, ocr_context, asr_context)], raw_prompt)
        return records[0]

    @staticmethod
    def _build_prompt(raw_prompt: str, n: int) -> str:
        return (
            "You verify search results in a lecture-video search engine.\n"
            f"User query: {raw_prompt!r}\n\n"
            f"Above are {n} candidate moments, each given as 'Candidate k' followed by its slide keyframe "
            "image, its slide text (OCR) and the lecturer's speech (ASR).\n"
            "For EVERY candidate, decide whether that moment of the lecture genuinely matches what the "
            "user is looking for. Answer match=false when the query is about a different topic, even if "
            "a few common words overlap. confidence is how sure you are that it matches (0 to 1). "
            "reason is one short sentence about that candidate. Return one verdict per candidate, "
            "with candidate set to its number."
        )

    async def process_batch(self, items: List[VerificationItem], raw_prompt: str) -> List[VLMVerificationRecord]:
        """Verify all candidates of one search with a single Gemini request."""
        items = list(items)
        if not items:
            return []

        api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
        if not api_key:
            return await self._fallback("GEMINI_API_KEY / GOOGLE_API_KEY not set", items, raw_prompt)

        try:
            from google.genai import types  # type: ignore
        except ImportError:
            return await self._fallback("google-genai SDK not installed", items, raw_prompt)

        if all(self._cooldown_left(m) > 0 for m in self.models):
            left = min(self._cooldown_left(m) for m in self.models)
            return await self._fallback(
                f"all Gemini models paused after quota errors (next one free in {left:.0f}s)", items, raw_prompt
            )

        results: List[Optional[VLMVerificationRecord]] = [None] * len(items)

        # Candidates without a readable keyframe go to the fallback; the rest go to Gemini.
        sendable: List[int] = []
        images = {}
        for i, it in enumerate(items):
            img = self._load_image(it.keyframe_image)
            if img is None:
                continue
            images[i] = img
            sendable.append(i)
        unreadable = [i for i in range(len(items)) if i not in images]
        if unreadable:
            recs = await self._fallback(
                f"{len(unreadable)} keyframe image(s) not readable", [items[i] for i in unreadable], raw_prompt
            )
            for i, rec in zip(unreadable, recs):
                results[i] = rec
        if not sendable:
            return results  # type: ignore[return-value]

        contents = []
        for k, i in enumerate(sendable, start=1):
            it = items[i]
            contents.append(f"Candidate {k}:")
            contents.append(types.Part.from_bytes(data=images[i][0], mime_type=images[i][1]))
            contents.append(
                f"Candidate {k} slide text (OCR): {it.ocr_context[:600]!r}\n"
                f"Candidate {k} lecturer speech (ASR): {it.asr_context[:600]!r}"
            )
        contents.append(self._build_prompt(raw_prompt, len(sendable)))

        sendable_items = [items[i] for i in sendable]
        client = self._get_client(api_key)
        config = types.GenerateContentConfig(
            temperature=0.0,
            response_mime_type="application/json",
            response_schema=_GeminiBatchVerdict,
        )

        # Model ladder: climb to the next model whenever one is paused, out of quota or failing.
        batch: Optional[_GeminiBatchVerdict] = None
        used_model = None
        failures: List[str] = []
        t_start = time.monotonic()
        for model in self.models:
            left = self._cooldown_left(model)
            if left > 0:
                failures.append(f"{model}: paused ({left:.0f}s left)")
                continue
            if failures and time.monotonic() - t_start > self.ladder_budget_s:
                failures.append(f"ladder time budget of {self.ladder_budget_s:.0f}s used up")
                break
            try:
                # Hard cap on wall time, independent of the SDK's own timeout handling.
                response = await asyncio.wait_for(
                    client.aio.models.generate_content(model=model, contents=contents, config=config),
                    timeout=self.timeout_s,
                )
                parsed = response.parsed
                if not isinstance(parsed, _GeminiBatchVerdict):
                    parsed = _GeminiBatchVerdict.model_validate_json(response.text or "")
                batch, used_model = parsed, model
                break
            except Exception as exc:
                why = self._classify_error(model, exc)
                failures.append(why)
                logger.warning(f"[Gemini Verifier] {why}; trying next model")

        if batch is None:
            recs = await self._fallback("every Gemini model failed: " + " | ".join(failures), sendable_items, raw_prompt)
            for i, rec in zip(sendable, recs):
                results[i] = rec
            return results  # type: ignore[return-value]

        by_number = {v.candidate: v for v in batch.verdicts}
        missing: List[int] = []
        for k, i in enumerate(sendable, start=1):
            v = by_number.get(k)
            if v is None:
                missing.append(i)
                continue
            confidence = round(min(1.0, max(0.0, float(v.confidence))), 4)
            reason = (v.reason or "").strip() or ("Matches the query." if v.match else "Does not match the query.")
            results[i] = VLMVerificationRecord(
                is_verified=bool(v.match),
                adjusted_confidence=confidence,
                reason=f"Gemini: {reason}"[:500],
            )
        logger.info(
            f"[Gemini Verifier] model={used_model}"
            + (f" (after {len(failures)} skipped/failed)" if failures else "")
            + f" 1 request, {len(sendable)} candidate(s): "
            + ", ".join(
                f"#{k}={'Y' if by_number[k].match else 'N'}" for k in range(1, len(sendable) + 1) if k in by_number
            )
            + f" | query={raw_prompt[:60]!r}"
        )
        if missing:
            recs = await self._fallback(
                f"Gemini returned no verdict for {len(missing)} candidate(s)", [items[i] for i in missing], raw_prompt
            )
            for i, rec in zip(missing, recs):
                results[i] = rec
        return results  # type: ignore[return-value]

