"""
OCR helper module ported from callmelucian's OCR branches
(`origin/ocr-dev`: src/ocr/online_ocr.py, src/ocr/benchmark/runners/run.py;
`main` / `origin/final-report`: backend/app/pipeline/ingestion/ocr.py, orchestrator.py).

Adds 480p keyframe downscaling (matching callmelucian's benchmark finding that 480p
preserves accuracy while cutting CPU inference latency), dHash64 near-duplicate
slide reuse, and slide-local vocabulary / hotword extraction for ASR biasing.
"""
from __future__ import annotations

import inspect
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set, Tuple, Union

import cv2
import numpy as np

V6_DET = "PP-OCRv6_small_det"
V6_REC = "PP-OCRv6_small_rec"

_MATH_RE = re.compile(r"\$\$(.+?)\$\$|\\\[(.+?)\\\]|\$(.+?)\$|\\\((.+?)\\\)", re.S)
_LATEX_COMMAND_RE = re.compile(r"\\([A-Za-z]+)")
_LATEX_LAYOUT_COMMANDS = {
    "left", "right", "big", "bigl", "bigr", "Big", "Bigl", "Bigr",
    "mathrm", "mathbf", "mathit", "mathcal", "mathbb", "boldsymbol",
    "text", "textrm", "textbf", "operatorname", "displaystyle",
    "begin", "end", "quad", "qquad", "array", "aligned", "hspace", "vspace",
}

_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "been", "being", "but", "by",
    "can", "could", "did", "do", "does", "done", "each", "for", "from", "had",
    "has", "have", "he", "her", "here", "him", "his", "how", "i", "if", "in",
    "into", "is", "it", "its", "just", "may", "might", "more", "most", "must",
    "my", "no", "not", "now", "of", "on", "one", "only", "or", "other", "our",
    "out", "over", "own", "same", "she", "should", "so", "some", "such", "than",
    "that", "the", "their", "them", "then", "there", "these", "they", "this",
    "those", "through", "to", "too", "under", "up", "use", "used", "using",
    "very", "was", "we", "were", "what", "when", "where", "which", "while",
    "who", "will", "with", "would", "you", "your",
    # Common presentation transition / filler words that should not pollute hotwords
    "additionally", "meanwhile", "interestingly", "notably", "however", "therefore",
    "furthermore", "including", "especially", "particularly", "significant",
    "significantly", "various", "several", "many", "modern", "critical", "latest",
    "innovative", "innovations", "evolution", "solutions", "essentials", "products",
    "consider", "ensure", "provide", "allows", "features", "feature", "example",
    "during", "throughout", "within", "without", "across", "among", "between",
}


@dataclass
class SlideOCRResult:
    """Structured OCR output for a single slide/keyframe."""
    plain_text: str
    formulas: List[str] = field(default_factory=list)
    formula_words: str = ""
    combined_text: str = ""
    hotwords: str = ""
    vocab_terms: List[str] = field(default_factory=list)
    elapsed_s: float = 0.0
    orig_shape: Tuple[int, int] = (0, 0)      # (width, height)
    resized_shape: Tuple[int, int] = (0, 0)   # (width, height)
    reused_from: Optional[int] = None


def split_math_markdown(md: str) -> Tuple[str, List[str]]:
    """Ported from callmelucian: split PP-StructureV3 Markdown into (plain text, [LaTeX formulas])."""
    formulas: List[str] = []

    def _grab(m: re.Match) -> str:
        extracted = next((g for g in m.groups() if g is not None), "")
        cleaned = extracted.strip()
        if cleaned:
            formulas.append(cleaned)
        return " "

    text = _MATH_RE.sub(_grab, md or "")
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"^\s{0,3}#{1,6}\s*", "", text, flags=re.M)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n", text).strip()
    return text, formulas


