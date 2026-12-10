"""
Dataset preparation script for the <5-minute CPU ASR + 480p OCR benchmark.

Prepares deterministic, cached slices (< 5 min each) for:
  - Tier 1A: ymoslem/acl-6060 (eval split, ~3.5-4.0 min concatenated continuous WAV)
  - Tier 1B: sanchit-gandhi/tedlium-data (test split, ~3.5-4.0 min continuous WAV)
  - Tier 2A: RUIH/SlideASR-Bench (first 10 English clips = 245.2s / 4.09 min + slides)
  - Tier 2B/2C: LPMDataset / SlideSpeech (<=4.0 min real lecture video with manual EN subs)

Logs progress continuously and writes manifest.json + phase_1_datasets.json.
"""
from __future__ import annotations

import io
import json
import re
import subprocess
import sys
import tarfile
import time
import urllib.request
import wave
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import av
import numpy as np

DEFAULT_OUT_DIR = Path(__file__).resolve().parent.parent / "output" / "asr_benchmark"


def _log(msg: str) -> None:
    ts = time.strftime("%H:%M:%S")
    print(f"[{ts}] [PREPARE] {msg}", flush=True)


def _http_get_bytes(url: str, timeout: int = 30) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _decode_to_16k_mono_pcm(audio_bytes: bytes) -> Tuple[bytes, float]:
    """Decode arbitrary WAV/FLAC/MP3 bytes into 16kHz 16-bit mono PCM bytes + duration."""
    container = av.open(io.BytesIO(audio_bytes))
    resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
    pcm_chunks: List[bytes] = []
    total_samples = 0

    for frame in container.decode(audio=0):
        for resampled in resampler.resample(frame):
            arr = resampled.to_ndarray()
            # Ensure int16 mono 1D contiguous buffer
            pcm = np.asarray(arr, dtype=np.int16).reshape(-1)
            pcm_chunks.append(pcm.tobytes())
            total_samples += pcm.size

    for flushed in resampler.resample(None):
        arr = flushed.to_ndarray()
        pcm = np.asarray(arr, dtype=np.int16).reshape(-1)
        pcm_chunks.append(pcm.tobytes())
        total_samples += pcm.size

    container.close()
    raw_pcm = b"".join(pcm_chunks)
    return raw_pcm, total_samples / 16000.0


