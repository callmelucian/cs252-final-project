"""
CPU ASR + 480p OCR-guided pipeline and evaluation metrics.

Implements strategies:
  - S2: faster-whisper tiny.en  (CPU int8, no OCR)
  - S1: faster-whisper base.en  (CPU int8, no OCR)
  - S3: tiny.en / base.en + 480p OCR hotwords
  - S4: tiny.en / base.en + 480p OCR phonetic/edit-distance post-correction
  - S5: tiny.en / base.en + 480p OCR hotwords + phonetic post-correction

Computes jiwer WER with Substitution / Deletion / Insertion (S/D/I) breakdown,
entity/keyword recall, OS Peak RSS RAM, and decomposed 60-minute runtime estimates.
"""
from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import cv2
import jiwer
import psutil
from rapidfuzz import fuzz

from asr_benchmark.ocr_helper import _STOPWORDS, CallmelucianOCRHelper, SlideOCRResult, dhash64_array

logger = logging.getLogger("asr_benchmark")

_COMMON_SKIP = _STOPWORDS | {
    "about", "after", "again", "also", "because", "before", "being", "between",
    "could", "every", "first", "found", "great", "having", "other", "should",
    "since", "small", "something", "still", "their", "there", "these", "thing",
    "think", "those", "three", "through", "under", "using", "where", "which",
    "while", "would", "years", "scored", "might", "know", "check", "work",
    "made", "makes", "make", "used", "uses", "keep", "fits", "found",
}


@dataclass
class WordItem:
    word: str
    start: float
    end: float
    probability: float


@dataclass
class VideoSlideSegment:
    index: int
    start_time: float
    end_time: float
    keyframe_path: Path
    keyframe_hash: str


@dataclass
class PatchRecord:
    old_text: str
    new_text: str
    score: float
    phonetic_match: bool
    word_prob: float


@dataclass
class RunMetrics:
    wer_pct: float
    sub_pct: float
    del_pct: float
    ins_pct: float
    ref_words: int
    hyp_words: int
    entity_recall_pct: Optional[float] = None
    entities_matched: int = 0
    entities_total: int = 0


def normalize_asr_text(text: str) -> str:
    """Standard ASR normalization: lowercase, fix spaced contractions, strip punctuation, collapse whitespace."""
    t = (text or "").lower()
    t = re.sub(r"\s+'(s|t|re|ve|ll|d|m)\b", r"'\1", t)
    t = re.sub(r"[^\w\s]", " ", t)
    return " ".join(t.split())


def compute_asr_metrics(
    ref_text: str,
    hyp_text: str,
    entities: Optional[Sequence[str]] = None,
) -> RunMetrics:
    """Compute WER + S/D/I via jiwer.process_words and optional entity recall."""
    ref_norm = normalize_asr_text(ref_text)
    hyp_norm = normalize_asr_text(hyp_text)

    if not ref_norm:
        return RunMetrics(
            wer_pct=0.0 if not hyp_norm else 100.0,
            sub_pct=0.0,
            del_pct=0.0,
            ins_pct=0.0 if not hyp_norm else 100.0,
            ref_words=0,
            hyp_words=len(hyp_norm.split()),
        )

    out = jiwer.process_words(ref_norm, hyp_norm)
    n_ref = max(1, out.hits + out.substitutions + out.deletions)

    ent_recall: Optional[float] = None
    ent_matched = 0
    ent_total = 0
    if entities:
        # Only score entities that actually appear in the normalized reference text
        valid_ents = []
        for e in entities:
            en = normalize_asr_text(e)
            if en and f" {en} " in f" {ref_norm} ":
                valid_ents.append(en)
        ent_total = len(valid_ents)
        if ent_total > 0:
            padded_hyp = f" {hyp_norm} "
            ent_matched = sum(1 for en in valid_ents if f" {en} " in padded_hyp)
            ent_recall = round(100.0 * ent_matched / ent_total, 2)

    return RunMetrics(
        wer_pct=round(out.wer * 100.0, 2),
        sub_pct=round(100.0 * out.substitutions / n_ref, 2),
        del_pct=round(100.0 * out.deletions / n_ref, 2),
        ins_pct=round(100.0 * out.insertions / n_ref, 2),
        ref_words=n_ref,
        hyp_words=len(hyp_norm.split()),
        entity_recall_pct=ent_recall,
        entities_matched=ent_matched,
        entities_total=ent_total,
    )