def latex_to_search_text(latex: str) -> str:
    """Ported from callmelucian: convert LaTeX formula into plain searchable symbol words."""
    words = _LATEX_COMMAND_RE.sub(
        lambda m: " " if m.group(1) in _LATEX_LAYOUT_COMMANDS else f" {m.group(1)} ",
        latex or "",
    )
    words = re.sub(r"[^\w]+|_", " ", words)
    return " ".join(words.split())


def formula_search_text(formulas: List[str]) -> str:
    """Ported from callmelucian: deduplicated plain words for a slide's LaTeX formulas."""
    seen: List[str] = []
    for f in formulas:
        f = (f or "").strip()
        if f and f not in seen:
            seen.append(f)
    return " ".join(w for w in (latex_to_search_text(f) for f in seen) if w)


def resize_max_480p(
    image: Union[str, Path, np.ndarray],
    max_width: int = 854,
    max_height: int = 480,
) -> Tuple[np.ndarray, Tuple[int, int], Tuple[int, int]]:
    """
    Load an image/frame and downscale proportionally so width <= 854 and height <= 480 (480p).
    Returns (bgr_array, (orig_w, orig_h), (new_w, new_h)).
    """
    if isinstance(image, (str, Path)):
        img = cv2.imread(str(image), cv2.IMREAD_COLOR)
        if img is None:
            raise FileNotFoundError(f"Could not read image: {image}")
    elif isinstance(image, np.ndarray):
        img = image
    else:
        raise TypeError(f"Unsupported image input: {type(image)}")

    h, w = img.shape[:2]
    orig_shape = (w, h)
    scale = min(max_width / max(1, w), max_height / max(1, h), 1.0)
    if scale < 1.0:
        new_w = max(1, int(round(w * scale)))
        new_h = max(1, int(round(h * scale)))
        img = cv2.resize(img, (new_w, new_h), interpolation=cv2.INTER_AREA)
    else:
        new_w, new_h = w, h
    return img, orig_shape, (new_w, new_h)


def dhash64_array(bgr_frame: np.ndarray) -> str:
    """64-bit difference hash as 16 hex chars (ported from segmenter.py / ndhuy)."""
    gray = cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2GRAY)
    small = cv2.resize(gray, (9, 8), interpolation=cv2.INTER_AREA)
    bits = (small[:, 1:] > small[:, :-1]).flatten()
    return f"{int(''.join('1' if b else '0' for b in bits), 2):016x}"


def dhash64_path(img_path: Union[str, Path]) -> str:
    """Compute dHash64 directly from an image path."""
    img = cv2.imread(str(img_path), cv2.IMREAD_COLOR)
    if img is None:
        return "0" * 16
    return dhash64_array(img)


def _hamming_hex(h1: str, h2: str) -> int:
    return (int(h1, 16) ^ int(h2, 16)).bit_count()


def plan_ocr_reuse(keyframe_hashes: List[Optional[str]], max_bits: int = 4) -> List[Optional[int]]:
    """Ported from callmelucian's orchestrator.py: reuse previous slide OCR when dHash64 distance <= max_bits."""
    plan: List[Optional[int]] = [None] * len(keyframe_hashes)
    if max_bits < 0:
        return plan
    for i in range(1, len(keyframe_hashes)):
        prev, cur = keyframe_hashes[i - 1], keyframe_hashes[i]
        if not prev or not cur:
            continue
        try:
            if _hamming_hex(prev, cur) <= max_bits:
                plan[i] = plan[i - 1] if plan[i - 1] is not None else i - 1
        except (ValueError, TypeError):
            continue
    return plan


