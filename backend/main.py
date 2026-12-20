import logging
import re
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import BackgroundTasks, FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware

from agents.chat_agent import answer_job_question_agentic
from config import get_settings
from db import (
    create_job,
    get_job,
    init_db,
    load_keyframes,
    load_recipe,
    update_job_status,
)
from demo_data import DEMO_JOB_ID, get_demo_recipe, render_demo_frame_svg
from schemas import (
    AskQuestionRequest,
    AskQuestionResponse,
    JobEvidenceResponse,
    JobStatus,
    JobStatusResponse,
    ProcessJobRequest,
    ProcessJobResponse,
    UploadUrlRequest,
    UploadUrlResponse,
)
from services.pipeline import run_processing_pipeline
from services.rag_service import (
    BedrockThrottlingError,
    JobNotFoundError,
    JobNotReadyError,
    RAGInfrastructureError,
    RAGNotIndexedError,
    answer_job_question,
    get_job_evidence_payload,
)
from services.s3_service import generate_presigned_get_url, generate_presigned_put_url

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    settings.ensure_directories()
    init_db()
    if settings.resolved_qdrant_local_path and settings.qdrant_url.strip().lower() in {"", "local"}:
        from services.embedding_service import create_embedding_provider
        from services.vector_store import QdrantEvidenceStore

        emb = create_embedding_provider()
        q_store = QdrantEvidenceStore(
            expected_dimensions=emb.dimensions,
            expected_embedding_model=emb.model_id,
        )
        try:
            q_store.ensure_collection()
        finally:
            q_store.close()
    logger.info("Snow Sage backend initialized (region=%s)", settings.resolved_s3_region)
    yield


app = FastAPI(
    title="Andaaz Se API",
    version="1.0.0",
    description="Multimodal Hinglish cooking video to calibrated visual recipe API.",
    lifespan=lifespan,
)

