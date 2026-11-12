"""
Abstract base class and default implementation for Module 2: Automated Speech Recognition (ASR) Engine.
"""
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Optional, List, Union
import numpy as np

from app.pipeline.base import BasePipelineStage
from app.schemas.pipeline import ASRResultRecord, TimedWordRecord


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
    Default speech-to-text engine.
    Teammates can swap this with Faster-Whisper, PhoWhisper, or Whisper.cpp.
    """

    async def process(
        self,
        audio_input: Union[str, Path, np.ndarray],
        language: Optional[str] = None,
    ) -> ASRResultRecord:
        # Aggregate full transcripts and timed words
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
