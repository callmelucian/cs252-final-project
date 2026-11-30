"""Abstract base class for visual and data extraction engines."""

from __future__ import annotations

import logging
import os
from abc import ABC, abstractmethod
from PIL import Image
from chart_processor.core.exceptions import ExtractionError
from chart_processor.schemas.chart_data import ChartData

logger = logging.getLogger(__name__)

# Set to 1 to let extractors return their built-in sample output when the model
# weights are unavailable (tests and UI development only: the sample output does
# not describe the input image).
ALLOW_MOCK_ENV = "CHART_PROCESSOR_ALLOW_MOCK"


class BaseExtractor(ABC):
    """Abstract interface for extracting structured chart data from a cropped image."""

    offline_mode: bool = False
    _mock_warned: bool = False

    def mock_output_allowed(self) -> bool:
        """True when the caller opted in to sample output (offline_mode or CHART_PROCESSOR_ALLOW_MOCK=1)."""
        return bool(self.offline_mode) or os.getenv(ALLOW_MOCK_ENV, "0").lower() in ("1", "true", "yes")

    def require_mock_allowed(self, model_id: str) -> None:
        """
        Called when the model is unavailable. Raises ExtractionError unless sample output
        was explicitly allowed, so invented chart data never reaches the search index.
        """
        if not self.mock_output_allowed():
            raise ExtractionError(
                f"{type(self).__name__}: model '{model_id}' could not be loaded, so no chart data can be "
                f"extracted. Download the weights into the Hugging Face cache, or set {ALLOW_MOCK_ENV}=1 "
                "to use built-in sample output for tests (it does not describe the image)."
            )
        if not self._mock_warned:
            logger.warning(
                f"{type(self).__name__}: model '{model_id}' unavailable; returning built-in SAMPLE output "
                "that does not describe the input image."
            )
            self._mock_warned = True

    @abstractmethod
    def extract_chart_data(
        self,
        crop_image: Image.Image,
        figure_id: str = "fig_01",
    ) -> ChartData:
        """Analyze a cropped chart or diagram image and extract structured data.

        Args:
            crop_image: Bounded RGB PIL Image of the cropped chart region.
            figure_id: Unique figure identifier.

        Returns:
            ChartData object conforming to the Pydantic schema.
        """
        pass
