import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator, Optional

from config import get_settings
from schemas import JobStatus, KeyframeMetadata, RecipeOutput, TranscriptSegment


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_connection() -> sqlite3.Connection:
    settings = get_settings()
    conn = sqlite3.connect(
        str(settings.resolved_db_path),
        timeout=30.0,
        check_same_thread=False,
    )
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


@contextmanager
def db_session() -> Iterator[sqlite3.Connection]:
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Create SQLite tables with WAL enabled and recover any interrupted jobs."""
    with db_session() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS jobs (
                job_id TEXT PRIMARY KEY,
                filename TEXT NOT NULL,
                s3_key TEXT NOT NULL,
                status TEXT NOT NULL,
                progress INTEGER NOT NULL DEFAULT 0,
                stage_message TEXT NOT NULL DEFAULT '',
                error_message TEXT,
                transcript_segments_json TEXT,
                keyframes_json TEXT,
                recipe_json TEXT,
                is_demo INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )
        # Recover stale active jobs left mid-flight if the server restarted
        conn.execute(
            """
            UPDATE jobs
            SET status = ?,
                error_message = 'Server restarted during processing. Please retry.',
                updated_at = ?
            WHERE status IN (?, ?, ?) AND is_demo = 0;
            """,
            (
                JobStatus.FAILED.value,
                _utc_now_iso(),
                JobStatus.TRANSCRIBING.value,
                JobStatus.EXTRACTING_FRAMES.value,
                JobStatus.AGENT_SYNTHESIS.value,
            ),
        )


def create_job(
    job_id: str,
    filename: str,
    s3_key: str,
    status: JobStatus = JobStatus.UPLOADING,
    is_demo: bool = False,
) -> dict[str, Any]:
    now = _utc_now_iso()
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO jobs (
                job_id, filename, s3_key, status, progress, stage_message,
                is_demo, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                job_id,
                filename,
                s3_key,
                status.value,
                5 if status == JobStatus.UPLOADING else 100,
                "Waiting for video upload to S3",
                1 if is_demo else 0,
                now,
                now,
            ),
        )
    return get_job(job_id)  # type: ignore[return-value]


def get_job(job_id: str) -> Optional[dict[str, Any]]:
    with db_session() as conn:
        row = conn.execute(
            "SELECT * FROM jobs WHERE job_id = ?",
            (job_id,),
        ).fetchone()
    return dict(row) if row else None


def update_job_status(
    job_id: str,
    status: JobStatus,
    progress: int,
    stage_message: str,
    error_message: Optional[str] = None,
) -> None:
    with db_session() as conn:
        conn.execute(
            """
            UPDATE jobs
            SET status = ?,
                progress = ?,
                stage_message = ?,
                error_message = ?,
                updated_at = ?
            WHERE job_id = ?
            """,
            (
                status.value,
                progress,
                stage_message,
                error_message,
                _utc_now_iso(),
                job_id,
            ),
        )


def save_transcript_segments(job_id: str, segments: list[TranscriptSegment]) -> None:
    payload = json.dumps([seg.model_dump() for seg in segments], ensure_ascii=False)
    with db_session() as conn:
        conn.execute(
            """
            UPDATE jobs
            SET transcript_segments_json = ?, updated_at = ?
            WHERE job_id = ?
            """,
            (payload, _utc_now_iso(), job_id),
        )


def load_transcript_segments(job_id: str) -> list[TranscriptSegment]:
    job = get_job(job_id)
    if not job or not job.get("transcript_segments_json"):
        return []
    raw = json.loads(job["transcript_segments_json"])
    return [TranscriptSegment.model_validate(item) for item in raw]


def save_keyframes(job_id: str, keyframes: list[KeyframeMetadata]) -> None:
    payload = json.dumps([kf.model_dump() for kf in keyframes], ensure_ascii=False)
    with db_session() as conn:
        conn.execute(
            """
            UPDATE jobs
            SET keyframes_json = ?, updated_at = ?
            WHERE job_id = ?
            """,
            (payload, _utc_now_iso(), job_id),
        )


def load_keyframes(job_id: str) -> list[KeyframeMetadata]:
    job = get_job(job_id)
    if not job or not job.get("keyframes_json"):
        return []
    raw = json.loads(job["keyframes_json"])
    return [KeyframeMetadata.model_validate(item) for item in raw]


def save_recipe(job_id: str, recipe: RecipeOutput) -> None:
    payload = recipe.model_dump_json()
    with db_session() as conn:
        conn.execute(
            """
            UPDATE jobs
            SET recipe_json = ?, updated_at = ?
            WHERE job_id = ?
            """,
            (payload, _utc_now_iso(), job_id),
        )


def load_recipe(job_id: str) -> Optional[RecipeOutput]:
    job = get_job(job_id)
    if not job or not job.get("recipe_json"):
        return None
    return RecipeOutput.model_validate_json(job["recipe_json"])
