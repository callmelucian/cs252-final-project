"""
Abstract base class and implementations for Module 2: Automated Speech Recognition (ASR) Engine.
Includes DefaultASREngine (mock baseline) and FasterWhisperASREngine (production faster-whisper).
"""
from __future__ import annotations

import logging
import os
import threading
import sys
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Callable, List, Optional, Union
import numpy as np

from app.pipeline.base import BasePipelineStage
from app.schemas.pipeline import ASRResultRecord, TimedWordRecord

logger = logging.getLogger(__name__)

MOCK_SPEECH_DATA = [
    {
        "full_transcript": "Welcome everyone to today's lecture. We will begin with an overview of deep convolutional neural network architectures.",
        "words": [
            {"word": "Welcome", "start": 0.5, "end": 0.9, "confidence": 0.99},
            {"word": "everyone", "start": 1.0, "end": 1.4, "confidence": 0.98},
            {"word": "to", "start": 1.5, "end": 1.6, "confidence": 0.99},
            {"word": "today's", "start": 1.7, "end": 2.1, "confidence": 0.97},
            {"word": "lecture.", "start": 2.2, "end": 2.7, "confidence": 0.98},
            {"word": "We", "start": 2.8, "end": 3.0, "confidence": 0.98},
            {"word": "will", "start": 3.1, "end": 3.3, "confidence": 0.99},
            {"word": "begin", "start": 3.4, "end": 3.8, "confidence": 0.97},
            {"word": "with", "start": 3.9, "end": 4.1, "confidence": 0.98},
            {"word": "an", "start": 4.2, "end": 4.3, "confidence": 0.99},
            {"word": "overview", "start": 4.4, "end": 5.0, "confidence": 0.96},
            {"word": "of", "start": 5.1, "end": 5.2, "confidence": 0.99},
            {"word": "deep", "start": 5.3, "end": 5.6, "confidence": 0.98},
            {"word": "convolutional", "start": 5.7, "end": 6.5, "confidence": 0.97},
            {"word": "neural", "start": 6.6, "end": 7.0, "confidence": 0.99},
            {"word": "network", "start": 7.1, "end": 7.5, "confidence": 0.98},
            {"word": "architectures.", "start": 7.6, "end": 8.5, "confidence": 0.97},
        ],
    },
    {
        "full_transcript": "AlexNet was a breakthrough in 2012. It used 8 learned layers with ReLU non-linearities and dropout to prevent overfitting.",
        "words": [
            {"word": "AlexNet", "start": 180.2, "end": 180.8, "confidence": 0.99},
            {"word": "was", "start": 180.9, "end": 181.1, "confidence": 0.98},
            {"word": "a", "start": 181.2, "end": 181.4, "confidence": 0.99},
            {"word": "breakthrough", "start": 181.5, "end": 182.2, "confidence": 0.96},
            {"word": "in", "start": 182.3, "end": 182.5, "confidence": 0.98},
            {"word": "2012.", "start": 182.6, "end": 183.2, "confidence": 0.97},
            {"word": "It", "start": 183.3, "end": 183.5, "confidence": 0.98},
            {"word": "used", "start": 183.6, "end": 184.0, "confidence": 0.96},
            {"word": "8", "start": 184.1, "end": 184.4, "confidence": 0.97},
            {"word": "layers", "start": 184.5, "end": 185.0, "confidence": 0.97},
        ],
    },
    {
        "full_transcript": "Now looking at VGG, the key insight was using very small 3 by 3 convolutional filters throughout 19 layers.",
        "words": [
            {"word": "Now", "start": 360.5, "end": 360.8, "confidence": 0.98},
            {"word": "looking", "start": 360.9, "end": 361.3, "confidence": 0.97},
            {"word": "at", "start": 361.4, "end": 361.5, "confidence": 0.99},
            {"word": "VGG,", "start": 361.6, "end": 362.2, "confidence": 0.98},
            {"word": "the", "start": 362.3, "end": 362.5, "confidence": 0.99},
            {"word": "key", "start": 362.6, "end": 362.9, "confidence": 0.97},
            {"word": "insight", "start": 363.0, "end": 363.5, "confidence": 0.96},
            {"word": "was", "start": 363.6, "end": 363.8, "confidence": 0.98},
            {"word": "using", "start": 363.9, "end": 364.3, "confidence": 0.97},
            {"word": "filters.", "start": 364.4, "end": 365.0, "confidence": 0.95},
        ],
    },
    {
        "full_transcript": "GoogLeNet introduced the Inception module with 1x1 convolutions for dimensionality reduction before expensive operations.",
        "words": [
            {"word": "GoogLeNet", "start": 540.5, "end": 541.2, "confidence": 0.98},
            {"word": "introduced", "start": 541.3, "end": 541.8, "confidence": 0.96},
            {"word": "the", "start": 541.9, "end": 542.0, "confidence": 0.99},
            {"word": "Inception", "start": 542.1, "end": 542.8, "confidence": 0.97},
            {"word": "module.", "start": 542.9, "end": 543.5, "confidence": 0.96},
        ],
    },
    {
        "full_transcript": "Finally, ResNet solved the vanishing gradient problem in very deep networks using residual skip connections.",
        "words": [
            {"word": "Finally,", "start": 720.5, "end": 721.1, "confidence": 0.99},
            {"word": "ResNet", "start": 721.2, "end": 721.8, "confidence": 0.99},
            {"word": "solved", "start": 721.9, "end": 722.4, "confidence": 0.97},
            {"word": "the", "start": 722.5, "end": 722.6, "confidence": 0.99},
            {"word": "vanishing", "start": 722.7, "end": 723.3, "confidence": 0.96},
            {"word": "gradient", "start": 723.4, "end": 724.0, "confidence": 0.97},
            {"word": "problem.", "start": 724.1, "end": 724.8, "confidence": 0.97},
        ],
    },
]


