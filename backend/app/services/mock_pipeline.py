import asyncio
import json
from datetime import datetime, timezone
import numpy as np
from PIL import Image, ImageDraw
from app.core.database import SessionLocal, KEYFRAMES_DIR
from app.core.search_index import SearchIndexManager
from app.models.db_models import VideoModel, SegmentModel, JobModel, generate_id
from app.services.metadata_service import MetadataService

MOCK_SEGMENT_DATA = [
    {
        "ocr_text": "Introduction & Course Overview: Convolutional Neural Networks, Deep Learning Architectures",
        "ocr_blocks": [
            {"text": "Introduction & Course Overview", "bbox": [0.05, 0.08, 0.70, 0.15], "confidence": 0.98},
            {"text": "Convolutional Neural Networks", "bbox": [0.05, 0.20, 0.65, 0.26], "confidence": 0.97},
            {"text": "Deep Learning Architectures", "bbox": [0.05, 0.28, 0.60, 0.34], "confidence": 0.95},
        ],
        "asr_transcript": "Welcome everyone to today's lecture. We will begin with an overview of deep convolutional neural network architectures.",
        "asr_words": [
            {"word": "Welcome", "start": 0.5, "end": 0.9, "confidence": 0.99},
            {"word": "everyone", "start": 1.0, "end": 1.4, "confidence": 0.98},
            {"word": "to", "start": 1.5, "end": 1.6, "confidence": 0.99},
            {"word": "today's", "start": 1.7, "end": 2.1, "confidence": 0.97},
            {"word": "lecture.", "start": 2.2, "end": 2.7, "confidence": 0.98},
        ],
        "has_figures": False,
        "figures_json": "[]",
    },
    {
        "ocr_text": "AlexNet Architecture: 8 layers, ReLU activation, Dropout regularization, GPU acceleration",
        "ocr_blocks": [
            {"text": "AlexNet Architecture", "bbox": [0.05, 0.08, 0.50, 0.15], "confidence": 0.99},
            {"text": "8 layers, ReLU activation, Dropout", "bbox": [0.05, 0.22, 0.75, 0.28], "confidence": 0.96},
            {"text": "GPU acceleration", "bbox": [0.05, 0.32, 0.45, 0.38], "confidence": 0.94},
        ],
        "asr_transcript": "AlexNet was a breakthrough in 2012. It used 8 learned layers with ReLU non-linearities and dropout to prevent overfitting.",
        "asr_words": [
            {"word": "AlexNet", "start": 180.2, "end": 180.8, "confidence": 0.99},
            {"word": "breakthrough", "start": 181.5, "end": 182.2, "confidence": 0.96},
            {"word": "layers", "start": 183.0, "end": 183.5, "confidence": 0.97},
        ],
        "has_figures": True,
        "figures_json": '[{"type": "diagram", "bbox": [0.10, 0.40, 0.90, 0.85], "confidence": 0.95, "dominant_colors": ["#1A2B3C", "#4A90E2"]}]',
    },
    {
        "ocr_text": "VGGNet Comparison: 16 and 19 layers, 3x3 small filters, ILSVRC 2014 runner up",
        "ocr_blocks": [
            {"text": "VGGNet Comparison", "bbox": [0.05, 0.08, 0.45, 0.15], "confidence": 0.98},
            {"text": "16 and 19 layers, 3x3 small filters", "bbox": [0.05, 0.22, 0.80, 0.28], "confidence": 0.96},
        ],
        "asr_transcript": "Now looking at VGG, the key insight was using very small 3 by 3 convolutional filters throughout 19 layers.",
        "asr_words": [
            {"word": "VGG", "start": 361.0, "end": 361.6, "confidence": 0.98},
            {"word": "filters", "start": 363.2, "end": 363.8, "confidence": 0.95},
        ],
        "has_figures": True,
        "figures_json": '[{"type": "chart", "bbox": [0.15, 0.35, 0.85, 0.80], "confidence": 0.92, "dominant_colors": ["#E74C3C", "#3498DB"]}]',
    },
    {
        "ocr_text": "GoogLeNet Inception Modules: 1x1 convolutions, parallel branches, auxiliary classification heads",
        "ocr_blocks": [
            {"text": "GoogLeNet Inception Modules", "bbox": [0.05, 0.08, 0.60, 0.15], "confidence": 0.97},
            {"text": "1x1 convolutions, parallel branches", "bbox": [0.05, 0.22, 0.75, 0.28], "confidence": 0.95},
        ],
        "asr_transcript": "GoogLeNet introduced the Inception module with 1x1 convolutions for dimensionality reduction before expensive operations.",
        "asr_words": [
            {"word": "GoogLeNet", "start": 540.5, "end": 541.2, "confidence": 0.98},
            {"word": "Inception", "start": 541.5, "end": 542.1, "confidence": 0.96},
        ],
        "has_figures": True,
        "figures_json": '[{"type": "diagram", "bbox": [0.12, 0.38, 0.88, 0.82], "confidence": 0.91, "dominant_colors": ["#2ECC71", "#F1C40F"]}]',
    },
    {
        "ocr_text": "ResNet Deep Residual Learning: 152 layers, skip connections, identity mappings F(x) + x",
        "ocr_blocks": [
            {"text": "ResNet Deep Residual Learning", "bbox": [0.05, 0.08, 0.65, 0.15], "confidence": 0.98},
            {"text": "F(x) + x identity mappings", "bbox": [0.05, 0.22, 0.55, 0.28], "confidence": 0.96, "is_formula": True, "latex": "F(x) + x"},
        ],
        "asr_transcript": "Finally, ResNet solved the vanishing gradient problem in very deep networks using residual skip connections.",
        "asr_words": [
            {"word": "ResNet", "start": 720.5, "end": 721.1, "confidence": 0.99},
            {"word": "residual", "start": 722.0, "end": 722.6, "confidence": 0.97},
        ],
        "has_figures": True,
        "figures_json": '[{"type": "chart", "bbox": [0.10, 0.35, 0.90, 0.85], "confidence": 0.96, "dominant_colors": ["#9B59B6", "#34495E"]}]',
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

        # Clear any existing segments for idempotency
        db.query(SegmentModel).filter(SegmentModel.video_id == video_id).delete()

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
                ocr_json=json.dumps(item.get("ocr_blocks", [])),
                asr_transcript=item["asr_transcript"],
                asr_words_json=json.dumps(item.get("asr_words", [])),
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

        # Update video properties
        if not video.duration or video.duration == 0.0:
            video.duration = len(created_segments) * segment_duration
        video.slide_count = len(created_segments)
        video.status = "ready"
        video.updated_at = datetime.now(timezone.utc)

        job.status = "completed"
        job.progress_percent = 100
        job.detail_message = "Video preprocessing and indexing completed successfully."
        job.finished_at = datetime.now(timezone.utc)
        db.commit()

        # Export canonical metadata.json
        try:
            MetadataService.export_canonical_metadata(db=db, video_id=video.id)
        except Exception:
            pass

    except Exception as exc:
        db.rollback()
        if job:
            job.status = "failed"
            job.error = str(exc)
            db.commit()
    finally:
        db.close()