def phonetic_key(word: str) -> str:
    """
    Lightweight English phonetic skeleton (Metaphone-inspired) with zero external deps.
    Maps acoustically similar spellings (e.g. 'rayloo' and 'relu', 'vgg' and 'veejee') closer together.
    """
    w = re.sub(r"[^a-z0-9]", "", (word or "").lower())
    if not w:
        return ""
    # Expand isolated digits minimally so alphanumeric terms compare reasonably
    digit_map = {
        "0": "z", "1": "w", "2": "t", "3": "th", "4": "f",
        "5": "f", "6": "s", "7": "s", "8": "e", "9": "n",
    }
    w = "".join(digit_map.get(ch, ch) for ch in w)
    for src, dst in (
        ("tion", "shn"), ("sion", "shn"), ("ph", "f"), ("gh", ""),
        ("kn", "n"), ("wr", "r"), ("qu", "kw"), ("ck", "k"),
        ("sh", "x"), ("ch", "x"), ("th", "0"), ("ce", "se"), ("ci", "si"),
        ("cy", "sy"), ("ge", "je"), ("gi", "ji"), ("gy", "jy"),
    ):
        w = w.replace(src, dst)

    # Collapse adjacent duplicates, keep leading vowel, strip interior vowels
    out: List[str] = []
    for i, ch in enumerate(w):
        if i == 0 or ch not in "aeiouy":
            if not out or out[-1] != ch:
                out.append(ch)
    return "".join(out)


