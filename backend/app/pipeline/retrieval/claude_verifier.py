"""
Module 10 alternative: visual verification with Claude (Haiku by default) via the anthropic SDK.

Used when a search asks for `ai_provider="claude"`. One request carries every candidate. On
any failure it falls back to the local PerceptualVisualVerifier (never to another cloud
provider) and returns a warning for the search response.

Settings:
  ANTHROPIC_API_KEY  required
  CLAUDE_MODEL       default claude-haiku-5-5
  CLAUDE_TIMEOUT_S   per-request cap in seconds (default 60)
"""
import asyncio
import base64
import logging
import os
from pathlib import Path
from typing import List, Optional, Tuple, Union

from app.pipeline.retrieval.verifier import (
    BaseVLMVerifier,
    FastVLMVerifier,
    PerceptualVisualVerifier,
    VerificationItem,
    _GeminiBatchVerdict as _BatchVerdict,
)
from app.schemas.pipeline import VLMVerificationRecord

logger = logging.getLogger("app.pipeline.verifier")

DEFAULT_CLAUDE_MODEL = "claude-haiku-5-5"
# Haiku thinks before answering and thinking counts toward this cap.
MAX_TOKENS = 8000


def claude_model() -> str:
    return os.getenv("CLAUDE_MODEL", "").strip() or DEFAULT_CLAUDE_MODEL


def claude_api_key() -> Optional[str]:
    return os.getenv("ANTHROPIC_API_KEY", "").strip() or None


class ClaudeVerifier(BaseVLMVerifier):
    def __init__(self):
        self.model_name = claude_model()
        self.timeout_s = float(os.getenv("CLAUDE_TIMEOUT_S", "60"))
        self.fallback = PerceptualVisualVerifier()
        self._client = None
        self._client_key: Optional[str] = None

    @property
    def sees_images(self) -> bool:
        return claude_api_key() is not None

    def _get_client(self, api_key: str):
        if self._client is None or self._client_key != api_key:
            from anthropic import AsyncAnthropic

            # No SDK retries: one search must not hang.
            self._client = AsyncAnthropic(api_key=api_key, timeout=self.timeout_s, max_retries=0)
            self._client_key = api_key
        return self._client

    async def process(
        self,
        keyframe_image: Union[str, Path, bytes],
        raw_prompt: str,
        ocr_context: str = "",
        asr_context: str = "",
    ) -> VLMVerificationRecord:
        records = await self.process_batch([VerificationItem(keyframe_image, ocr_context, asr_context)], raw_prompt)
        return records[0]

    async def process_batch(self, items: List[VerificationItem], raw_prompt: str) -> List[VLMVerificationRecord]:
        records, _ = await self.verify_with_warning(items, raw_prompt)
        return records

    async def verify_with_warning(
        self, items: List[VerificationItem], raw_prompt: str
    ) -> Tuple[List[VLMVerificationRecord], Optional[str]]:
        """Like `process_batch`, plus a user-facing warning when any candidate was not checked by Claude."""
        items = list(items)
        if not items:
            return [], None
        results: List[Optional[VLMVerificationRecord]] = [None] * len(items)
        warning = None
        try:
            why = await self._ask_claude(items, raw_prompt, results)
        except Exception as exc:
            why = f"{type(exc).__name__}: {str(exc)[:160]}"

        missing = [i for i, rec in enumerate(results) if rec is None]
        if missing:
            why = why or "no verdict returned"
            logger.warning(f"[Claude Verifier] Local check for {len(missing)} candidate(s): {why}")
            records = await self.fallback.process_batch([items[i] for i in missing], raw_prompt)
            for i, rec in zip(missing, records):
                results[i] = rec
            if claude_api_key() is None:
                short = "no API key on the server"
            elif "AuthenticationError" in why:
                short = "Anthropic rejected the API key: check ANTHROPIC_API_KEY"
            else:
                short = "the request failed"
            warning = f"Claude could not check some results ({short}); a local text check was used for them."
        return results, warning  # type: ignore[return-value]

    async def _ask_claude(self, items, raw_prompt: str, results: list) -> Optional[str]:
        """Fills `results` for the candidates Claude judged; returns why the rest were not."""
        api_key = claude_api_key()
        if not api_key:
            return "ANTHROPIC_API_KEY is not set"

        content: list = []
        sent: List[int] = []
        for i, it in enumerate(items):
            image = await asyncio.to_thread(FastVLMVerifier._load_image, it.keyframe_image)
            if image is None:
                continue
            sent.append(i)
            k = len(sent)
            data, mime = image
            content += [
                {"type": "text", "text": f"Candidate {k}:"},
                {
                    "type": "image",
                    "source": {"type": "base64", "media_type": mime, "data": base64.standard_b64encode(data).decode()},
                },
                {
                    "type": "text",
                    "text": f"Candidate {k} slide text (OCR): {it.ocr_context[:600]!r}\n"
                    f"Candidate {k} lecturer speech (ASR): {it.asr_context[:600]!r}",
                },
            ]
        if not sent:
            return "no keyframe image is readable"
        content.append({"type": "text", "text": FastVLMVerifier._build_prompt(raw_prompt, len(sent))})

        response = await asyncio.wait_for(
            self._get_client(api_key).messages.parse(
                model=self.model_name,
                max_tokens=MAX_TOKENS,
                messages=[{"role": "user", "content": content}],
                output_config={"effort": "low"},
                output_format=_BatchVerdict,
            ),
            timeout=self.timeout_s,
        )
        if response.stop_reason != "end_turn" or response.parsed_output is None:
            return f"unusable response (stop_reason={response.stop_reason})"

        by_number = {v.candidate: v for v in response.parsed_output.verdicts}
        for k, i in enumerate(sent, start=1):
            v = by_number.get(k)
            if v is None:
                continue
            reason = (v.reason or "").strip() or ("Matches the query." if v.match else "Does not match the query.")
            results[i] = VLMVerificationRecord(
                is_verified=bool(v.match),
                adjusted_confidence=round(min(1.0, max(0.0, float(v.confidence))), 4),
                reason=f"Claude: {reason}"[:500],
            )
        logger.info(f"[Claude Verifier] model={self.model_name} 1 request, {len(sent)} candidate(s)")
        return "some keyframes were unreadable or got no verdict"