def extract_slide_vocab(ocr_text: str, formulas: Optional[List[str]] = None) -> List[str]:
    """
    Extract deduplicated domain/content terms from slide OCR + formula words.
    Preserves original casing for hotwords and prioritizes rare/technical terms.
    """
    raw_text = ocr_text or ""
    if formulas:
        raw_text = f"{raw_text} {formula_search_text(formulas)}".strip()

    # Capture hyphenated/alphanumeric terms (e.g., VGG-19, ReLU, GPT-4o, 3x3) and standard words
    candidates = re.findall(r"[A-Za-z0-9][A-Za-z0-9\-\.\+]{1,35}", raw_text)
    scored: Dict[str, Tuple[int, str]] = {}
    order: List[str] = []

    for tok in candidates:
        cleaned = tok.strip(".,;:!?()[]{}\"'")
        if len(cleaned) < 2:
            continue
        low = cleaned.lower()
        if low in _STOPWORDS or low.isdigit():
            continue

        # Priority: acronyms/mixed-case/digits > capitalized > longer words > short common words
        score = 0
        if any(c.isdigit() for c in cleaned) and any(c.isalpha() for c in cleaned):
            score += 4
        if sum(1 for c in cleaned if c.isupper()) >= 2:
            score += 4
        elif cleaned[0].isupper():
            score += 2
        if "-" in cleaned or "_" in cleaned:
            score += 2
        if len(cleaned) >= 7:
            score += 2
        elif len(cleaned) >= 5:
            score += 1

        if low not in scored:
            scored[low] = (score, cleaned)
            order.append(low)
        elif score > scored[low][0]:
            scored[low] = (score, cleaned)

    # Sort descending by technical salience, stable by appearance order
    idx_map = {k: i for i, k in enumerate(order)}
    ranked = sorted(order, key=lambda k: (-scored[k][0], idx_map[k]))
    return [scored[k][1] for k in ranked]


def extract_slide_hotwords(
    ocr_text: str,
    formulas: Optional[List[str]] = None,
    max_terms: int = 10,
) -> str:
    """Build a compact comma-separated hotword string well under Whisper's ~223-token prompt limit."""
    terms = extract_slide_vocab(ocr_text, formulas)[:max_terms]
    return ", ".join(terms)


def _filter_supported_kwargs(fn: Any, kwargs: Dict[str, Any]) -> Dict[str, Any]:
    """Only forward kwargs accepted by fn (safely handles PaddleOCR API differences)."""
    try:
        params = inspect.signature(fn).parameters
        if any(p.kind is inspect.Parameter.VAR_KEYWORD for p in params.values()):
            return kwargs
        return {k: v for k, v in kwargs.items() if k in params}
    except (TypeError, ValueError):
        return {}


