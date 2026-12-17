from enum import Enum
from typing import Literal, Optional
from pydantic import BaseModel, Field, field_validator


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
