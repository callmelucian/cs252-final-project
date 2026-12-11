"""
Per-search choice of the AI model that verifies results: "gemini", "claude", "hf_local" or "none".

"hf_local" is a free Hugging Face cross-encoder that runs on the server's own CPU (no key).
Model choices are only used when the server runs the real verifier (USE_REAL_VERIFIER=1);
a mock server stays offline whatever the request asks for.
"""
from typing import List, Optional

from app.pipeline.retrieval.claude_verifier import ClaudeVerifier, claude_api_key, claude_model
from app.pipeline.retrieval.hf_reranker import HuggingFaceRerankVerifier, hf_rerank_available, hf_rerank_model
from app.pipeline.retrieval.verifier import BaseVLMVerifier, FastVLMVerifier, PerceptualVisualVerifier

_claude: Optional[ClaudeVerifier] = None
_hf: Optional[HuggingFaceRerankVerifier] = None
_local = PerceptualVisualVerifier()


def select_verifier(configured: BaseVLMVerifier, provider: Optional[str]) -> BaseVLMVerifier:
    """`configured` is the server's own verifier; no provider means "use it" (Gemini when real)."""
    global _claude, _hf
    if provider is None or not isinstance(configured, FastVLMVerifier):
        return configured
    if provider == "none":
        return _local
    if provider == "claude":
        if _claude is None:
            _claude = ClaudeVerifier()
        return _claude
    if provider == "hf_local":
        if _hf is None:
            _hf = HuggingFaceRerankVerifier()
        return _hf
    return configured


def provider_options(configured: BaseVLMVerifier) -> List[dict]:
    """The choices the Settings screen offers, and whether each can be used on this server."""
    real = isinstance(configured, FastVLMVerifier)

    def option(pid: str, label: str, has_key: bool, model: Optional[str], key_name: str) -> dict:
        reason = None
        if not real:
            reason = "Server runs the mock verifier (USE_REAL_VERIFIER=0)"
        elif not has_key:
            reason = f"No {key_name} on the server"
        return {"id": pid, "label": label, "available": reason is None, "model": model, "unavailable_reason": reason}

    return [
        option("gemini", "Gemini", real and configured.sees_images,
               configured.models[0] if real else None, "GEMINI_API_KEY"),
        option("claude", "Claude Haiku", claude_api_key() is not None, claude_model(), "ANTHROPIC_API_KEY"),
        _hf_option(real),
        {"id": "none", "label": "None", "available": True, "model": None, "unavailable_reason": None},
    ]


def _hf_option(real: bool) -> dict:
    """Needs no key: only the real verifier and an installed sentence-transformers."""
    reason = None
    if not real:
        reason = "Server runs the mock verifier (USE_REAL_VERIFIER=0)"
    elif not hf_rerank_available():
        reason = "sentence-transformers is not installed on the server"
    return {"id": "hf_local", "label": "Local (Hugging Face)", "available": reason is None,
            "model": hf_rerank_model(), "unavailable_reason": reason}
