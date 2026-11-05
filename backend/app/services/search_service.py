from app.schemas.search import (
    SearchRequest,
    SearchResponse,
    SearchHit,
    QuerySchema,
    VisualAttrs,
)
from app.schemas.common import FigureType, SearchModality

class SearchService:
    @staticmethod
    def execute_search(req: SearchRequest) -> SearchResponse:
        # If low confidence threshold or completely irrelevant query
        if "quantum" in req.query.lower():
            return SearchResponse(
                query=req.query,
                parsed_schema=QuerySchema(
                    raw_prompt=req.query,
                    topic="quantum computing",
                    on_screen_text=None,
                    figure_type=None,
                    visual_attrs=VisualAttrs(shapes=[], colors=[]),
                    temporal=None,
                ),
                results_count=0,
                hits=[],
            )

        # Standard mock response
        return SearchResponse(
            query=req.query,
            parsed_schema=QuerySchema(
                raw_prompt=req.query,
                topic="VGG model comparison",
                on_screen_text="19 layers",
                figure_type=FigureType.CHART,
                visual_attrs=VisualAttrs(shapes=["bar graph"], colors=[]),
                temporal=None,
            ),
            results_count=2,
            hits=[
                SearchHit(
                    hit_rank=1,
                    video_id="vid_9f8a2c1b",
                    video_title="Stanford CS231n - Lecture 9 CNN Architectures",
                    segment_id="seg_012",
                    timestamp=774.0,
                    end_timestamp=820.0,
                    confidence=0.94,
                    reason="Matched bar chart labeled with ILSVRC winners comparing 7 models, with explicit on-screen text '19 layers' for VGG.",
                    matched_modalities=[SearchModality.VISUAL, SearchModality.OCR],
                    keyframe_thumbnail_url="/api/v1/media/keyframes/vid_9f8a2c1b/seg_012.jpg",
                    slide_snippet="ILSVRC 2014 Winners: VGG (19 layers) Top-5 error...",
                    speech_snippet="If we look at this comparison across the 7 models, VGG with 19 layers performs...",
                ),
                SearchHit(
                    hit_rank=2,
                    video_id="vid_9f8a2c1b",
                    video_title="Stanford CS231n - Lecture 9 CNN Architectures",
                    segment_id="seg_015",
                    timestamp=930.0,
                    end_timestamp=955.0,
                    confidence=0.81,
                    reason="Recap slide showing the same comparative bar graph during architectural trade-off discussion.",
                    matched_modalities=[SearchModality.VISUAL],
                    keyframe_thumbnail_url="/api/v1/media/keyframes/vid_9f8a2c1b/seg_015.jpg",
                    slide_snippet="ILSVRC 2014 Winners (Revisited)",
                    speech_snippet="Remember back here when we looked at the 19-layer architecture...",
                ),
            ],
        )
