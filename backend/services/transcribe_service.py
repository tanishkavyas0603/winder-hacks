import json
import logging
import re
import time
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlparse

import httpx
from botocore.exceptions import BotoCoreError, ClientError

from config import get_settings
from schemas import TranscriptSegment
from services.s3_service import cleanup_temp_dir, download_file_from_s3, get_boto3_client

logger = logging.getLogger(__name__)

SUPPORTED_TRANSCRIBE_LANGUAGES = {"auto", "hi-IN", "en-IN"}
SUPPORTED_TRANSCRIBE_PROVIDERS = {"aws", "local_whisper"}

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
    "doodh",
    "mawa",
    "khoya",
    "cheeni",
    "elaichi",
)

_HINGLISH_NORMALIZATIONS: tuple[tuple[str, str], ...] = (
    (r"\bthoda\s+sa\b", "a small amount (thoda sa)"),
    (r"\bandaaz\s+se\b", "by visual estimate (andaaz se)"),
    (r"\bchutki\s+bhar\b", "a pinch (chutki bhar)"),
    (r"\bmutthi\s+bhar\b", "a handful (mutthi bhar)"),
    (r"\bchamach\b|\bchammach\b", "spoonful (chamach)"),
    (r"\bdaal\s+do\b|\bdal\s+do\b", "add (daal do)"),
    (r"\bbhun\s+lo\b|\bbhoon\s+lo\b", "roast/saute (bhun lo)"),
    (r"\bdheemi\s+aanch\b", "low flame (dheemi aanch)"),
    (r"\brang\s+badal(?:ne)?\b", "color changes (rang badal)"),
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


def normalize_hinglish_text(text: str) -> str:
    """Create a beginner-readable normalized form without altering original speech."""
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    if not cleaned:
        return ""
    normalized = cleaned
    for pattern, replacement in _HINGLISH_NORMALIZATIONS:
        normalized = re.sub(pattern, replacement, normalized, flags=re.IGNORECASE)
    return normalized


def build_transcript_observations(
    segments: list[TranscriptSegment],
) -> list[dict[str, Any]]:
    """Produce reusable transcript observations preserving original speech & timestamps."""
    observations: list[dict[str, Any]] = []
    for seg in segments:
        observations.append(
            {
                "segment_index": seg.segment_index,
                "start_time": seg.start_time,
                "end_time": seg.end_time,
                "original_text": seg.transcript_text,
                "normalized_text": normalize_hinglish_text(seg.transcript_text),
                "language_code": seg.language_code,
                "matched_keywords": list(seg.matched_keywords),
            }
        )
    return observations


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


def _map_whisper_language(language_code: str) -> Optional[str]:
    if language_code == "hi-IN":
        return "hi"
    if language_code == "en-IN":
        return "en"
    return None


def _decode_audio_to_float32_mono_16k(video_path: Path):
    """Decode audio stream from MP4/MOV/WebM via PyAV without relying on metadata_errors kwarg."""
    import av
    import numpy as np

    chunks: list[np.ndarray] = []
    resampler = av.audio.resampler.AudioResampler(
        format="fltp",
        layout="mono",
        rate=16000,
    )
    with av.open(str(video_path), mode="r") as container:
        audio_streams = [s for s in container.streams if s.type == "audio"]
        if not audio_streams:
            return np.zeros((0,), dtype=np.float32)
        stream = audio_streams[0]
        for frame in container.decode(stream):
            for resampled in resampler.resample(frame):
                arr = resampled.to_ndarray()
                chunks.append(arr.reshape(-1).astype(np.float32, copy=False))
        for resampled in resampler.resample(None):
            arr = resampled.to_ndarray()
            chunks.append(arr.reshape(-1).astype(np.float32, copy=False))

    if not chunks:
        return np.zeros((0,), dtype=np.float32)
    return np.concatenate(chunks).astype(np.float32, copy=False)


def transcribe_with_local_whisper(
    job_id: str,
    s3_key: str,
    language_code: str = "auto",
    model_size: str = "base",
) -> list[TranscriptSegment]:
    """Explicitly opt-in local faster-whisper development fallback preserving timestamps."""
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise RuntimeError(
            "TRANSCRIBE_PROVIDER='local_whisper' requires the 'faster-whisper' package."
        ) from exc

    settings = get_settings()
    safe_job = re.sub(r"[^A-Za-z0-9._-]+", "_", job_id).strip("._") or "whisper_job"
    tmp_dir = settings.resolved_temp_dir / f"{safe_job}_whisper"
    ext = Path(s3_key).suffix or ".mp4"
    local_video = tmp_dir / f"source{ext}"

    try:
        download_file_from_s3(s3_key, local_video)
        audio_input = _decode_audio_to_float32_mono_16k(local_video)
        if getattr(audio_input, "size", 0) == 0:
            logger.warning("No audio samples decoded for job=%s", job_id)
            return []

        whisper_lang = _map_whisper_language(language_code)
        logger.info(
            "Running opt-in local faster-whisper (model=%s, lang=%s) for job=%s",
            model_size,
            whisper_lang or "auto",
            job_id,
        )
        model = WhisperModel(model_size, device="cpu", compute_type="int8")
        raw_segments, info = model.transcribe(
            audio_input,
            language=whisper_lang,
            vad_filter=True,
        )
        detected = getattr(info, "language", None)
        lang_label = (
            "hi-IN"
            if detected == "hi"
            else "en-IN"
            if detected == "en"
            else (language_code if language_code != "auto" else detected)
        )

        segments: list[TranscriptSegment] = []
        for raw in raw_segments:
            text = re.sub(r"\s+", " ", (getattr(raw, "text", "") or "").strip())
            if not text:
                continue
            start_t = round(max(0.0, float(getattr(raw, "start", 0.0))), 2)
            end_t = round(max(start_t + 0.5, float(getattr(raw, "end", start_t + 0.5))), 2)
            segments.append(
                TranscriptSegment(
                    segment_index=len(segments),
                    start_time=start_t,
                    end_time=end_t,
                    transcript_text=text,
                    language_code=lang_label,
                    matched_keywords=find_hinglish_keywords(text),
                )
            )
        logger.info(
            "Local faster-whisper produced %d timestamped segments for job=%s",
            len(segments),
            job_id,
        )
        return segments
    finally:
        cleanup_temp_dir(tmp_dir)


def transcribe_video(
    job_id: str,
    s3_key: str,
    poll_interval_sec: float = 5.0,
    timeout_sec: float = 600.0,
    language_code: Optional[str] = None,
    max_poll_errors: int = 3,
    provider: Optional[str] = None,
    whisper_model_size: Optional[str] = None,
) -> list[TranscriptSegment]:
    """Run Amazon Transcribe (default) or explicit opt-in local Whisper fallback."""
    if poll_interval_sec <= 0 or timeout_sec <= 0:
        raise ValueError("poll_interval_sec and timeout_sec must be positive.")

    selected_lang = (language_code or "auto").strip()
    if selected_lang not in SUPPORTED_TRANSCRIBE_LANGUAGES:
        raise ValueError(
            f"Unsupported language '{selected_lang}'. Supported: {sorted(SUPPORTED_TRANSCRIBE_LANGUAGES)}."
        )

    settings = get_settings()
    active_provider = (
        provider or getattr(settings, "transcribe_provider", "aws") or "aws"
    ).strip().lower()
    if active_provider not in SUPPORTED_TRANSCRIBE_PROVIDERS:
        raise ValueError(
            f"Unsupported transcribe provider '{active_provider}'. Supported: {sorted(SUPPORTED_TRANSCRIBE_PROVIDERS)}."
        )

    if active_provider == "local_whisper":
        model_size = (
            whisper_model_size or getattr(settings, "whisper_model_size", "base") or "base"
        ).strip()
        return transcribe_with_local_whisper(
            job_id=job_id,
            s3_key=s3_key,
            language_code=selected_lang,
            model_size=model_size,
        )

    transcribe = get_boto3_client("transcribe")

    media_uri = f"s3://{settings.s3_bucket_name}/{s3_key}"
    safe_job = re.sub(r"[^A-Za-z0-9._-]+", "-", job_id)[:40]
    transcribe_job_name = f"snow-sage-{safe_job}-{int(time.time())}"
    media_format = _infer_media_format(s3_key)

    start_kwargs: dict[str, Any] = {
        "TranscriptionJobName": transcribe_job_name,
        "Media": {"MediaFileUri": media_uri},
        "MediaFormat": media_format,
    }
    if selected_lang == "auto":
        start_kwargs["IdentifyLanguage"] = True
        start_kwargs["LanguageOptions"] = ["hi-IN", "en-IN"]
    else:
        start_kwargs["LanguageCode"] = selected_lang

    try:
        logger.info(
            "Starting Amazon Transcribe job=%s media=%s format=%s lang=%s",
            transcribe_job_name,
            media_uri,
            media_format,
            selected_lang,
        )
        transcribe.start_transcription_job(**start_kwargs)
    except (BotoCoreError, ClientError) as exc:
        logger.exception("Failed to start Amazon Transcribe job %s", transcribe_job_name)
        raise RuntimeError(f"Amazon Transcribe start failed: {exc}") from exc

    deadline = time.monotonic() + timeout_sec
    transcript_uri: str | None = None
    consecutive_errors = 0

    while time.monotonic() < deadline:
        try:
            resp = transcribe.get_transcription_job(
                TranscriptionJobName=transcribe_job_name
            )
            consecutive_errors = 0
        except (BotoCoreError, ClientError) as exc:
            consecutive_errors += 1
            logger.warning(
                "Transient error polling Transcribe job %s (%d/%d): %s",
                transcribe_job_name,
                consecutive_errors,
                max_poll_errors,
                exc,
            )
            if consecutive_errors >= max_poll_errors:
                raise RuntimeError(
                    f"Amazon Transcribe polling failed after {max_poll_errors} attempts: {exc}"
                ) from exc
            time.sleep(poll_interval_sec)
            continue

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
