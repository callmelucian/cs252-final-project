"""M5: deleting a corpus keeps its videos and clears their corpus_id."""
from app.core.database import SessionLocal
from app.models.db_models import CorpusModel, VideoModel, generate_id


def test_deleting_corpus_keeps_videos():
    db = SessionLocal()
    try:
        corpus = CorpusModel(id=generate_id("corp"), name="To delete")
        video = VideoModel(id=generate_id("vid"), title="Keep me", filename="k.mp4", file_path="k.mp4", corpus=corpus)
        db.add_all([corpus, video])
        db.commit()
        vid = video.id

        db.delete(corpus)
        db.commit()
        db.expire_all()

        kept = db.query(VideoModel).filter(VideoModel.id == vid).first()
        assert kept is not None
        assert kept.corpus_id is None
    finally:
        db.close()
