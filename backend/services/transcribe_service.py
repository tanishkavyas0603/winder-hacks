import json
import logging
import re
import time
from typing import Any
from urllib.parse import urlparse

import httpx
from botocore.exceptions import BotoCoreError, ClientError

from config import get_settings
from schemas import TranscriptSegment
from services.s3_service import get_boto3_client

logger = logging.getLogger(__name__)

HINGLISH_ACTION_KEYWORDS = (
    "daal",
    "dal",
    "thoda",
    "chamach",
    "chammach",
    "bhun",
    "bhoon",
    "rang",
    "pak",
    "paka",
    "gas",
    "namak",
    "haldi",
    "ghee",
    "oil",
    "tel",
)


def _infer_media_format(s3_key: str) -> str:
    ext = s3_key.rsplit(".", 1)[-1].lower() if "." in s3_key else "mp4"
    supported = {"mp3", "mp4", "wav", "flac", "ogg", "amr", "webm", "m4a", "mov"}
    if ext == "mov":
        return "mp4"
    return ext if ext in supported else "mp4"


def find_hinglish_keywords(text: str) -> list[str]:
    lowered = text.lower()
    found: list[str] = []
    for kw in HINGLISH_ACTION_KEYWORDS:
        if re.search(rf"\b{re.escape(kw)}\w*", lowered):
            found.append(kw)
    return sorted(set(found))


def group_transcribe_items_into_segments(
    transcribe_payload: dict[str, Any],
    max_segment_duration: float = 10.0,
    silence_gap_threshold: float = 1.2,
) -> list[TranscriptSegment]:
    """Group word-level Amazon Transcribe items into natural spoken clauses."""
    results = transcribe_payload.get("results", {})
    items = results.get("items", [])
    detected_lang = results.get("language_code")

    if not items:
        transcripts = results.get("transcripts", [])
        full_text = transcripts[0].get("transcript", "").strip() if transcripts else ""
        if full_text:
            return [
                TranscriptSegment(
                    segment_index=0,
                    start_time=0.0,
                    end_time=5.0,
                    transcript_text=full_text,
                    language_code=detected_lang,
                    matched_keywords=find_hinglish_keywords(full_text),
                )
            ]
        return []

    segments: list[TranscriptSegment] = []
    current_tokens: list[str] = []
    seg_start: float | None = None
    seg_end: float | None = None

    def flush_segment() -> None:
        nonlocal current_tokens, seg_start, seg_end
        if not current_tokens or seg_start is None or seg_end is None:
            current_tokens = []
            seg_start = None
            seg_end = None
            return
        text = " ".join(current_tokens)
        text = re.sub(r"\s+([.,?!।])", r"\1", text).strip()
        if text:
            segments.append(
                TranscriptSegment(
                    segment_index=len(segments),
                    start_time=round(seg_start, 2),
                    end_time=round(max(seg_end, seg_start + 0.5), 2),
                    transcript_text=text,
                    language_code=detected_lang,
                    matched_keywords=find_hinglish_keywords(text),
                )
            )
        current_tokens = []
        seg_start = None
        seg_end = None

    for item in items:
        item_type = item.get("type")
        alternatives = item.get("alternatives", [])
        content = alternatives[0].get("content", "") if alternatives else ""
        if not content:
            continue

        if item_type == "punctuation":
            if current_tokens:
                current_tokens[-1] = f"{current_tokens[-1]}{content}"
            if content in {".", "?", "!", "।"}:
                flush_segment()
            continue

        start_str = item.get("start_time")
        end_str = item.get("end_time")
        if start_str is None or end_str is None:
            current_tokens.append(content)
            continue

        word_start = float(start_str)
        word_end = float(end_str)

        if seg_start is None:
            seg_start = word_start
            seg_end = word_end
            current_tokens.append(content)
            continue

        assert seg_end is not None
        silence_gap = word_start - seg_end
        projected_duration = word_end - seg_start

        if silence_gap > silence_gap_threshold or projected_duration > max_segment_duration:
            flush_segment()
            seg_start = word_start
            seg_end = word_end
            current_tokens.append(content)
        else:
            current_tokens.append(content)
            seg_end = word_end

    flush_segment()
    return segments


def _download_transcript_json(transcript_file_uri: str) -> dict[str, Any]:
    """Download Amazon Transcribe JSON output either via HTTPS URL or S3 URI."""
    if transcript_file_uri.startswith("s3://"):
        parsed = urlparse(transcript_file_uri)
        bucket = parsed.netloc
        key = parsed.path.lstrip("/")
        s3 = get_boto3_client("s3")
        obj = s3.get_object(Bucket=bucket, Key=key)
        return json.loads(obj["Body"].read().decode("utf-8"))

    with httpx.Client(timeout=60.0) as client:
        resp = client.get(transcript_file_uri)
        resp.raise_for_status()
        return resp.json()


def transcribe_video(
    job_id: str,
    s3_key: str,
    poll_interval_sec: float = 5.0,
    timeout_sec: float = 600.0,
) -> list[TranscriptSegment]:
    """Run Amazon Transcribe with IdentifyLanguage=['hi-IN', 'en-IN'] and return segments."""
    settings = get_settings()
    transcribe = get_boto3_client("transcribe")

    media_uri = f"s3://{settings.s3_bucket_name}/{s3_key}"
    transcribe_job_name = f"andaaz-se-{job_id}-{int(time.time())}"
    media_format = _infer_media_format(s3_key)

    try:
        logger.info(
            "Starting Amazon Transcribe job=%s media=%s format=%s",
            transcribe_job_name,
            media_uri,
            media_format,
        )
        transcribe.start_transcription_job(
            TranscriptionJobName=transcribe_job_name,
            Media={"MediaFileUri": media_uri},
            MediaFormat=media_format,
            IdentifyLanguage=True,
            LanguageOptions=["hi-IN", "en-IN"],
        )
    except (BotoCoreError, ClientError) as exc:
        logger.exception("Failed to start Amazon Transcribe job %s", transcribe_job_name)
        raise RuntimeError(f"Amazon Transcribe start failed: {exc}") from exc

    deadline = time.monotonic() + timeout_sec
    transcript_uri: str | None = None

    while time.monotonic() < deadline:
        try:
            resp = transcribe.get_transcription_job(
                TranscriptionJobName=transcribe_job_name
            )
        except (BotoCoreError, ClientError) as exc:
            logger.exception("Failed polling Amazon Transcribe job %s", transcribe_job_name)
            raise RuntimeError(f"Amazon Transcribe polling failed: {exc}") from exc

        job_info = resp["TranscriptionJob"]
        status = job_info["TranscriptionJobStatus"]
        logger.info("Transcribe job=%s status=%s", transcribe_job_name, status)

        if status == "COMPLETED":
            transcript_uri = job_info["Transcript"]["TranscriptFileUri"]
            break
        if status == "FAILED":
            reason = job_info.get("FailureReason", "Unknown Transcribe failure")
            raise RuntimeError(f"Amazon Transcribe failed: {reason}")

        time.sleep(poll_interval_sec)

    if not transcript_uri:
        raise TimeoutError(
            f"Amazon Transcribe job '{transcribe_job_name}' timed out after {timeout_sec}s"
        )

    payload = _download_transcript_json(transcript_uri)
    segments = group_transcribe_items_into_segments(payload)
    logger.info(
        "Transcribe job=%s produced %d timestamped segments",
        transcribe_job_name,
        len(segments),
    )
    return segments
