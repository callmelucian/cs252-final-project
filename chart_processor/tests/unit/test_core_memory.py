"""Unit tests for core VRAM management and memory guardrails."""

import pytest
from chart_processor.core.memory import (
    setup_vram_guardrail,
    clear_cuda_cache,
    get_vram_status,
)


def test_vram_guardrail_fraction_bounds():
    """Verify that VRAM fraction cap clamps within safe limits [0.10, 0.90]."""
    # Overly high fraction clamped to 0.90
    res_high = setup_vram_guardrail(device_id=0, fraction=0.99)
    if res_high.get("cuda_available"):
        assert res_high["fraction"] == 0.90

    # Overly low fraction clamped to 0.10
    res_low = setup_vram_guardrail(device_id=0, fraction=0.01)
    if res_low.get("cuda_available"):
        assert res_low["fraction"] == 0.10


def test_vram_guardrail_default_70_percent():
    """Verify that default 70% VRAM cap is accurately computed."""
    res = setup_vram_guardrail(device_id=0, fraction=0.70)
    if res.get("cuda_available"):
        assert res["fraction"] == 0.70
        assert res["capped_mb"] == pytest.approx(res["total_mb"] * 0.70, rel=1e-3)


def test_clear_cuda_cache_runs_without_exception():
    """Verify that cache clearing runs safely whether on CPU or CUDA."""
    clear_cuda_cache()


def test_get_vram_status_schema():
    """Verify get_vram_status returns dict with expected float keys."""
    status = get_vram_status(device_id=0)
    assert "allocated_mb" in status
    assert "reserved_mb" in status
    assert "max_allocated_mb" in status
    assert isinstance(status["allocated_mb"], float)
