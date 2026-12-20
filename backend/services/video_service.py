import logging
import shutil
from pathlib import Path
from typing import Any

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

DEFAULT_MAX_KEYFRAMES = 24
DEFAULT_MAX_FRAME_WIDTH = 960


def plan_keyframe_timestamps(
    segments: list[TranscriptSegment],
    video_duration_sec: float,
    dedupe_window_sec: float = 0.75,
    max_frames: int = DEFAULT_MAX_KEYFRAMES,
    include_motion_bursts: bool = False,
    motion_offset_sec: float = 0.4,
) -> list[tuple[float, int | None, str]]:
    """Plan midpoint + keyword keyframes (and optional motion bursts) within frame cap."""
    candidates: list[tuple[float, int | None, str]] = []

    for seg in segments:
        mid = round((seg.start_time + seg.end_time) / 2.0, 2)
        candidates.append((mid, seg.segment_index, "segment_midpoint"))

        keywords = seg.matched_keywords or find_hinglish_keywords(seg.transcript_text)
        if keywords:
            span = max(seg.end_time - seg.start_time, 1.0)
            early_t = round(seg.start_time + 0.2 * span, 2)
            late_t = round(seg.start_time + 0.8 * span, 2)
            reason = f"hinglish_keyword:{','.join(keywords[:3])}"
            candidates.append((early_t, seg.segment_index, reason))
            candidates.append((late_t, seg.segment_index, reason))

            if include_motion_bursts:
                candidates.append(
                    (
                        round(max(0.0, mid - motion_offset_sec), 2),
                        seg.segment_index,
                        f"motion_before:{keywords[0]}",
                    )
                )
                candidates.append(
                    (
                        round(mid + motion_offset_sec, 2),
                        seg.segment_index,
                        f"motion_after:{keywords[0]}",
                    )
                )

    if not candidates and video_duration_sec > 0:
        # Fallback for silent/visual-only cooking demonstrations
        step = max(video_duration_sec / 6.0, 2.0)
        t = 1.0
        while t < video_duration_sec and len(candidates) < 8:
            candidates.append((round(t, 2), None, "fallback_interval"))
            t += step

    candidates.sort(key=lambda item: item[0])

    deduped: list[tuple[float, int | None, str]] = []
    effective_window = min(dedupe_window_sec, 0.25) if include_motion_bursts else dedupe_window_sec
    for ts, seg_idx, reason in candidates:
        clamped_ts = min(max(ts, 0.0), max(video_duration_sec - 0.1, 0.0))
        if not deduped or abs(clamped_ts - deduped[-1][0]) >= effective_window:
            deduped.append((round(clamped_ts, 2), seg_idx, reason))

    if max_frames > 0 and len(deduped) > max_frames:
        # Evenly downsample while preserving first and last keyframes
        step = (len(deduped) - 1) / float(max_frames - 1) if max_frames > 1 else 1.0
        selected_indices = sorted(
            {round(i * step) for i in range(max_frames)}
        )
        deduped = [deduped[idx] for idx in selected_indices[:max_frames]]

    return deduped


def _resize_frame(frame, max_width: int):
    height, width = frame.shape[:2]
    if width > max_width:
        scale = max_width / float(width)
        return cv2.resize(
            frame,
            (max_width, int(height * scale)),
            interpolation=cv2.INTER_AREA,
        )
    return frame


def extract_and_upload_keyframes(
    job_id: str,
    s3_video_key: str,
    segments: list[TranscriptSegment],
    max_frames: int = DEFAULT_MAX_KEYFRAMES,
    max_width: int = DEFAULT_MAX_FRAME_WIDTH,
    include_motion_bursts: bool = False,
    return_presigned_urls: bool = True,
) -> list[KeyframeMetadata]:
    """Download video locally, extract timestamped keyframes via OpenCV, upload to S3."""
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
        duration_sec = (
            (frame_count / fps)
            if fps > 0 and frame_count > 0
            else max((s.end_time for s in segments), default=30.0)
        )

        planned = plan_keyframe_timestamps(
            segments=segments,
            video_duration_sec=duration_sec,
            max_frames=max_frames,
            include_motion_bursts=include_motion_bursts,
        )
        logger.info(
            "Planned %d keyframes for job=%s (duration=%.2fs, cap=%d)",
            len(planned),
            job_id,
            duration_sec,
            max_frames,
        )

        keyframes: list[KeyframeMetadata] = []
        for idx, (ts_sec, seg_idx, reason) in enumerate(planned):
            cap.set(cv2.CAP_PROP_POS_MSEC, ts_sec * 1000.0)
            ok, frame = cap.read()
            if not ok or frame is None:
                logger.warning(
                    "Could not decode frame at %.2fs for job=%s", ts_sec, job_id
                )
                continue

            frame = _resize_frame(frame, max_width=max_width)

            frame_filename = f"frame_{idx:03d}_{int(ts_sec * 1000)}ms.jpg"
            local_frame_path = job_tmp_dir / frame_filename
            cv2.imwrite(
                str(local_frame_path),
                frame,
                [int(cv2.IMWRITE_JPEG_QUALITY), 85],
            )

            s3_frame_key = f"frames/{job_id}/{frame_filename}"
            if return_presigned_urls:
                frame_url = upload_file_to_s3(
                    local_frame_path,
                    s3_frame_key,
                    content_type="image/jpeg",
                )
            else:
                frame_url = upload_file_to_s3(
                    local_frame_path,
                    s3_frame_key,
                    content_type="image/jpeg",
                    return_presigned_url=False,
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


def build_frame_manifest(keyframes: list[KeyframeMetadata]) -> list[dict[str, Any]]:
    """Build sanitized frame manifest referencing S3 keys only (no expiring URLs)."""
    return [
        {
            "frame_id": f"frame-{kf.frame_index:03d}",
            "frame_index": kf.frame_index,
            "timestamp": kf.timestamp,
            "segment_index": kf.segment_index,
            "trigger_reason": kf.trigger_reason,
            "s3_key": kf.s3_key,
        }
        for kf in keyframes
    ]


def cleanup_local_frames(job_id: str, keep_source: bool = False) -> None:
    """Delete temporary extracted frames (and optionally source video) for a job."""
    settings = get_settings()
    job_tmp_dir = settings.resolved_temp_dir / job_id
    if not job_tmp_dir.exists():
        return
    if not keep_source:
        shutil.rmtree(job_tmp_dir, ignore_errors=True)
        return
    for item in job_tmp_dir.iterdir():
        if item.name.startswith("frame_") and item.is_file():
            item.unlink(missing_ok=True)
