import logging
import shutil
from pathlib import Path

from config import get_settings
from db import (
    get_job,
    save_evidence_segments,
    save_keyframes,
    save_recipe,
    save_transcript_segments,
    update_job_status,
)
from schemas import EvidenceSegment, JobStatus, TranscriptSegment, VisualEventInput
from services.alignment_service import align_multimodal_evidence
from services.embedding_service import EmbeddingProvider
from services.indexing_service import IndexingResult, index_job_evidence
from services.s3_service import ensure_s3_object_exists
from services.transcribe_service import transcribe_video
from services.vector_store import QdrantEvidenceStore
from services.video_service import extract_and_upload_keyframes

logger = logging.getLogger(__name__)


def run_evidence_alignment_stage(
    job_id: str,
    segments: list[TranscriptSegment],
    visual_events: list[VisualEventInput] | None = None,
    video_duration_sec: float | None = None,
) -> list[EvidenceSegment]:
    """Align transcript segments with visual events (when available) and persist to SQLite."""
    evidence = align_multimodal_evidence(
        job_id=job_id,
        transcript_segments=segments,
        visual_events=visual_events or [],
        video_duration_sec=video_duration_sec,
    )
    save_evidence_segments(job_id, evidence)
    return evidence


def run_evidence_indexing_stage(
    job_id: str,
    provider: EmbeddingProvider | None = None,
    store: QdrantEvidenceStore | None = None,
) -> IndexingResult:
    """Index persisted SQLite evidence for job_id into Qdrant without altering SQLite on failure."""
    result = index_job_evidence(job_id=job_id, provider=provider, store=store)
    if result.status == "failed":
        logger.warning(
            "Qdrant indexing did not succeed for job_id=%s: %s",
            job_id,
            result.error_message,
        )
    return result


def run_processing_pipeline(job_id: str) -> None:
    """Execute the end-to-end video -> Transcribe -> OpenCV -> Strands Agent pipeline."""
    # Deferred import so circular imports stay clean and startup stays fast
    from agents.recipe_agent import synthesize_recipe_with_agent

    settings = get_settings()
    job = get_job(job_id)
    if not job:
        logger.error("Background pipeline aborted: job_id=%s not found", job_id)
        return

    s3_key = job["s3_key"]
    job_tmp_dir: Path = settings.resolved_temp_dir / job_id

    try:
        logger.info("Starting pipeline for job_id=%s s3_key=%s", job_id, s3_key)
        ensure_s3_object_exists(s3_key)

        update_job_status(
            job_id=job_id,
            status=JobStatus.TRANSCRIBING,
            progress=20,
            stage_message="Transcribing Hinglish speech with Amazon Transcribe (hi-IN / en-IN)...",
        )
        segments = transcribe_video(job_id=job_id, s3_key=s3_key)
        save_transcript_segments(job_id, segments)

        update_job_status(
            job_id=job_id,
            status=JobStatus.EXTRACTING_FRAMES,
            progress=50,
            stage_message=f"Extracting visual keyframes across {len(segments)} spoken segments...",
        )
        keyframes = extract_and_upload_keyframes(
            job_id=job_id,
            s3_video_key=s3_key,
            segments=segments,
        )
        save_keyframes(job_id, keyframes)

        # Persist audio-only evidence now; SS-03 visual events will plug in here once merged.
        run_evidence_alignment_stage(job_id=job_id, segments=segments, visual_events=None)
        if (settings.qdrant_url or settings.qdrant_local_path) and (
            settings.aws_configured() or settings.embedding_provider == "local_sentence_transformers"
        ):
            run_evidence_indexing_stage(job_id=job_id)

        update_job_status(
            job_id=job_id,
            status=JobStatus.AGENT_SYNTHESIS,
            progress=75,
            stage_message="Strands Agent inspecting keyframes and calibrating measurements...",
        )
        recipe = synthesize_recipe_with_agent(job_id=job_id)
        save_recipe(job_id, recipe)

        update_job_status(
            job_id=job_id,
            status=JobStatus.COMPLETED,
            progress=100,
            stage_message="Recipe calibrated and visual checkpoints ready.",
        )
        logger.info("Pipeline completed successfully for job_id=%s", job_id)
    except Exception as exc:
        logger.exception("Pipeline failed for job_id=%s", job_id)
        update_job_status(
            job_id=job_id,
            status=JobStatus.FAILED,
            progress=0,
            stage_message="Processing failed",
            error_message=str(exc),
        )
    finally:
        # Clean up temporary downloaded video and local frames after S3 upload & agent inspection
        if job_tmp_dir.exists():
            shutil.rmtree(job_tmp_dir, ignore_errors=True)
