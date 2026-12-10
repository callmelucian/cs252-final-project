"""
Module 10 alternative: free, local text verification with a Hugging Face cross-encoder.

Used when a search asks for `ai_provider="hf_local"`. A cross-encoder reads the query and a
candidate's slide text (OCR) + lecturer speech (ASR) *together* and scores how well the
candidate answers the query. All candidates of one search are scored in one model call.

The model is downloaded once from the Hugging Face Hub (about 90 MB for the default) and then
runs on the CPU: no API key, no paid API, no network after the first download.

It does not look at the keyframe image, so:
  - candidates with no OCR and no ASR text (picture-only slides) go to the local
    PerceptualVisualVerifier instead of being rejected for having no text;
  - if the model cannot be loaded or fails, every candidate goes to that local verifier and
    the search gets a warning. It never falls back to a paid cloud model.

Settings:
  HF_RERANK_MODEL      default cross-encoder/ms-marco-MiniLM-L6-v2
  HF_RERANK_THRESHOLD  default 0.01 (a candidate is kept when its relevance >= this)

Why 0.01: the model's relevance is very peaked. Unrelated slides score about 0.00001 while a
correct slide asked about in other words can score only 0.03-0.3. On 19 labelled queries
(backend/scripts/eval_queries.hf_reranker.json) 0.01 gave the best MRR and rejected every
out-of-domain query; 0.35 and above dropped correct slides (Lab08 report, Nguyen Duc Huy).
  HF_RERANK_DEVICE     default cpu (cuda to use a GPU)
"""
import asyncio
import importlib.util
import logging
import math
import os
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

from app.pipeline.retrieval.verifier import BaseVLMVerifier, PerceptualVisualVerifier, VerificationItem
from app.schemas.pipeline import VLMVerificationRecord

logger = logging.getLogger("app.pipeline.verifier")

DEFAULT_HF_RERANK_MODEL = "cross-encoder/ms-marco-MiniLM-L6-v2"
DEFAULT_HF_RERANK_THRESHOLD = 0.01
# The default model reads at most 512 tokens per (query, passage) pair; 1,500 characters of
# lecture text stays below that and keeps one search fast on a CPU.
MAX_PASSAGE_CHARS = 1500
MIN_CONFIDENCE, MAX_CONFIDENCE = 0.05, 0.98

_MODELS: Dict[Tuple[str, str], Any] = {}
_MODELS_LOCK = threading.Lock()


def hf_rerank_model() -> str:
    return os.getenv("HF_RERANK_MODEL", "").strip() or DEFAULT_HF_RERANK_MODEL


def hf_rerank_threshold() -> float:
    try:
        value = float(os.getenv("HF_RERANK_THRESHOLD", DEFAULT_HF_RERANK_THRESHOLD))
    except ValueError:
        return DEFAULT_HF_RERANK_THRESHOLD
    return min(1.0, max(0.0, value))


def hf_rerank_device() -> str:
    return os.getenv("HF_RERANK_DEVICE", "").strip() or "cpu"


def hf_rerank_available() -> bool:
    """True when sentence-transformers is installed (the model itself is fetched on first use)."""
    return importlib.util.find_spec("sentence_transformers") is not None


def build_passage(ocr_context: str, asr_context: str, limit: int = MAX_PASSAGE_CHARS) -> str:
    """Slide text first (short and dense), then speech, cut to `limit` characters."""
    ocr = " ".join((ocr_context or "").split())
    asr = " ".join((asr_context or "").split())
    return " ".join(part for part in (ocr, asr) if part)[:limit]


def _sigmoid(x: float) -> float:
    if x >= 0:
        return 1.0 / (1.0 + math.exp(-x))
    z = math.exp(x)
    return z / (1.0 + z)


def load_cross_encoder(model_name: str, device: str) -> Any:
    """Process-wide cache: each model is loaded once, even when two searches start together."""
    key = (model_name, device)
    with _MODELS_LOCK:
        if key not in _MODELS:
            from sentence_transformers import CrossEncoder

            logger.info(f"[HF Reranker] Loading {model_name} on {device} (first use downloads it)")
            _MODELS[key] = CrossEncoder(model_name, device=device)
        return _MODELS[key]


class HuggingFaceRerankVerifier(BaseVLMVerifier):
    """Keeps a candidate when sigmoid(cross-encoder score) >= HF_RERANK_THRESHOLD."""

    def __init__(self, model_name: Optional[str] = None, threshold: Optional[float] = None,
                 device: Optional[str] = None):
        self.model_name = model_name or hf_rerank_model()
        self.threshold = hf_rerank_threshold() if threshold is None else threshold
        self.device = device or hf_rerank_device()
        self.fallback = PerceptualVisualVerifier()

    @property
    def name(self) -> str:
        return "hf_cross_encoder_verifier"

    @property
    def sees_images(self) -> bool:
        return False

    def _model(self) -> Any:
        return load_cross_encoder(self.model_name, self.device)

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
        """Like `process_batch`, plus a user-facing warning when the model could not be used."""
        items = list(items)
        if not items:
            return [], None
        results: List[Optional[VLMVerificationRecord]] = [None] * len(items)
        passages = [build_passage(it.ocr_context, it.asr_context) for it in items]
        scored = [i for i, p in enumerate(passages) if p]

        warning = None
        if scored:
            try:
                logits = await asyncio.to_thread(self._score, raw_prompt, [passages[i] for i in scored])
                for i, logit in zip(scored, logits):
                    results[i] = self._record(_sigmoid(float(logit)))
                logger.info(f"[HF Reranker] model={self.model_name} scored {len(scored)} candidate(s) in 1 call")
            except Exception as exc:
                logger.warning(f"[HF Reranker] Falling back to the local check: {type(exc).__name__}: {str(exc)[:160]}")
                warning = ("The local Hugging Face model could not be used; "
                           "a basic text check was used for these results instead.")

        missing = [i for i, rec in enumerate(results) if rec is None]
        if missing:
            records = await self.fallback.process_batch([items[i] for i in missing], raw_prompt)
            for i, rec in zip(missing, records):
                results[i] = rec
        return results, warning  # type: ignore[return-value]

    def _score(self, raw_prompt: str, passages: List[str]) -> List[float]:
        return list(self._model().predict([(raw_prompt, p) for p in passages], show_progress_bar=False))

    def _record(self, relevance: float) -> VLMVerificationRecord:
        keep = relevance >= self.threshold
        verdict = ("the slide text and speech answer the query" if keep
                   else "the slide text and speech do not answer the query")
        return VLMVerificationRecord(
            is_verified=keep,
            adjusted_confidence=round(min(MAX_CONFIDENCE, max(MIN_CONFIDENCE, relevance)), 4),
            reason=f"Hugging Face {self.model_name}: relevance {relevance:.2f} "
                   f"(threshold {self.threshold:.2f}), {verdict}."[:500],
        )