def _write_wav_16k(path: Path, pcm_bytes: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(pcm_bytes)


def _wav_duration(path: Path) -> float:
    with wave.open(str(path), "rb") as wf:
        return wf.getnframes() / float(wf.getframerate())


def prepare_hf_stream_slice(
    name: str,
    dataset_slug: str,
    split: str,
    text_field: str,
    out_dir: Path,
    target_min_s: float = 180.0,
    target_max_s: float = 250.0,
) -> Dict[str, Any]:
    """
    Download audio utterances from HuggingFace datasets-server up to ~3.5-4.0 min (< 5 min)
    and concatenate them into one continuous 16kHz mono WAV + reference transcript.
    """
    ds_dir = out_dir / "datasets" / name
    ds_dir.mkdir(parents=True, exist_ok=True)
    wav_path = ds_dir / f"{name}_slice.wav"
    ref_path = ds_dir / f"{name}_reference.txt"
    meta_path = ds_dir / f"{name}_meta.json"

    if wav_path.exists() and ref_path.exists() and meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        _log(f"[{name}] Cached slice found: {meta['num_clips']} clips, {meta['duration_s']:.1f}s")
        return meta

    t0 = time.perf_counter()
    _log(f"[{name}] Fetching metadata rows from Hugging Face ({dataset_slug}, split={split})...")
    all_rows: List[Dict[str, Any]] = []
    for offset in (0, 50):
        api_url = (
            f"https://datasets-server.huggingface.co/rows?"
            f"dataset={dataset_slug}&config=default&split={split}&offset={offset}&length=50"
        )
        payload = json.loads(_http_get_bytes(api_url, timeout=30).decode("utf-8"))
        all_rows.extend(r["row"] for r in payload.get("rows", []))

    pcm_parts: List[bytes] = []
    ref_parts: List[str] = []
    total_dur = 0.0
    used_clips = 0

    for idx, row in enumerate(all_rows):
        audio_info = row.get("audio") or []
        if not audio_info:
            continue
        src_url = audio_info[0].get("src")
        txt = str(row.get(text_field) or "").strip()
        if not src_url or not txt:
            continue

        raw_bytes = _http_get_bytes(src_url, timeout=30)
        pcm, dur = _decode_to_16k_mono_pcm(raw_bytes)
        if total_dur > 0 and (total_dur + dur) > target_max_s and total_dur >= target_min_s:
            break
        if (total_dur + dur) > 295.0:  # hard cap strictly < 5 min
            break

        # Insert 0.35s silence gap between utterances for natural VAD boundaries
        silence = b"\x00\x00" * int(16000 * 0.35)
        if pcm_parts:
            pcm_parts.append(silence)
            total_dur += 0.35

        pcm_parts.append(pcm)
        ref_parts.append(txt)
        total_dur += dur
        used_clips += 1

        if used_clips % 5 == 0 or total_dur >= target_min_s:
            _log(f"[{name}] Downloaded {used_clips} clips | cumulative duration = {total_dur:.1f}s")

        if total_dur >= target_min_s and total_dur >= 210.0:
            break

    _write_wav_16k(wav_path, b"".join(pcm_parts))
    ref_text = " ".join(ref_parts)
    ref_path.write_text(ref_text, encoding="utf-8")

    meta = {
        "name": name,
        "tier": "Tier 1",
        "source": dataset_slug.replace("%2F", "/"),
        "split": split,
        "num_clips": used_clips,
        "duration_s": round(total_dur, 2),
        "wav_path": str(wav_path),
        "ref_path": str(ref_path),
        "ref_words": len(ref_text.split()),
        "prep_elapsed_s": round(time.perf_counter() - t0, 2),
    }
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    _log(f"[{name}] Saved {used_clips} clips ({total_dur:.1f}s, {meta['ref_words']} ref words).")
    return meta


def prepare_slideasr_bench(out_dir: Path, num_clips: int = 10) -> Dict[str, Any]:
    """
    Download first `num_clips` English clips from RUIH/SlideASR-Bench (10 clips = 245.2s / 4.09 min).
    """
    ds_dir = out_dir / "datasets" / "slideasr_bench"
    audio_dir = ds_dir / "audio"
    slide_dir = ds_dir / "slides"
    meta_path = ds_dir / "slideasr_meta.json"
    audio_dir.mkdir(parents=True, exist_ok=True)
    slide_dir.mkdir(parents=True, exist_ok=True)

    if meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if len(meta.get("items", [])) == num_clips and all(Path(it["wav_path"]).exists() for it in meta["items"]):
            _log(f"[slideasr_bench] Cached slice found: {num_clips} clips, {meta['duration_s']:.1f}s")
            return meta

    t0 = time.perf_counter()
    _log("[slideasr_bench] Fetching SlideASR-S/test.jsonl from Hugging Face...")
    jsonl_url = "https://huggingface.co/datasets/RUIH/SlideASR-Bench/resolve/main/SlideASR-S/test.jsonl"
    lines = _http_get_bytes(jsonl_url, timeout=30).decode("utf-8").splitlines()
    en_rows = [json.loads(l) for l in lines if l.strip()]
    en_rows = [r for r in en_rows if r.get("language") == "English"][:num_clips]

    items: List[Dict[str, Any]] = []
    total_dur = 0.0
    base_hf = "https://huggingface.co/datasets/RUIH/SlideASR-Bench/resolve/main/SlideASR-S"

    for idx, row in enumerate(en_rows, start=1):
        uid = row["uniq_id"]
        wav_dst = audio_dir / f"{uid}.wav"
        jpg_dst = slide_dir / f"{uid}.jpg"

        if not wav_dst.exists():
            wav_dst.write_bytes(_http_get_bytes(f"{base_hf}/{row['audio']}", timeout=30))
        if not jpg_dst.exists():
            jpg_dst.write_bytes(_http_get_bytes(f"{base_hf}/{row['slide']}", timeout=30))

        dur = float(row.get("duration") or _wav_duration(wav_dst))
        total_dur += dur
        items.append({
            "uniq_id": uid,
            "duration_s": round(dur, 3),
            "wav_path": str(wav_dst),
            "slide_path": str(jpg_dst),
            "text": row["text"],
            "entity_list": row.get("entity_list") or [],
            "domain_label": row.get("domain_label", ""),
        })
        _log(f"[slideasr_bench] [{idx}/{len(en_rows)}] {uid} ({dur:.1f}s, {len(row.get('entity_list', []))} entities)")

    meta = {
        "name": "slideasr_bench",
        "tier": "Tier 2A",
        "source": "RUIH/SlideASR-Bench (SlideASR-S/test.jsonl)",
        "num_clips": len(items),
        "duration_s": round(total_dur, 2),
        "items": items,
        "prep_elapsed_s": round(time.perf_counter() - t0, 2),
    }
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    _log(f"[slideasr_bench] Saved {len(items)} English slide+audio pairs ({total_dur:.1f}s = {total_dur/60:.2f}m).")
    return meta


def _parse_srt_or_vtt_upto(sub_path: Path, max_sec: float) -> str:
    """Parse .srt or .vtt cues up to `max_sec` into plain reference text."""
    raw = sub_path.read_text(encoding="utf-8", errors="ignore")
    lines = raw.splitlines()
    texts: List[str] = []
    include_cue = False
    ts_re = re.compile(r"(\d{1,2}:)?(\d{2}):(\d{2})[.,](\d{3})\s*-->")

    for line in lines:
        s = line.strip()
        m = ts_re.search(s)
        if m:
            hrs = int(m.group(1)[:-1]) if m.group(1) else 0
            mins = int(m.group(2))
            secs = int(m.group(3))
            start_s = hrs * 3600 + mins * 60 + secs
            include_cue = start_s <= max_sec
            continue
        if not s or s.isdigit() or s.startswith(("WEBVTT", "Kind:", "Language:", "NOTE")):
            continue
        if include_cue:
            cleaned = re.sub(r"<[^>]+>", " ", s)
            cleaned = " ".join(cleaned.split())
            if cleaned and (not texts or texts[-1] != cleaned):
                texts.append(cleaned)
    return " ".join(texts)


def prepare_real_lecture_video_clip(
    out_dir: Path,
    clip_seconds: int = 240,
) -> Optional[Dict[str, Any]]:
    """
    Probe LPMDataset (ml-1 / dental / bio) and SlideSpeech test YouTube IDs for a real lecture
    video with human-authored manual English subtitles, then download ONLY [0:00, clip_seconds]
    at <=480p along with the manual subtitle reference.
    """
    ds_dir = out_dir / "datasets" / "lecture_video"
    ds_dir.mkdir(parents=True, exist_ok=True)
    meta_path = ds_dir / "lecture_video_meta.json"
    if meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if Path(meta["video_path"]).exists() and Path(meta["ref_path"]).exists():
            _log(f"[lecture_video] Cached video slice found: {meta['source_id']} ({meta['duration_s']:.1f}s)")
            return meta

    t0 = time.perf_counter()
    ytdlp = Path(sys.executable).parent / "yt-dlp.exe"
    ytdlp_cmd = str(ytdlp) if ytdlp.exists() else "yt-dlp"

    candidates: List[Tuple[str, str]] = []
    try:
        lpm_csv = _http_get_bytes(
            "https://raw.githubusercontent.com/dondongwon/LPMDataset/main/dataset/raw_video_links.csv",
            timeout=20,
        ).decode("utf-8", errors="ignore").splitlines()
        ml_candidates: List[Tuple[str, str]] = []
        other_candidates: List[Tuple[str, str]] = []
        for row in lpm_csv[1:]:
            parts = row.split(",")
            if len(parts) >= 4:
                speaker, vid_file = parts[-3].strip(), parts[-2].strip()
                yt_id = vid_file.replace(".mp4", "")
                if speaker.startswith(("ml", "cs", "ai")):
                    ml_candidates.append((f"LPMDataset/{speaker}/{yt_id}", yt_id))
                elif speaker.startswith(("bio", "anat", "dental")):
                    other_candidates.append((f"LPMDataset/{speaker}/{yt_id}", yt_id))
        candidates.extend(ml_candidates[:12])
        candidates.extend(other_candidates[:5])
    except Exception as exc:
        _log(f"[lecture_video] Could not fetch LPMDataset CSV: {exc}")

    try:
        ss_data = _http_get_bytes(
            "https://speech-lab-share-data.oss-cn-shanghai.aliyuncs.com/SlideSpeech/wavid2channel.tar.gz",
            timeout=20,
        )
        tf = tarfile.open(fileobj=io.BytesIO(ss_data), mode="r:gz")
        for m in tf.getnames():
            if "test" in m and m.endswith(".json"):
                d = json.loads(tf.extractfile(m).read().decode("utf-8"))
                for wavid, yt_id in list(d.items())[:8]:
                    candidates.append((f"SlideSpeech/{wavid}/{yt_id}", yt_id))
    except Exception as exc:
        _log(f"[lecture_video] Could not fetch SlideSpeech wavid2channel: {exc}")

    chosen: Optional[Tuple[str, str]] = None
    for label, yt_id in candidates:
        url = f"https://www.youtube.com/watch?v={yt_id}"
        try:
            proc = subprocess.run(
                [ytdlp_cmd, "--list-subs", "--skip-download", url],
                capture_output=True, text=True, timeout=20,
            )
            out_txt = proc.stdout + "\n" + proc.stderr
            # Look specifically for manual subtitles section ("[info] Available subtitles for")
            if "Available subtitles for" in out_txt:
                sub_block = out_txt.split("Available subtitles for", 1)[1].split("Available automatic captions", 1)[0]
                if re.search(r"^\s*en(?:-[A-Za-z]+)?\b", sub_block, re.M):
                    chosen = (label, yt_id)
                    _log(f"[lecture_video] Found manual English subtitles on {label} ({url})")
                    break
        except Exception:
            continue

    if chosen is None:
        _log("[lecture_video] No candidate returned accessible manual EN subtitles via yt-dlp; skipping Tier 2B/2C video download.")
        return None

    label, yt_id = chosen
    url = f"https://www.youtube.com/watch?v={yt_id}"
    raw_stem = ds_dir / f"{yt_id}"
    video_path = ds_dir / f"{yt_id}_{clip_seconds}s_480p.mp4"
    wav_path = ds_dir / f"{yt_id}_{clip_seconds}s_16k.wav"
    ref_path = ds_dir / f"{yt_id}_{clip_seconds}s_ref.txt"

    _log(f"[lecture_video] Downloading [0:00-{clip_seconds}s] @ <=480p + manual EN subs for {label}...")
    subprocess.run(
        [
            ytdlp_cmd,
            "-f", "bestvideo[height<=480][ext=mp4]+bestaudio[ext=m4a]/best[height<=480]/best",
            "--merge-output-format", "mp4",
            "--download-sections", f"*0:00-{clip_seconds}",
            "--force-keyframes-at-cuts",
            "--write-subs", "--sub-langs", "en,en-US,en-GB", "--sub-format", "vtt/srt",
            "-o", f"{raw_stem}.%(ext)s",
            url,
        ],
        check=True,
        timeout=180,
    )

    mp4_files = list(ds_dir.glob(f"{yt_id}*.mp4"))
    sub_files = list(ds_dir.glob(f"{yt_id}*.vtt")) + list(ds_dir.glob(f"{yt_id}*.srt"))
    if not mp4_files or not sub_files:
        _log("[lecture_video] Video or subtitle download missing after yt-dlp.")
        return None

    mp4_files[0].replace(video_path)
    ref_text = _parse_srt_or_vtt_upto(sub_files[0], float(clip_seconds))
    ref_path.write_text(ref_text, encoding="utf-8")

    # Extract standardized 16kHz mono WAV for clean ASR timing comparison
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(video_path), "-vn", "-ac", "1", "-ar", "16000", "-sample_fmt", "s16", str(wav_path)],
        check=True, capture_output=True, timeout=60,
    )
    dur = _wav_duration(wav_path)

    meta = {
        "name": "lecture_video",
        "tier": "Tier 2B/2C",
        "source": label,
        "source_id": yt_id,
        "video_path": str(video_path),
        "wav_path": str(wav_path),
        "ref_path": str(ref_path),
        "duration_s": round(dur, 2),
        "ref_words": len(ref_text.split()),
        "prep_elapsed_s": round(time.perf_counter() - t0, 2),
    }
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    _log(f"[lecture_video] Prepared {label} ({dur:.1f}s, {meta['ref_words']} ref words).")
    return meta


