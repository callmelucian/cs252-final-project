import asyncio
from datetime import datetime, timezone
import numpy as np
from PIL import Image, ImageDraw
from app.core.database import SessionLocal, KEYFRAMES_DIR
from app.core.search_index import SearchIndexManager
from app.models.db_models import VideoModel, SegmentModel, JobModel, generate_id

MOCK_SEGMENT_DATA = [
    {
        "ocr_text": "Introduction & Course Overview: Convolutional Neural Networks, Deep Learning Architectures",
        "asr_transcript": "Welcome everyone to today's lecture. We will begin with an overview of deep convolutional neural network architectures.",
        "has_figures": False,
        "figures_json": "[]",
    },
    {
        "ocr_text": "AlexNet Architecture: 8 layers, ReLU activation, Dropout regularization, GPU acceleration",
        "asr_transcript": "AlexNet was a breakthrough in 2012. It used 8 learned layers with ReLU non-linearities and dropout to prevent overfitting.",
        "has_figures": True,
        "figures_json": '[{"type": "diagram", "label": "AlexNet Layer Layout", "confidence": 0.95}]',
    },
    {
        "ocr_text": "VGGNet Comparison: 16 and 19 layers, 3x3 small filters, ILSVRC 2014 runner up",
        "asr_transcript": "Now looking at VGG, the key insight was using very small 3 by 3 convolutional filters throughout 19 layers.",
        "has_figures": True,
        "figures_json": '[{"type": "chart", "label": "ILSVRC Performance Bar Chart", "confidence": 0.92}]',
    },
    {
        "ocr_text": "GoogLeNet Inception Modules: 1x1 convolutions, parallel branches, auxiliary classification heads",
        "asr_transcript": "GoogLeNet introduced the Inception module with 1x1 convolutions for dimensionality reduction before expensive operations.",
        "has_figures": True,
        "figures_json": '[{"type": "diagram", "label": "Inception Module Schema", "confidence": 0.91}]',
    },
    {
        "ocr_text": "ResNet Deep Residual Learning: 152 layers, skip connections, identity mappings F(x) + x",
        "asr_transcript": "Finally, ResNet solved the vanishing gradient problem in very deep networks using residual skip connections.",
        "has_figures": True,
        "figures_json": '[{"type": "chart", "label": "Training vs Test Error Curves", "confidence": 0.96}]',
    },
]

PASTEL_COLORS = [
    (70, 130, 180),   # Steel blue
    (60, 179, 113),   # Medium sea green
    (218, 112, 214),  # Orchid
    (244, 164, 96),   # Sandy brown
    (100, 149, 237),  # Cornflower blue
]

def generate_placeholder_keyframe(file_path: str, title: str, subtitle: str, color_idx: int = 0):
    """Generate a clean 640x360 placeholder keyframe image."""
    width, height = 640, 360
    color = PASTEL_COLORS[color_idx % len(PASTEL_COLORS)]
    img = Image.new("RGB", (width, height), color=color)
    draw = ImageDraw.Draw(img)
    
    card_margin = 30
    draw.rectangle([card_margin, card_margin, width - card_margin, height - card_margin], fill=(25, 30, 40))
    
    draw.text((50, 60), "LECTURE NAVIGATION SYSTEM", fill=(180, 200, 220))
    draw.text((50, 110), title[:40], fill=(255, 255, 255))
    draw.text((50, 160), subtitle[:55], fill=(200, 200, 200))
    draw.text((50, 280), "Prompt-Guided Slide Indexing", fill=(130, 150, 170))
    
    img.save(file_path, "JPEG", quality=85)

async def run_mock_pipeline(video_id: str, job_id: str, mode: str = "basic"):
    db = SessionLocal()
    try:
        job = db.query(JobModel).filter(JobModel.id == job_id).first()
        video = db.query(VideoModel).filter(VideoModel.id == video_id).first()
        if not job or not video:
            return

        stages = [
            ("segmenting", 20, "Extracting slide boundaries and scene transitions..."),
            ("transcribing", 40, "Running speech-to-text recognition (Whisper)..."),
            ("ocr", 60, "Running optical character recognition on slide keyframes..."),
            ("figure_detection", 80, "Detecting charts, diagrams, and equations..."),
            ("indexing", 95, "Generating embeddings and building FAISS/BM25 indices..."),
        ]

        keyframe_dir = KEYFRAMES_DIR / video_id
        keyframe_dir.mkdir(parents=True, exist_ok=True)

        for stage_name, progress, msg in stages:
            job.status = stage_name
            job.progress_percent = progress
            job.detail_message = msg
            db.commit()
            await asyncio.sleep(0.1)

        segment_duration = 180.0
        created_segments = []
        seg_ids = []
        seg_texts = []

        for idx, item in enumerate(MOCK_SEGMENT_DATA):
            seg_id = generate_id("seg")
            start_t = idx * segment_duration
            end_t = (idx + 1) * segment_duration
            keyframe_path = keyframe_dir / f"{seg_id}.jpg"
            
            generate_placeholder_keyframe(
                str(keyframe_path),
                title=f"Segment {idx+1}: {video.title}",
                subtitle=item["ocr_text"][:50],
                color_idx=idx,
            )

            seg = SegmentModel(
                id=seg_id,
                video_id=video_id,
                segment_index=idx + 1,
                start_time=start_t,
                end_time=end_t,
                keyframe_hash=f"hash_{seg_id}",
                keyframe_path=str(keyframe_path),
                ocr_text=item["ocr_text"],
                asr_transcript=item["asr_transcript"],
                has_figures=item["has_figures"],
                figures_json=item["figures_json"],
            )
            db.add(seg)
            created_segments.append(seg)
            seg_ids.append(seg_id)
            seg_texts.append(f"{item['ocr_text']} {item['asr_transcript']}")

        np.random.seed(42)
        embeddings = np.random.randn(len(seg_ids), 384).astype(np.float32)
        index_manager = SearchIndexManager(index_name=video_id, embedding_dim=384)
        index_manager.add_segments(segment_ids=seg_ids, texts=seg_texts, embeddings=embeddings)

        video.duration = len(created_segments) * segment_duration
        video.slide_count = len(created_segments)
        video.status = "ready"
        video.updated_at = datetime.now(timezone.utc)

        job.status = "completed"
        job.progress_percent = 100
        job.detail_message = "Video preprocessing and indexing completed successfully."
        job.finished_at = datetime.now(timezone.utc)
        db.commit()

    except Exception as exc:
        db.rollback()
        if job:
            job.status = "failed"
            job.error = str(exc)
            db.commit()
    finally:
        db.close()
