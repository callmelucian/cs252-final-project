"""
Abstract interface base class for pipeline stages conforming to ADR specifications.
"""
from abc import ABC, abstractmethod
from typing import Any, Dict


class BasePipelineStage(ABC):
    """
    Abstract base class for all pluggable pipeline stages.
    Subclasses implement `name` and `process(...)`.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Human-readable stage identifier."""
        pass

    @abstractmethod
    async def process(self, *args: Any, **kwargs: Any) -> Any:
        """Execute stage processing conforming to modular input/output contracts."""
        pass