class PhoneticOCRCorrector:
    """
    Confidence-gated phonetic + edit-distance post-ASR corrector.
    Matches spoken unigrams/bigrams against slide OCR vocabulary without altering timestamps.
    """

    def __init__(
        self,
        high_prob_cutoff: float = 0.88,
        min_ratio_low_conf: float = 72.0,
        min_ratio_high_conf: float = 84.0,
        min_ratio_phonetic: float = 60.0,
    ) -> None:
        self.high_prob_cutoff = high_prob_cutoff
        self.min_ratio_low_conf = min_ratio_low_conf
        self.min_ratio_high_conf = min_ratio_high_conf
        self.min_ratio_phonetic = min_ratio_phonetic

    def correct_words(
        self,
        words: List[WordItem],
        slide_vocab: Sequence[str],
    ) -> Tuple[str, List[PatchRecord]]:
        """Patch misrecognized tokens against slide_vocab and return (patched_text, patches)."""
        if not words:
            return "", []

        # Build compact candidate glossary (keep domain/capitalized/longer terms; skip generic lowercase words)
        vocab: List[Tuple[str, str, str]] = []  # (orig, norm, phon)
        seen_norm: set[str] = set()
        for term in slide_vocab:
            norm = re.sub(r"[^a-z0-9]", "", term.lower())
            if len(norm) < 3 or norm in seen_norm or norm in _COMMON_SKIP:
                continue
            # Require either capitalization/digit/hyphen (proper noun/acronym) or length >= 6
            is_salient = term[0].isupper() or any(c.isdigit() for c in term) or "-" in term or len(norm) >= 6
            if not is_salient:
                continue
            seen_norm.add(norm)
            vocab.append((term, norm, phonetic_key(term)))

        if not vocab:
            return " ".join(w.word for w in words), []

        out_tokens: List[str] = []
        patches: List[PatchRecord] = []
        i = 0
        n = len(words)

        while i < n:
            matched_span = False
            # Try bigram first (catches split terms like "alex net" -> "AlexNet", "ray loo" -> "ReLU")
            if i + 1 < n:
                w1, w2 = words[i], words[i + 1]
                n1 = re.sub(r"[^a-z0-9]", "", w1.word.lower())
                n2 = re.sub(r"[^a-z0-9]", "", w2.word.lower())
                joined_raw = f"{w1.word} {w2.word}"
                joined_norm = n1 + n2
                avg_prob = min(w1.probability, w2.probability)
                # Guard: never swallow stopwords ("my Samsung", "and Huawei") or split two distinct vocab terms
                has_stopword = (n1 in _COMMON_SKIP) or (n2 in _COMMON_SKIP) or len(n1) < 2 or len(n2) < 2
                already_vocab = (n1 in seen_norm) or (n2 in seen_norm)
                if len(joined_norm) >= 4 and not has_stopword and (joined_norm in seen_norm or not already_vocab):
                    best = self._best_match(joined_norm, avg_prob, vocab, is_bigram=True)
                    if best is not None:
                        cand_orig, score, phon_hit = best
                        m_punct = re.search(r"([.,;:!?]+)$", w2.word)
                        suffix = m_punct.group(1) if m_punct else ""
                        out_tokens.append(f"{cand_orig}{suffix}")
                        patches.append(PatchRecord(joined_raw, cand_orig, score, phon_hit, avg_prob))
                        i += 2
                        matched_span = True

            if matched_span:
                continue

            cur = words[i]
            cur_norm = re.sub(r"[^a-z0-9]", "", cur.word.lower())
            if len(cur_norm) >= 4 and cur_norm not in seen_norm and cur_norm not in _COMMON_SKIP:
                best = self._best_match(cur_norm, cur.probability, vocab, is_bigram=False)
                if best is not None:
                    cand_orig, score, phon_hit = best
                    m_punct = re.search(r"([.,;:!?]+)$", cur.word)
                    suffix = m_punct.group(1) if m_punct else ""
                    out_tokens.append(f"{cand_orig}{suffix}")
                    patches.append(PatchRecord(cur.word, cand_orig, score, phon_hit, cur.probability))
                    i += 1
                    continue

            out_tokens.append(cur.word)
            i += 1

        return " ".join(out_tokens), patches

    def _best_match(
        self,
        spoken_norm: str,
        word_prob: float,
        vocab: List[Tuple[str, str, str]],
        is_bigram: bool = False,
    ) -> Optional[Tuple[str, float, bool]]:
        spoken_phon = phonetic_key(spoken_norm)
        best_cand: Optional[Tuple[str, float, bool]] = None
        best_score = -1.0

        for orig, v_norm, v_phon in vocab:
            if abs(len(spoken_norm) - len(v_norm)) > max(3, len(v_norm) // 2):
                continue

            ratio = float(fuzz.ratio(spoken_norm, v_norm))
            exact_phon = bool(spoken_phon and v_phon and spoken_phon == v_phon and len(spoken_phon) >= 2)
            phon_hit = exact_phon or bool(
                spoken_phon and v_phon and fuzz.ratio(spoken_phon, v_phon) >= 85.0
            )
            same_head = spoken_norm[0] == v_norm[0]

            if is_bigram and spoken_norm == v_norm:
                qualifies = True
            elif word_prob >= self.high_prob_cutoff:
                qualifies = (ratio >= self.min_ratio_high_conf) or (exact_phon and same_head and ratio >= 65.0)
            else:
                qualifies = (
                    (ratio >= self.min_ratio_low_conf)
                    or (phon_hit and ratio >= self.min_ratio_phonetic)
                    or (exact_phon and same_head and ratio >= 38.0)
                )

            if not qualifies:
                continue

            composite = ratio + (18.0 if exact_phon else (10.0 if phon_hit else 0.0))
            if composite > best_score:
                best_score = composite
                best_cand = (orig, round(ratio, 1), phon_hit)

        return best_cand


class CPUWhisperRunner:
    """Manages faster-whisper CPU int8 models with separate cold-load and steady-state inference timing."""

    def __init__(self, cpu_threads: int = 4) -> None:
        self.cpu_threads = int(cpu_threads)
        self._models: Dict[str, Any] = {}
        self.load_times: Dict[str, float] = {}

    def ensure_loaded(self, model_name: str) -> Tuple[Any, float]:
        if model_name in self._models:
            return self._models[model_name], 0.0

        from faster_whisper import WhisperModel
        t0 = time.perf_counter()
        model = WhisperModel(
            model_name,
            device="cpu",
            compute_type="int8",
            cpu_threads=self.cpu_threads,
        )
        load_s = round(time.perf_counter() - t0, 4)
        self._models[model_name] = model
        self.load_times[model_name] = load_s
        return model, load_s

    def transcribe(
        self,
        model_name: str,
        audio_input: Any,
        hotwords: Optional[str] = None,
        time_offset_s: float = 0.0,
    ) -> Tuple[str, List[WordItem], float, float]:
        """
        Transcribe a file Path or 16kHz float32 numpy slice on CPU int8 (beam_size=1, vad_filter=True).
        Returns (transcript, words, infer_seconds, cold_load_seconds).
        """
        model, cold_load_s = self.ensure_loaded(model_name)

        target = str(audio_input) if isinstance(audio_input, (str, Path)) else audio_input
        kwargs: Dict[str, Any] = {
            "language": "en",
            "beam_size": 1,
            "word_timestamps": True,
            "vad_filter": True,
        }
        if hotwords:
            kwargs["hotwords"] = hotwords

        t0 = time.perf_counter()
        segments_iter, _ = model.transcribe(target, **kwargs)

        text_parts: List[str] = []
        words: List[WordItem] = []
        for seg in segments_iter:
            txt = seg.text.strip()
            if txt:
                text_parts.append(txt)
            if seg.words:
                for w in seg.words:
                    tok = w.word.strip()
                    if tok:
                        words.append(
                            WordItem(
                                word=tok,
                                start=round(float(w.start) + time_offset_s, 3),
                                end=round(float(w.end) + time_offset_s, 3),
                                probability=max(0.0, min(1.0, float(w.probability or 1.0))),
                            )
                        )
        infer_s = round(time.perf_counter() - t0, 4)
        return " ".join(text_parts), words, infer_s, cold_load_s


def segment_video_480p(
    video_path: Path,
    keyframe_dir: Path,
    threshold: float = 8.0,
    min_scene_len_sec: float = 2.0,
    frame_skip: int = 12,
) -> Tuple[List[VideoSlideSegment], float]:
    """
    Run PySceneDetect ContentDetector (matching main's threshold=8.0) and save <=480p keyframes.
    Returns (segments, elapsed_seconds).
    """
    from scenedetect import ContentDetector, SceneManager, open_video

    keyframe_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()

    video = open_video(str(video_path))
    fps = float(video.frame_rate or 25.0)
    total_dur = float(video.duration.get_seconds())
    min_frames = max(1, int(round(min_scene_len_sec * fps)))

    sm = SceneManager()
    sm.add_detector(ContentDetector(threshold=threshold, min_scene_len=min_frames))
    sm.detect_scenes(video, frame_skip=max(0, int(frame_skip)))
    scene_list = sm.get_scene_list()

    if not scene_list:
        bounds = [(0.0, total_dur)]
    else:
        bounds = [(s[0].get_seconds(), s[1].get_seconds()) for s in scene_list]

    cap = cv2.VideoCapture(str(video_path))
    segments: List[VideoSlideSegment] = []

    for idx, (st, en) in enumerate(bounds, start=1):
        mid = st + (en - st) * 0.5
        cap.set(cv2.CAP_PROP_POS_MSEC, mid * 1000.0)
        ok, frame = cap.read()
        if not ok or frame is None:
            cap.set(cv2.CAP_PROP_POS_MSEC, st * 1000.0)
            ok, frame = cap.read()
        if not ok or frame is None:
            continue

        h, w = frame.shape[:2]
        scale = min(854 / max(1, w), 480 / max(1, h), 1.0)
        if scale < 1.0:
            frame = cv2.resize(
                frame,
                (max(1, int(round(w * scale))), max(1, int(round(h * scale)))),
                interpolation=cv2.INTER_AREA,
            )

        kf_path = keyframe_dir / f"slide_{idx:03d}.jpg"
        cv2.imwrite(str(kf_path), frame, [cv2.IMWRITE_JPEG_QUALITY, 90])
        h64 = dhash64_array(frame)
        segments.append(
            VideoSlideSegment(
                index=idx,
                start_time=round(st, 3),
                end_time=round(en, 3),
                keyframe_path=kf_path,
                keyframe_hash=h64,
            )
        )

    cap.release()
    elapsed = round(time.perf_counter() - t0, 4)
    return segments, elapsed


def current_rss_mb() -> float:
    """Return current OS resident set size (MB), capturing C++ CTranslate2/Paddle allocations."""
    return round(psutil.Process().memory_info().rss / (1024 * 1024), 1)


def estimate_60min_runtime(
    audio_dur_s: float,
    load_s: float,
    asr_s: float,
    post_s: float = 0.0,
    seg_s: float = 0.0,
    ocr_s: float = 0.0,
    unique_slides: int = 0,
    slides_per_60min: int = 40,
) -> Dict[str, Any]:
    """
    Decomposed linear runtime estimate for a 60-minute (3600s) lecture video:
      T_60 = T_load_once + 3600 * (RTF_seg + RTF_asr + RTF_post) + S_60 * t_per_slide
    """
    d = max(1e-6, audio_dur_s)
    rtf_seg = seg_s / d
    rtf_asr = asr_s / d
    rtf_post = post_s / d
    t_per_slide = (ocr_s / unique_slides) if unique_slides > 0 else 0.0

    est_seg_60 = rtf_seg * 3600.0
    est_asr_60 = rtf_asr * 3600.0
    est_post_60 = rtf_post * 3600.0
    est_ocr_60 = t_per_slide * slides_per_60min
    est_total_60_s = load_s + est_seg_60 + est_ocr_60 + est_asr_60 + est_post_60

    return {
        "rtf_asr": round(rtf_asr, 4),
        "rtf_seg": round(rtf_seg, 4),
        "t_per_slide_s": round(t_per_slide, 3),
        "est_60m_seg_s": round(est_seg_60, 1),
        "est_60m_ocr_40slides_s": round(est_ocr_60, 1),
        "est_60m_ocr_30_50slides_s": [round(t_per_slide * 30, 1), round(t_per_slide * 50, 1)],
        "est_60m_asr_s": round(est_asr_60, 1),
        "est_60m_post_s": round(est_post_60, 1),
        "est_60m_total_s": round(est_total_60_s, 1),
        "est_60m_total_min": round(est_total_60_s / 60.0, 2),
        "est_60m_total_min_range_30_50slides": [
            round((load_s + est_seg_60 + t_per_slide * 30 + est_asr_60 + est_post_60) / 60.0, 2),
            round((load_s + est_seg_60 + t_per_slide * 50 + est_asr_60 + est_post_60) / 60.0, 2),
        ],
    }
