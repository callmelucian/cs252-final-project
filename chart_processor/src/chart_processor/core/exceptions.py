"""Custom exceptions for the Chart Processor pipeline."""


class ChartProcessorError(Exception):
    """Base exception for all Chart Processor pipeline errors."""
    pass


class VRAMExceededError(ChartProcessorError):
    """Raised when VRAM consumption exceeds configured hard budget."""
    pass


class DetectionError(ChartProcessorError):
    """Raised when chart/layout detection fails."""
    pass


class ExtractionError(ChartProcessorError):
    """Raised when VLM extraction fails or returns unparseable outputs."""
    pass


class SchemaValidationError(ChartProcessorError):
    """Raised when extracted JSON does not conform to the expected schema."""
    pass
