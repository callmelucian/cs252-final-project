"""Hardware and VRAM management for the Chart Processor pipeline.

Enforces a strict VRAM ceiling (default 70% = ~2,867 MB on an RTX 2050 4GB)
to protect system stability and avoid CUDA out-of-memory errors.
"""

from __future__ import annotations

import logging
import os
from typing import Dict, Any

logger = logging.getLogger(__name__)

# Ensure PyTorch memory allocator avoids fragmentation
if "PYTORCH_CUDA_ALLOC_CONF" not in os.environ:
    os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"


def setup_vram_guardrail(device_id: int = 0, fraction: float = 0.70) -> Dict[str, Any]:
    """Enforce a strict VRAM cap on the target CUDA device.

    Args:
        device_id: Target GPU device index (default 0).
        fraction: Fraction of total VRAM allocated to PyTorch (default 0.70).

    Returns:
        Dict containing device info, total MB, and hard cap MB.
    """
    try:
        import torch
    except ImportError:
        logger.warning("PyTorch not installed; skipping VRAM guardrail setup.")
        return {"device": "cpu", "cuda_available": False}

    if not torch.cuda.is_available():
        logger.info("CUDA not available; running in CPU mode.")
        return {"device": "cpu", "cuda_available": False}

    # Bounded fraction validation [0.10, 0.90]
    fraction = max(0.10, min(0.90, fraction))

    device_name = torch.cuda.get_device_name(device_id)
    total_mem_bytes = torch.cuda.get_device_properties(device_id).total_memory
    total_mem_mb = total_mem_bytes / (1024 ** 2)
    capped_mem_mb = total_mem_mb * fraction

    # Set hard ceiling
    torch.cuda.set_per_process_memory_fraction(fraction, device_id)

    logger.info(
        f"[VRAM Guardrail] GPU: {device_name} | Total VRAM: {total_mem_mb:.1f} MB | "
        f"Hard Cap ({fraction * 100:.0f}%): {capped_mem_mb:.1f} MB"
    )

    return {
        "device": device_name,
        "cuda_available": True,
        "device_id": device_id,
        "total_mb": total_mem_mb,
        "capped_mb": capped_mem_mb,
        "fraction": fraction,
    }


def clear_cuda_cache() -> None:
    """Clear cached memory from PyTorch's CUDA allocator and run garbage collection."""
    try:
        import gc
        import torch

        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception as e:
        logger.debug(f"Error during CUDA cache clearing: {e}")


def get_vram_status(device_id: int = 0) -> Dict[str, float]:
    """Retrieve current VRAM allocation and reserved memory in MB.

    Returns:
        Dict with 'allocated_mb', 'reserved_mb', 'max_allocated_mb'.
    """
    try:
        import torch

        if not torch.cuda.is_available():
            return {"allocated_mb": 0.0, "reserved_mb": 0.0, "max_allocated_mb": 0.0}

        return {
            "allocated_mb": torch.cuda.memory_allocated(device_id) / (1024 ** 2),
            "reserved_mb": torch.cuda.memory_reserved(device_id) / (1024 ** 2),
            "max_allocated_mb": torch.cuda.max_memory_allocated(device_id) / (1024 ** 2),
        }
    except Exception:
        return {"allocated_mb": 0.0, "reserved_mb": 0.0, "max_allocated_mb": 0.0}