# Default when ASR_MODEL is unset. distil-small.en (Distil-Whisper, 166M params) is about
# twice as fast as small on CPU with close English accuracy, but it only knows English,
# so any other ASR_LANGUAGE (or "auto") keeps the multilingual small model.
DEFAULT_ASR_MODEL_EN = "distil-small.en"
DEFAULT_ASR_MODEL_MULTILINGUAL = "small"


def default_asr_model() -> str:
    lang = os.getenv("ASR_LANGUAGE", "en").strip().lower()
    return DEFAULT_ASR_MODEL_EN if lang == "en" else DEFAULT_ASR_MODEL_MULTILINGUAL


def condition_on_previous_text(model_size: str) -> bool:
    """
    Whether each 30 s window is decoded with the previous window's text as a prompt.
    Distil-Whisper models were trained without that prompt: with it on, distil-small.en
    skipped whole passages and looped on a 4-minute lecture (227 of 449 words); with it
    off it matched small.en on 98% of words. So it is off for distil-* models and on
    (faster-whisper's default) otherwise. ASR_CONDITION_ON_PREVIOUS_TEXT overrides.
    """
    raw = os.getenv("ASR_CONDITION_ON_PREVIOUS_TEXT")
    if raw is not None and raw.strip():
        return raw.strip().lower() in ("1", "true", "yes", "on")
    return not model_size.strip().lower().startswith("distil")


def resolve_asr_device(requested: Optional[str] = None) -> str:
    """
    Resolve computation device for faster-whisper.
    Defaults to ASR_DEVICE env var or 'cuda'.
    Gracefully falls back to 'cpu' if 'cuda'/'gpu' is requested but unavailable.
    """
    dev = (requested or os.getenv("ASR_DEVICE", "cuda")).strip().lower()
    if dev in ("gpu", "cuda"):
        try:
            import ctranslate2
            if ctranslate2.get_cuda_device_count() > 0:
                return "cuda"
        except Exception:
            pass
        try:
            import torch
            if torch.cuda.is_available():
                return "cuda"
            logger.warning("CUDA/GPU requested for ASR but torch.cuda is not available. Falling back to CPU.")
            return "cpu"
        except ImportError:
            logger.warning("torch not found to verify CUDA. Falling back to CPU for ASR.")
            return "cpu"
    return "cpu"


_MODEL_LOAD_LOCK = threading.Lock()


class BaseASREngine(BasePipelineStage, ABC):
    """Contract: audio_input, language -> ASRResultRecord."""

    @property
    def name(self) -> str:
        return "asr_engine"

    @abstractmethod
    async def process(
        self,
        audio_input: Union[str, Path, np.ndarray],
        language: Optional[str] = None,
    ) -> ASRResultRecord:
        pass


class DefaultASREngine(BaseASREngine):
    """
    Default speech-to-text engine (mock baseline).
    Teammates can swap this with FasterWhisperASREngine or Whisper.cpp.
    """

    async def process(
        self,
        audio_input: Union[str, Path, np.ndarray],
        language: Optional[str] = None,
    ) -> ASRResultRecord:
        all_words: List[TimedWordRecord] = []
        transcript_parts: List[str] = []

        for item in MOCK_SPEECH_DATA:
            transcript_parts.append(item["full_transcript"])
            for w in item["words"]:
                all_words.append(
                    TimedWordRecord(
                        word=w["word"],
                        start=w["start"],
                        end=w["end"],
                        confidence=w["confidence"],
                    )
                )

        return ASRResultRecord(
            full_transcript=" ".join(transcript_parts),
            words=all_words,
        )