def prepare_all(out_dir: Path = DEFAULT_OUT_DIR, include_video: bool = True) -> Dict[str, Any]:
    """Prepare all <5-min dataset slices and save phase_1_datasets.json."""
    out_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()

    datasets: Dict[str, Any] = {}
    datasets["acl6060"] = prepare_hf_stream_slice(
        name="acl6060",
        dataset_slug="ymoslem%2Facl-6060",
        split="eval",
        text_field="text_en",
        out_dir=out_dir,
        target_min_s=180.0,
        target_max_s=250.0,
    )
    datasets["tedlium"] = prepare_hf_stream_slice(
        name="tedlium",
        dataset_slug="sanchit-gandhi%2Ftedlium-data",
        split="test",
        text_field="text",
        out_dir=out_dir,
        target_min_s=180.0,
        target_max_s=250.0,
    )
    datasets["slideasr_bench"] = prepare_slideasr_bench(out_dir=out_dir, num_clips=10)

    if include_video:
        try:
            vid_meta = prepare_real_lecture_video_clip(out_dir=out_dir, clip_seconds=240)
            if vid_meta is not None:
                datasets["lecture_video"] = vid_meta
        except Exception as exc:
            _log(f"[lecture_video] Skipped due to error: {exc}")

    summary = {
        "phase": "phase_1_datasets",
        "completed_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "total_prep_s": round(time.perf_counter() - t0, 2),
        "datasets": datasets,
    }
    (out_dir / "phase_1_datasets.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    _log(f"Phase 1 complete in {summary['total_prep_s']:.1f}s. Saved phase_1_datasets.json.")
    return summary


if __name__ == "__main__":
    prepare_all()
