from enum import Enum
from typing import Literal, Optional
from pydantic import BaseModel, Field, field_validator, model_validator


class JobStatus(str, Enum):
    UPLOADING = "UPLOADING"
    TRANSCRIBING = "TRANSCRIBING"
    EXTRACTING_FRAMES = "EXTRACTING_FRAMES"
    AGENT_SYNTHESIS = "AGENT_SYNTHESIS"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class UploadUrlRequest(BaseModel):
    filename: str = Field(..., min_length=1, max_length=255)
    content_type: str = Field(default="video/mp4")


class UploadUrlResponse(BaseModel):
    job_id: str
    upload_url: str
    s3_key: str
    expires_in: int = 900


class ProcessJobRequest(BaseModel):
    force: bool = False


class ProcessJobResponse(BaseModel):
    job_id: str
    status: JobStatus
    message: str


class TranscriptSegment(BaseModel):
    segment_index: int = Field(..., ge=0)
    start_time: float = Field(..., ge=0.0)
    end_time: float = Field(..., ge=0.0)
    transcript_text: str = Field(..., min_length=1)
    language_code: Optional[str] = None
    matched_keywords: list[str] = Field(default_factory=list)


class KeyframeMetadata(BaseModel):
    frame_index: int = Field(..., ge=0)
    timestamp: float = Field(..., ge=0.0)
    segment_index: Optional[int] = None
    trigger_reason: str = "segment_midpoint"
    s3_key: str
    frame_url: str
    local_path: Optional[str] = None


class IngredientItem(BaseModel):
    name: str = Field(..., min_length=1)
    spoken_estimate: str = Field(
        ...,
        description="Exact casual Hinglish/spoken phrase from the cook, e.g. 'thoda sa ghee'",
    )
    calibrated_quantity: str = Field(
        ...,
        description="Practical calibrated quantity for beginners, e.g. '~2 tbsp (30 ml)' or 'Unconfirmed (visual estimate only)'",
    )
    confidence: Literal["high", "medium", "low"] = "medium"


class RecipeStep(BaseModel):
    step_number: int = Field(..., ge=1)
    start_time: float = Field(..., ge=0.0)
    end_time: float = Field(..., ge=0.0)
    original_hinglish_quote: str = Field(..., min_length=1)
    clear_english_instruction: str = Field(..., min_length=1)
    visual_checkpoint_description: str = Field(..., min_length=1)
    keyframe_url: str = Field(default="")
    pro_tip: str = Field(default="")

    @field_validator("end_time")
    @classmethod
    def ensure_end_after_start(cls, v: float, info) -> float:
        start = info.data.get("start_time", 0.0)
        return max(v, start)


class RecipeOutput(BaseModel):
    title: str = Field(..., min_length=1)
    prep_summary: str = Field(..., min_length=1)
    ingredients: list[IngredientItem] = Field(..., min_length=1)
    steps: list[RecipeStep] = Field(..., min_length=1)


class JobStatusResponse(BaseModel):
    job_id: str
    filename: str
    s3_key: str
    status: JobStatus
    progress: int = Field(..., ge=0, le=100)
    stage_message: str = ""
    error_message: Optional[str] = None
    video_url: Optional[str] = None
    recipe: Optional[RecipeOutput] = None
    is_demo: bool = False
    created_at: str
    updated_at: str


SourceType = Literal["audio", "visual", "fused"]
QuantityStatus = Literal["confirmed", "observed", "unknown"]


class VisualEventInput(BaseModel):
    """Normalized visual event input compatible with SS-03 visual_events output."""

    event_id: str = Field(..., min_length=1)
    start_time: float = Field(..., ge=0.0)
    end_time: float = Field(..., ge=0.0)
    frame_ids: list[str] = Field(default_factory=list)
    frame_keys: list[str] = Field(default_factory=list)
    visible_ingredients: list[str] = Field(default_factory=list)
    action: Optional[str] = None
    gesture: Optional[str] = None
    visual_description: str = ""
    quantity_status: QuantityStatus = "unknown"
    observed_quantity: Optional[str] = None
    timing_relation: Optional[str] = None

    @model_validator(mode="after")
    def validate_time_range(self) -> "VisualEventInput":
        if self.end_time < self.start_time:
            raise ValueError(
                f"VisualEventInput '{self.event_id}' has end_time ({self.end_time}) < start_time ({self.start_time})."
            )
        return self


