"""Find sustained topic changes in time-aligned evidence using sparse TF-IDF."""

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from math import ceil, isfinite, log, sqrt

from app.core.text_tokenizer import tokenize

from .schemas import Chapter, KeyMoment, Source

WINDOW_SECONDS = 15
CONTEXT_WINDOWS = 8
MIN_CHAPTER_SECONDS = 75
SECONDS_PER_CHAPTER_BUDGET = 180
MAX_AUTO_CHAPTERS = 20
MAX_MOMENTS = 2


@dataclass(frozen=True)
class Evidence:
    time: float
    text: str
    source: Source
    heading: str = ""
    segment_id: str | None = None
    end_time: float | None = None


def content_words(text: str) -> list[str]:
    return [term for term in tokenize(text) if any(letter.isalpha() for letter in term)]


def _cosine(left: Counter[str], right: Counter[str], idf: dict[str, float]) -> float:
    if not left or not right:
        return 0.0
    a = {term: (1 + log(count)) * idf[term] for term, count in left.items()}
    b = {term: (1 + log(count)) * idf[term] for term, count in right.items()}
    numerator = sum(weight * b.get(term, 0) for term, weight in a.items())
    return numerator / sqrt(sum(w * w for w in a.values()) * sum(w * w for w in b.values()))


def _cohesion(windows: list[Counter[str]], idf: dict[str, float]) -> float:
    middle = len(windows) // 2
    return _cosine(sum(windows[:middle], Counter()), sum(windows[middle:], Counter()), idf)


def _find_boundaries(windows: list[Counter[str]], first_times: dict[int, float], duration: float) -> list[float]:
    document_frequency = Counter(term for window in windows for term in window)
    occupied = sum(bool(window) for window in windows)
    idf = {term: 1 + log((1 + occupied) / (1 + frequency)) for term, frequency in document_frequency.items()}
    scores: dict[int, float] = {}
    for index in range(1, len(windows)):
        before = windows[max(0, index - CONTEXT_WINDOWS):index]
        after = windows[index:index + CONTEXT_WINDOWS]
        # Silence or an isolated caption alone is weak evidence of a new subject.
        if not windows[index] or sum(bool(window) for window in before) < 2 or sum(bool(window) for window in after) < 2:
            continue
        left = sum(before, Counter())
        right = sum(after, Counter())
        if min(len(left), len(right)) < 4:
            continue
        similarity = _cosine(left, right, idf)
        left_cohesion = _cohesion(before, idf)
        right_cohesion = _cohesion(after, idf)
        # Rank the change against the local topic consistency, not against other
        # parts of the lecture, which may use the same domain vocabulary.
        contrast = (left_cohesion + right_cohesion) / 2 - similarity
        if similarity <= 0.60 and min(left_cohesion, right_cohesion) >= 0.07 and contrast >= 0.10:
            scores[index] = contrast

    starts = [0.0, duration]
    # The budget is an upper bound. A lecture can still have a single topic.
    limit = min(MAX_AUTO_CHAPTERS, ceil(duration / SECONDS_PER_CHAPTER_BUDGET))
    for index in sorted(scores, key=scores.__getitem__, reverse=True):
        if len(starts) - 1 >= limit:
            break
        time = first_times[index]
        if all(abs(time - other) >= MIN_CHAPTER_SECONDS for other in starts):
            starts.append(time)
    return sorted(starts)


def _preview(text: str, max_length: int) -> str:
    line = " ".join(text.split())
    if len(line) <= max_length:
        return line
    return line[:max_length - 1].rsplit(" ", 1)[0] + "…"


def _summarize(number: int, start: float, end: float, entries: list[Evidence]) -> Chapter:
    chapter_counts = Counter(term for entry in entries for term in content_words(entry.text))

    def relevance(entry: Evidence) -> float:
        terms = set(content_words(entry.heading or entry.text))
        if not terms:
            return 0.0
        return sum(chapter_counts[term] for term in terms) / sqrt(len(terms))

    headings = [entry for entry in entries if entry.heading]
    heading_cutoff = start + max(30, min(120, (end - start) / 4))
    early_headings = [entry for entry in headings if entry.time <= heading_cutoff]
    best_heading = max(early_headings or headings, key=relevance, default=None)
    title = _preview(best_heading.heading, 96) if best_heading else ""
    if not title:
        speech = next((entry for entry in entries if entry.source == "speech" and len(content_words(entry.text)) >= 4), None)
        title = _preview(speech.text, 80) if speech else f"Chapter {number}"

    moments: list[KeyMoment] = []
    seen: set[str] = set()
    for entry in sorted(entries, key=relevance, reverse=True):
        text = _preview(entry.heading or entry.text, 145)
        if len(set(content_words(text))) < 2 or text.casefold() in seen:
            continue
        if any(
            abs(moment.time - entry.time) < 12 or
            (entry.segment_id is not None and moment.segment_id == entry.segment_id)
            for moment in moments
        ):
            continue
        moments.append(KeyMoment(
            time=entry.time, text=text, source=entry.source, segment_id=entry.segment_id,
            end_time=min(entry.end_time, end) if entry.end_time is not None else None,
        ))
        seen.add(text.casefold())
        if len(moments) == MAX_MOMENTS:
            break
    return Chapter(title=title, start=start, end=end, moments=sorted(moments, key=lambda item: item.time))


def build_chapters(evidence: list[Evidence], duration: float, progress: Callable[[int, str], None]) -> list[Chapter]:
    if not isfinite(duration) or duration <= 0:
        return []
    usable = sorted(
        (entry for entry in evidence if 0 <= entry.time < duration and len(set(content_words(entry.text))) >= 2),
        key=lambda entry: entry.time,
    )
    if not usable:
        return []

    # A longer time window keeps memory bounded for unusually long videos.
    step = max(WINDOW_SECONDS, ceil(duration / 3_600))
    windows: list[Counter[str]] = [Counter() for _ in range(ceil(duration / step))]
    first_times: dict[int, float] = {}
    seen_slides: set[tuple[int, str]] = set()
    for entry in usable:
        index = int(entry.time // step)
        if entry.source == "slide":
            signature = (index, " ".join(entry.text.casefold().split()))
            if signature in seen_slides:
                continue
            seen_slides.add(signature)
        windows[index].update(content_words(entry.text))
        first_times.setdefault(index, entry.time)

    progress(50, "Comparing adjacent topics…")
    boundaries = _find_boundaries(windows, first_times, duration)
    progress(78, "Selecting titles and key moments…")
    chapters: list[Chapter] = []
    entry_index = 0
    for number, (start, end) in enumerate(zip(boundaries, boundaries[1:]), start=1):
        first = entry_index
        while entry_index < len(usable) and usable[entry_index].time < end:
            entry_index += 1
        chapters.append(_summarize(number, start, end, usable[first:entry_index]))
    return chapters
