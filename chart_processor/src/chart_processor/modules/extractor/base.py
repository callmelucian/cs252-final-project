"""Abstract base class for visual and data extraction engines."""

from __future__ import annotations

from abc import ABC, abstractmethod
from PIL import Image
from chart_processor.schemas.chart_data import ChartData


class BaseExtractor(ABC):
    """Abstract interface for extracting structured chart data from a cropped image."""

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
