import logging
from pathlib import Path

import cv2

from config import get_settings
from schemas import KeyframeMetadata, TranscriptSegment
from services.s3_service import (
    download_file_from_s3,
    generate_presigned_get_url,
    upload_file_to_s3,
)
from services.transcribe_service import find_hinglish_keywords

logger = logging.getLogger(__name__)


def plan_keyframe_timestamps(
    segments: list[TranscriptSegment],
    video_duration_sec: float,
    dedupe_window_sec: float = 0.75,
) -> list[tuple[float, int | None, str]]:
    """Plan midpoint + Hinglish action/measurement keyframe timestamps."""
    candidates: list[tuple[float, int | None, str]] = []

    for seg in segments:
        mid = round((seg.start_time + seg.end_time) / 2.0, 2)
        candidates.append((mid, seg.segment_index, "segment_midpoint"))

        keywords = seg.matched_keywords or find_hinglish_keywords(seg.transcript_text)
        if keywords:
            # Capture visual action context around vague measurements / transformations
            span = max(seg.end_time - seg.start_time, 1.0)
            early_t = round(seg.start_time + 0.2 * span, 2)
            late_t = round(seg.start_time + 0.8 * span, 2)
            reason = f"hinglish_keyword:{','.join(keywords[:3])}"
            candidates.append((early_t, seg.segment_index, reason))
            candidates.append((late_t, seg.segment_index, reason))

    if not candidates and video_duration_sec > 0:
        # Fallback if video has minimal/no speech
        step = max(video_duration_sec / 6.0, 2.0)
        t = 1.0
        while t < video_duration_sec and len(candidates) < 8:
            candidates.append((round(t, 2), None, "fallback_interval"))
            t += step

    candidates.sort(key=lambda item: item[0])

    deduped: list[tuple[float, int | None, str]] = []
    for ts, seg_idx, reason in candidates:
        clamped_ts = min(max(ts, 0.0), max(video_duration_sec - 0.1, 0.0))
        if not deduped or abs(clamped_ts - deduped[-1][0]) >= dedupe_window_sec:
            deduped.append((round(clamped_ts, 2), seg_idx, reason))

    return deduped


def extract_and_upload_keyframes(
    job_id: str,
    s3_video_key: str,
    segments: list[TranscriptSegment],
) -> list[KeyframeMetadata]:
    """Download video locally, extract midpoint + keyword keyframes via OpenCV, upload to S3."""
    settings = get_settings()
    job_tmp_dir = settings.resolved_temp_dir / job_id
    job_tmp_dir.mkdir(parents=True, exist_ok=True)

    ext = Path(s3_video_key).suffix or ".mp4"
    local_video_path = job_tmp_dir / f"source{ext}"

    if not local_video_path.exists():
        try:
            download_file_from_s3(s3_video_key, local_video_path)
            capture_source = str(local_video_path)
        except Exception:
            logger.warning(
                "Falling back to presigned GET URL streaming for job=%s", job_id
            )
            capture_source = generate_presigned_get_url(s3_video_key)
    else:
        capture_source = str(local_video_path)

    cap = cv2.VideoCapture(capture_source)
    if not cap.isOpened():
        raise RuntimeError(f"OpenCV failed to open video for job '{job_id}'.")

    try:
        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        frame_count = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0.0
        duration_sec = (frame_count / fps) if fps > 0 and frame_count > 0 else (
            max((s.end_time for s in segments), default=30.0)
        )

        planned = plan_keyframe_timestamps(segments, duration_sec)
        logger.info(
            "Planned %d keyframes for job=%s (duration=%.2fs)",
            len(planned),
            job_id,
            duration_sec,
        )

        keyframes: list[KeyframeMetadata] = []
        for idx, (ts_sec, seg_idx, reason) in enumerate(planned):
            cap.set(cv2.CAP_PROP_POS_MSEC, ts_sec * 1000.0)
            ok, frame = cap.read()
            if not ok or frame is None:
                logger.warning("Could not decode frame at %.2fs for job=%s", ts_sec, job_id)
                continue

            # Resize large frames cleanly so Bedrock multimodal calls stay fast & crisp
            height, width = frame.shape[:2]
            max_width = 960
            if width > max_width:
                scale = max_width / float(width)
                frame = cv2.resize(
                    frame,
                    (max_width, int(height * scale)),
                    interpolation=cv2.INTER_AREA,
                )

            frame_filename = f"frame_{idx:03d}_{int(ts_sec * 1000)}ms.jpg"
            local_frame_path = job_tmp_dir / frame_filename
            cv2.imwrite(
                str(local_frame_path),
                frame,
                [int(cv2.IMWRITE_JPEG_QUALITY), 85],
            )

            s3_frame_key = f"frames/{job_id}/{frame_filename}"
            frame_url = upload_file_to_s3(
                local_frame_path,
                s3_frame_key,
                content_type="image/jpeg",
            )

            keyframes.append(
                KeyframeMetadata(
                    frame_index=idx,
                    timestamp=ts_sec,
                    segment_index=seg_idx,
                    trigger_reason=reason,
                    s3_key=s3_frame_key,
                    frame_url=frame_url,
                    local_path=str(local_frame_path),
                )
            )

        logger.info("Uploaded %d keyframes to S3 for job=%s", len(keyframes), job_id)
        return keyframes
    finally:
        cap.release()
