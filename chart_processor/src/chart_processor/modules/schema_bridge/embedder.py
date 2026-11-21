"""Dense embedding generator for searchable chart text."""

from __future__ import annotations

import logging
from typing import List, Optional
import numpy as np

logger = logging.getLogger(__name__)


class ChartEmbedder:
    """Generates 384-dimensional dense vectors using BAAI/bge-small-en-v1.5 or fallback."""

    def __init__(
        self,
        model_name: str = "BAAI/bge-small-en-v1.5",
        device: str = "cpu",
    ):
        self.model_name = model_name
        self.device = device
        self._model = None
        self._tokenizer = None

    def embed_text(self, text: str) -> List[float]:
        """Generate embedding vector for the text string."""
        if not text:
            return [0.0] * 384

        try:
            import torch
            from transformers import AutoModel, AutoTokenizer

            if self._model is None:
                try:
                    self._tokenizer = AutoTokenizer.from_pretrained(self.model_name, local_files_only=True)
                    self._model = AutoModel.from_pretrained(self.model_name, local_files_only=True)
                except Exception:
                    # Model not cached locally; return zero vector fallback immediately without blocking
                    return [0.0] * 384
                if self.device == "cuda" and torch.cuda.is_available():
                    self._model = self._model.to("cuda")

            inputs = self._tokenizer(text, padding=True, truncation=True, return_tensors="pt")
            if self.device == "cuda" and torch.cuda.is_available():
                inputs = {k: v.to("cuda") for k, v in inputs.items()}

            with torch.no_grad():
                outputs = self._model(**inputs)
                # CLS pooling
                embeddings = outputs.last_hidden_state[:, 0]
                norm_embeddings = torch.nn.functional.normalize(embeddings, p=2, dim=1)
                return norm_embeddings[0].cpu().tolist()

        except Exception as e:
            logger.debug(f"Transformer embedder unavailable ({e}); returning zero vector.")
            return [0.0] * 384