class CallmelucianOCRHelper:
    """
    Reusable helper wrapping callmelucian's PaddleOCR engines with 480p downscaling.

    Modes:
      - "fast_text": PP-OCRv6 small det+rec (text only, lightest on CPU: ~1.8s/slide @ 480p)
      - "structure": PP-StructureV3 (PP-OCRv6 small + layout + PP-FormulaNet_plus-S @ 480p)
    """

    def __init__(
        self,
        mode: str = "fast_text",
        formula_model: str = "S",
        device: str = "cpu",
        cpu_threads: Optional[int] = None,
        max_width: int = 854,
        max_height: int = 480,
    ) -> None:
        self.mode = mode.strip().lower()
        if self.mode not in ("fast_text", "structure"):
            raise ValueError(f"Unsupported OCR mode '{mode}'. Choose 'fast_text' or 'structure'.")
        self.formula_model = formula_model.strip().upper()
        self.device = device
        self.cpu_threads = cpu_threads
        self.max_width = max_width
        self.max_height = max_height
        self._engine: Any = None
        self.load_time_s: float = 0.0

    @property
    def is_loaded(self) -> bool:
        return self._engine is not None

    def load(self) -> float:
        """Load the OCR engine once and return cold-load time in seconds."""
        if self._engine is not None:
            return 0.0

        t0 = time.perf_counter()
        common_kwargs: Dict[str, Any] = {
            "text_detection_model_name": V6_DET,
            "text_recognition_model_name": V6_REC,
            "use_doc_orientation_classify": False,
            "use_doc_unwarping": False,
            "use_textline_orientation": False,
            "device": self.device,
        }
        if self.cpu_threads is not None:
            common_kwargs["cpu_threads"] = int(self.cpu_threads)

        if self.mode == "fast_text":
            from paddleocr import PaddleOCR
            kw = _filter_supported_kwargs(PaddleOCR.__init__, common_kwargs)
            self._engine = PaddleOCR(**kw)
        else:
            from paddleocr import PPStructureV3
            struct_kwargs = {
                **common_kwargs,
                "formula_recognition_model_name": f"PP-FormulaNet_plus-{self.formula_model}",
                "use_seal_recognition": False,
                "use_chart_recognition": False,
            }
            kw = _filter_supported_kwargs(PPStructureV3.__init__, struct_kwargs)
            self._engine = PPStructureV3(**kw)

        self.load_time_s = round(time.perf_counter() - t0, 4)
        return self.load_time_s

    def extract_slide(
        self,
        image: Union[str, Path, np.ndarray],
        max_hotwords: int = 10,
    ) -> SlideOCRResult:
        """Downscale image to <=480p and run callmelucian's OCR + formula parsing."""
        if not self.is_loaded:
            self.load()

        img_480, orig_shape, resized_shape = resize_max_480p(
            image, max_width=self.max_width, max_height=self.max_height
        )

        t0 = time.perf_counter()
        raw_res = self._engine.predict(img_480)[0]
        elapsed = round(time.perf_counter() - t0, 4)

        if self.mode == "fast_text":
            res_json = getattr(raw_res, "json", {}) or {}
            rec_texts = (res_json.get("res") or res_json).get("rec_texts") or []
            plain_text = "\n".join(str(t).strip() for t in rec_texts if str(t).strip())
            formulas: List[str] = []
            formula_words = ""
        else:
            raw_md = getattr(raw_res, "markdown", "")
            if isinstance(raw_md, dict):
                raw_md = raw_md.get("markdown_texts", "")
            plain_text, formulas = split_math_markdown(str(raw_md or ""))
            formula_words = formula_search_text(formulas)

        combined = f"{plain_text} {formula_words}".strip() if formula_words else plain_text
        vocab = extract_slide_vocab(plain_text, formulas)
        hotwords = ", ".join(vocab[:max_hotwords])

        return SlideOCRResult(
            plain_text=plain_text,
            formulas=formulas,
            formula_words=formula_words,
            combined_text=combined,
            hotwords=hotwords,
            vocab_terms=vocab,
            elapsed_s=elapsed,
            orig_shape=orig_shape,
            resized_shape=resized_shape,
        )

    def extract_slides_batch(
        self,
        images: List[Union[str, Path, np.ndarray]],
        reuse_hashes: Optional[List[Optional[str]]] = None,
        progress_cb: Optional[Callable[[int, int, SlideOCRResult], None]] = None,
    ) -> List[SlideOCRResult]:
        """Run OCR across slide keyframes with dHash64 reuse + progress callback."""
        if not self.is_loaded:
            self.load()

        reuse_plan = (
            plan_ocr_reuse(reuse_hashes) if reuse_hashes is not None else [None] * len(images)
        )
        results: List[SlideOCRResult] = []
        total = len(images)

        for i, img in enumerate(images):
            src_idx = reuse_plan[i]
            if src_idx is not None and src_idx < len(results):
                prev = results[src_idx]
                out = SlideOCRResult(
                    plain_text=prev.plain_text,
                    formulas=list(prev.formulas),
                    formula_words=prev.formula_words,
                    combined_text=prev.combined_text,
                    hotwords=prev.hotwords,
                    vocab_terms=list(prev.vocab_terms),
                    elapsed_s=0.0,
                    orig_shape=prev.orig_shape,
                    resized_shape=prev.resized_shape,
                    reused_from=src_idx,
                )
            else:
                out = self.extract_slide(img)

            results.append(out)
            if progress_cb is not None:
                progress_cb(i + 1, total, out)

        return results