settings = get_settings()
allowed_origins = sorted(
    {
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        settings.frontend_origin,
    }
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _sanitize_filename(filename: str) -> str:
    base = Path(filename).name
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._")
    return cleaned or "cooking_video.mp4"


@app.get("/api/health")
def health_check():
    cfg = get_settings()
    return {
        "status": "ok",
        "aws_configured": cfg.aws_configured(),
        "region": cfg.resolved_s3_region,
        "bedrock_model_id": cfg.bedrock_model_id,
        "llm_provider": cfg.llm_provider,
        "llm_model": cfg.active_llm_model_id,
        "gemini_configured": cfg.gemini_configured(),
    }


@app.post("/api/upload-url", response_model=UploadUrlResponse)
def create_upload_url(payload: UploadUrlRequest):
    job_id = str(uuid.uuid4())
    safe_name = _sanitize_filename(payload.filename)
    s3_key = f"uploads/{job_id}/{safe_name}"

    try:
        upload_url = generate_presigned_put_url(
            s3_key=s3_key,
            content_type=payload.content_type,
            expires_in=900,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    create_job(
        job_id=job_id,
        filename=safe_name,
        s3_key=s3_key,
        status=JobStatus.UPLOADING,
        is_demo=False,
    )

    return UploadUrlResponse(
        job_id=job_id,
        upload_url=upload_url,
        s3_key=s3_key,
        expires_in=900,
    )


@app.post("/api/jobs/{job_id}/process", response_model=ProcessJobResponse)
def process_job(
    job_id: str,
    background_tasks: BackgroundTasks,
    payload: ProcessJobRequest | None = None,
):
    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")

    current_status = JobStatus(job["status"])
    force = payload.force if payload else False

    if current_status in {
        JobStatus.TRANSCRIBING,
        JobStatus.EXTRACTING_FRAMES,
        JobStatus.AGENT_SYNTHESIS,
    } and not force:
        return ProcessJobResponse(
            job_id=job_id,
            status=current_status,
            message="Job is already being processed.",
        )

    update_job_status(
        job_id=job_id,
        status=JobStatus.TRANSCRIBING,
        progress=10,
        stage_message="Queued for Amazon Transcribe & multimodal Strands synthesis...",
        error_message=None,
    )
    background_tasks.add_task(run_processing_pipeline, job_id)

    return ProcessJobResponse(
        job_id=job_id,
        status=JobStatus.TRANSCRIBING,
        message="Processing started in background.",
    )


@app.get("/api/jobs/{job_id}", response_model=JobStatusResponse)
def get_job_status(job_id: str):
    if job_id == DEMO_JOB_ID:
        return get_demo_recipe_response()

    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")

    recipe = load_recipe(job_id)
    video_url = None
    if not job["is_demo"] and job["status"] == JobStatus.COMPLETED.value:
        try:
            video_url = generate_presigned_get_url(job["s3_key"], expires_in=3600)
        except Exception:
            logger.warning("Could not refresh video presigned URL for job=%s", job_id)

    # Refresh presigned keyframe URLs when completed so links stay active across reloads
    if recipe and not job["is_demo"]:
        keyframes = load_keyframes(job_id)
        if keyframes:
            refreshed_urls: dict[float, str] = {}
            for kf in keyframes:
                try:
                    refreshed_urls[kf.timestamp] = generate_presigned_get_url(
                        kf.s3_key, expires_in=3600
                    )
                except Exception:
                    refreshed_urls[kf.timestamp] = kf.frame_url

            for step in recipe.steps:
                if not step.keyframe_url or "amazonaws.com" in step.keyframe_url:
                    mid = (step.start_time + step.end_time) / 2.0
                    nearest_ts = min(
                        refreshed_urls.keys(),
                        key=lambda ts: abs(ts - mid),
                    )
                    step.keyframe_url = refreshed_urls[nearest_ts]

    return JobStatusResponse(
        job_id=job["job_id"],
        filename=job["filename"],
        s3_key=job["s3_key"],
        status=JobStatus(job["status"]),
        progress=job["progress"],
        stage_message=job["stage_message"],
        error_message=job.get("error_message"),
        video_url=video_url,
        recipe=recipe,
        is_demo=bool(job["is_demo"]),
        created_at=job["created_at"],
        updated_at=job["updated_at"],
    )


@app.get("/api/jobs/{job_id}/evidence", response_model=JobEvidenceResponse)
def get_job_evidence(job_id: str):
    try:
        return get_job_evidence_payload(job_id)
    except JobNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except JobNotReadyError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.post("/api/jobs/{job_id}/ask", response_model=AskQuestionResponse)
def ask_job(job_id: str, payload: AskQuestionRequest):
    cfg = get_settings()
    try:
        if cfg.rag_mode == "baseline" or not cfg.enable_chat_agent:
            return answer_job_question(
                job_id=job_id,
                question=payload.question,
                current_time=payload.current_time,
            )
        return answer_job_question_agentic(
            job_id=job_id,
            question=payload.question,
            current_time=payload.current_time,
        )
    except JobNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (JobNotReadyError, RAGNotIndexedError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except BedrockThrottlingError as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    except RAGInfrastructureError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/api/demo-recipe", response_model=JobStatusResponse)
def get_demo_recipe_response():
    demo_recipe = get_demo_recipe()
    return JobStatusResponse(
        job_id=DEMO_JOB_ID,
        filename="dadi_gajar_ka_halwa_demo.mp4",
        s3_key="demo/dadi_gajar_ka_halwa_demo.mp4",
        status=JobStatus.COMPLETED,
        progress=100,
        stage_message="Demo recipe loaded instantly.",
        error_message=None,
        video_url=None,
        recipe=demo_recipe,
        is_demo=True,
        created_at="2026-12-16T00:00:00Z",
        updated_at="2026-12-16T00:00:00Z",
    )


@app.get("/api/demo/frames/{step_num}.svg")
def get_demo_frame_svg(step_num: int):
    svg = render_demo_frame_svg(step_num)
    return Response(content=svg, media_type="image/svg+xml")