class FasterWhisperASREngine(BaseASREngine):
    """
    Production ASR engine powered by faster-whisper (CTranslate2).
    Extracts speech transcripts with word-level timestamps.
    Supports both audio files (.wav, .mp3) and video files (.mp4, .mkv) directly
    via PyAV's built-in audio decoders without requiring external ffmpeg CLI binaries.
    """

    def __init__(
        self,
        model_size: Optional[str] = None,
        device: Optional[str] = None,
    ) -> None:
        self._model_size = (model_size or os.getenv("ASR_MODEL") or default_asr_model()).strip()
        self._device = resolve_asr_device(device)
        self._model: Any = None
        self._cpu_threads: Optional[int] = None  # CPU threads the loaded model uses (None: library default)

    def _ensure_model(self, cpu_threads: Optional[int] = None) -> Any:
        """Load the model, or reload it on CPU when a job asks for another thread count
        (hardware effort level; CTranslate2 fixes the thread count at model creation)."""
        want = cpu_threads if (cpu_threads and self._device == "cpu") else None
        model = self._model
        if model is not None and (want is None or want == self._cpu_threads):
            return model
        # Two ingestion jobs can reach this at once; load the model only once.
        with _MODEL_LOAD_LOCK:
            if self._model is None or (want is not None and want != self._cpu_threads):
                if self._model is not None:
                    logger.info("Reloading faster-whisper with %d CPU threads (hardware effort changed).", want)
                self._load_model(want)
            return self._model

    def _load_model(self, cpu_threads: Optional[int] = None) -> None:

        # Preload PyTorch CUDA dynamic libraries and ensure Linux site-packages CUDA dirs are discoverable
        if self._device == "cuda":
            if sys.platform.startswith("linux"):
                try:
                    import site
                    for sp in site.getsitepackages():
                        for sub in ("nvidia/cublas/lib", "nvidia/cudnn/lib", "torch/lib"):
                            p = os.path.join(sp, *sub.split("/"))
                            if os.path.isdir(p) and p not in os.environ.get("LD_LIBRARY_PATH", ""):
                                cur = os.environ.get("LD_LIBRARY_PATH", "")
                                os.environ["LD_LIBRARY_PATH"] = f"{p}:{cur}" if cur else p
                except Exception:
                    pass
            try:
                import torch
            except ImportError:
                pass

        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise ImportError(
                "faster-whisper is required for real ASR processing. "
                "Install with: pip install faster-whisper>=1.0.0"
            ) from exc

        compute_type = "float16" if self._device == "cuda" else "int8"
        logger.info(
            "Initializing faster-whisper (model=%s, device=%s, compute=%s)...",
            self._model_size,
            self._device,
            compute_type,
        )
        thread_kwargs = {"cpu_threads": cpu_threads} if cpu_threads else {}
        try:
            self._model = WhisperModel(
                self._model_size,
                device=self._device,
                compute_type=compute_type,
                **(thread_kwargs if self._device == "cpu" else {}),
            )
            self._cpu_threads = cpu_threads if self._device == "cpu" else None
        except Exception as exc:
            if self._device == "cuda":
                logger.warning(
                    "Failed to initialize faster-whisper on CUDA (%s). Falling back to CPU int8...",
                    exc,
                )
                self._device = "cpu"
                self._model = WhisperModel(
                    self._model_size,
                    device="cpu",
                    compute_type="int8",
                    **thread_kwargs,
                )
                self._cpu_threads = cpu_threads
            else:
                raise

    async def process(
        self,
        audio_input: Union[str, Path, np.ndarray],
        language: Optional[str] = None,
        progress_callback: Optional[Callable[[float, Optional[float]], None]] = None,
        cpu_threads: Optional[int] = None,
    ) -> ASRResultRecord:
        """progress_callback(seconds_transcribed, total_seconds) is called per transcribed segment.
        cpu_threads: CPU threads for this job (hardware effort level); reloads the model if it differs."""
        model = self._ensure_model(cpu_threads)

        audio_target = str(audio_input) if isinstance(audio_input, (str, Path)) else audio_input

        # Default to "en" as requested, allowing override via parameter or env var
        target_lang = language or os.getenv("ASR_LANGUAGE", "en")
        if target_lang.lower() in ("auto", "none", ""):
            target_lang = None

        beam_size = int(os.getenv("ASR_BEAM_SIZE", "1"))
        vad_filter = os.getenv("ASR_VAD_FILTER", "1").lower() in ("1", "true", "yes")

        segments_iter, info = model.transcribe(
            audio_target,
            word_timestamps=True,
            language=target_lang,
            beam_size=beam_size,
            vad_filter=vad_filter,
            condition_on_previous_text=condition_on_previous_text(self._model_size),
        )

        words: List[TimedWordRecord] = []
        text_parts: List[str] = []

        total_s = float(getattr(info, "duration", 0.0) or 0.0) or None
        for segment in segments_iter:
            if progress_callback is not None:
                progress_callback(float(segment.end), total_s)
            txt = segment.text.strip()
            if txt:
                text_parts.append(txt)
            if segment.words:
                for w in segment.words:
                    token = w.word.strip()
                    if token:
                        words.append(
                            TimedWordRecord(
                                word=token,
                                start=round(float(w.start), 2),
                                end=round(float(w.end), 2),
                                confidence=round(float(w.probability), 3) if w.probability else 1.0,
                            )
                        )

        return ASRResultRecord(
            full_transcript=" ".join(text_parts),
            words=words,
        )