class EvidenceSegment(BaseModel):
    """Temporally aligned multimodal evidence segment (Snow Sage schema v1)."""

    segment_id: str = Field(..., min_length=1)
    job_id: str = Field(..., min_length=1)
    start_time: float = Field(..., ge=0.0)
    end_time: float = Field(..., ge=0.0)
    transcript: Optional[str] = None
    visual_description: Optional[str] = None
    action: Optional[str] = None
    ingredient: Optional[str] = None
    frame_keys: list[str] = Field(default_factory=list)
    source_type: SourceType
    quantity_status: QuantityStatus = "unknown"
    alignment_score: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    evidence_version: int = Field(default=1, ge=1)

    # Provisional/compatible extensions for SS-03, SS-05, and SS-08
    normalized_text: Optional[str] = None
    language_code: Optional[str] = None
    audio_start_time: Optional[float] = Field(default=None, ge=0.0)
    audio_end_time: Optional[float] = Field(default=None, ge=0.0)
    visual_start_time: Optional[float] = Field(default=None, ge=0.0)
    visual_end_time: Optional[float] = Field(default=None, ge=0.0)
    observed_quantity: Optional[str] = None
    uncertainty_notes: Optional[str] = None
    source_segment_indices: list[int] = Field(default_factory=list)
    source_visual_event_ids: list[str] = Field(default_factory=list)
    embedding_model: Optional[str] = None

    @model_validator(mode="after")
    def validate_segment_consistency(self) -> "EvidenceSegment":
        if self.end_time < self.start_time:
            raise ValueError(
                f"EvidenceSegment '{self.segment_id}' has end_time ({self.end_time}) < start_time ({self.start_time})."
            )
        if self.source_type in {"audio", "visual"} and self.alignment_score is not None:
            raise ValueError(
                f"Unmatched '{self.source_type}' EvidenceSegment '{self.segment_id}' must have alignment_score=None."
            )
        return self


AnswerStatus = Literal["answered", "partial", "unknown"]
GroundingMode = Literal[
    "transcript_only",
    "visual_description",
    "multimodal_images",
    "fused_multimodal",
    "none",
]


class EvidenceSegmentResponse(EvidenceSegment):
    """API response model for EvidenceSegment with response-time presigned frame URLs."""

    frame_urls: list[str] = Field(default_factory=list)


class JobEvidenceResponse(BaseModel):
    """Response payload for GET /api/jobs/{job_id}/evidence."""

    job_id: str
    segments: list[EvidenceSegmentResponse] = Field(default_factory=list)


class AskQuestionRequest(BaseModel):
    """Request payload for POST /api/jobs/{job_id}/ask."""

    question: str = Field(..., min_length=2, max_length=500)
    current_time: Optional[float] = Field(default=None, ge=0.0)

    @field_validator("question")
    @classmethod
    def validate_question_text(cls, v: str) -> str:
        cleaned = (v or "").strip()
        if len(cleaned) < 2:
            raise ValueError("Question must be at least 2 non-whitespace characters.")
        if len(cleaned) > 500:
            raise ValueError("Question exceeds the 500-character limit.")
        return cleaned


class CitationItem(BaseModel):
    """Grounded citation matching frontend/src/types/recipe.ts CitationItem."""

    segment_id: str
    start_time: float = Field(..., ge=0.0)
    end_time: float = Field(..., ge=0.0)
    frame_url: Optional[str] = None
    transcript: Optional[str] = None
    visual_description: Optional[str] = None
    source_type: Optional[SourceType] = None
    quantity_status: Optional[QuantityStatus] = None


class AskQuestionResponse(BaseModel):
    """Response payload for POST /api/jobs/{job_id}/ask."""

    answer: str
    status: AnswerStatus
    needs_clarification: bool
    uncertainty_reason: Optional[str] = None
    citations: list[CitationItem] = Field(default_factory=list)
    grounding_mode: Optional[GroundingMode] = None
