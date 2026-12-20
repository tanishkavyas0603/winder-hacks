import json
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import cv2
import numpy as np
import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from schemas import TranscriptSegment  # noqa: E402
from services import s3_service, transcribe_service, video_service  # noqa: E402


FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


def test_s3_validate_video_upload_and_safe_keys():
    name, ct = s3_service.validate_video_upload(
        "halwa.mp4", "video/mp4; codecs=avc1", file_size_bytes=1024
    )
    assert name == "halwa.mp4"
    assert ct == "video/mp4"

    with pytest.raises(ValueError, match="Unsupported video format"):
        s3_service.validate_video_upload("halwa.avi", "video/mp4", 1024)

    with pytest.raises(ValueError, match="Unsupported content type"):
        s3_service.validate_video_upload("halwa.mp4", "text/plain", 1024)

    with pytest.raises(ValueError, match="empty"):
        s3_service.validate_video_upload("halwa.mp4", "video/mp4", 0)

    with pytest.raises(ValueError, match="exceeds"):
        s3_service.validate_video_upload(
            "halwa.mp4", "video/mp4", s3_service.MAX_VIDEO_UPLOAD_BYTES + 1
        )

    safe_key = s3_service.build_safe_s3_key("job-123", "../../evil name?.mp4")
    assert safe_key == "uploads/job-123/evil_name_.mp4"

    with pytest.raises(ValueError, match="Unsafe S3 object key"):
        s3_service.validate_s3_key("uploads/../secret.txt")


def test_s3_default_credential_chain_and_ttl_clamping(monkeypatch, tmp_path):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "")
    monkeypatch.setenv("S3_BUCKET_NAME", "snow-sage-private-test")
    monkeypatch.setenv("SQLITE_DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setenv("TEMP_DIR", str(tmp_path / "tmp"))

    from config import get_settings

    get_settings.cache_clear()

    fake_client = MagicMock()
    fake_client.generate_presigned_url.return_value = "https://s3.example/signed?X-Amz=1"
    fake_client.head_object.return_value = {
        "ContentLength": 2048,
        "ContentType": "video/mp4",
        "ETag": '"abc123"',
    }

    fake_session = MagicMock()
    fake_session.get_credentials.return_value = object()
    fake_session.client.return_value = fake_client

    with patch("services.s3_service.boto3.Session", return_value=fake_session):
        url = s3_service.generate_presigned_put_url(
            "uploads/job-1/clip.mp4",
            content_type="video/mp4",
            expires_in=99999,
            content_length=2048,
        )
        assert url.startswith("https://s3.example/")
        # TTL should be clamped to MAX_PRESIGNED_TTL_SEC (3600)
        assert fake_client.generate_presigned_url.call_args.kwargs["ExpiresIn"] == 3600

        meta = s3_service.ensure_s3_object_exists("uploads/job-1/clip.mp4")
        assert meta["content_length"] == 2048

        sample = tmp_path / "frame.jpg"
        sample.write_bytes(b"jpgbytes")
        stored_key = s3_service.upload_file_to_s3(
            sample,
            "frames/job-1/frame.jpg",
            return_presigned_url=False,
        )
        assert stored_key == "frames/job-1/frame.jpg"

    get_settings.cache_clear()


def test_transcribe_language_normalization_and_failure_handling(monkeypatch, tmp_path):
    monkeypatch.setenv("TRANSCRIBE_PROVIDER", "aws")
    monkeypatch.setenv("S3_BUCKET_NAME", "snow-sage-private-test")
    monkeypatch.setenv("SQLITE_DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setenv("TEMP_DIR", str(tmp_path / "tmp"))

    from config import get_settings

    get_settings.cache_clear()

    seg = TranscriptSegment(
        segment_index=0,
        start_time=2.0,
        end_time=6.0,
        transcript_text="Thoda sa ghee daal do.",
        language_code="hi-IN",
        matched_keywords=["thoda", "ghee", "daal"],
    )
    obs = transcribe_service.build_transcript_observations([seg])
    assert obs[0]["original_text"] == "Thoda sa ghee daal do."
    assert "a small amount (thoda sa)" in obs[0]["normalized_text"]
    assert obs[0]["start_time"] == 2.0
    assert obs[0]["end_time"] == 6.0

    fake_transcribe = MagicMock()
    fake_transcribe.get_transcription_job.return_value = {
        "TranscriptionJob": {
            "TranscriptionJobStatus": "FAILED",
            "FailureReason": "Media format invalid",
        }
    }

    with patch("services.transcribe_service.get_boto3_client", return_value=fake_transcribe):
        with pytest.raises(RuntimeError, match="Media format invalid"):
            transcribe_service.transcribe_video(
                job_id="job-fail",
                s3_key="uploads/job-fail/video.mp4",
                language_code="hi-IN",
                poll_interval_sec=0.01,
                timeout_sec=1.0,
            )
        assert fake_transcribe.start_transcription_job.call_args.kwargs["LanguageCode"] == "hi-IN"

    with pytest.raises(ValueError, match="Unsupported language"):
        transcribe_service.transcribe_video(
            job_id="job-bad-lang",
            s3_key="uploads/job-bad-lang/video.mp4",
            language_code="fr-FR",
        )

    get_settings.cache_clear()


def test_video_motion_burst_frame_cap_and_cleanup(monkeypatch, tmp_path):
    monkeypatch.setenv("S3_BUCKET_NAME", "snow-sage-private-test")
    monkeypatch.setenv("SQLITE_DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setenv("TEMP_DIR", str(tmp_path / "tmp"))

    from config import get_settings

    get_settings.cache_clear()

    job_id = "ss03-cv-job"
    video_path = tmp_path / "clip.mp4"
    writer = cv2.VideoWriter(
        str(video_path),
        cv2.VideoWriter_fourcc(*"mp4v"),
        10.0,
        (320, 240),
    )
    for i in range(60):
        frame = np.full((240, 320, 3), fill_value=(i * 4) % 255, dtype=np.uint8)
        writer.write(frame)
    writer.release()

    segments = [
        TranscriptSegment(
            segment_index=i,
            start_time=i * 1.0,
            end_time=(i + 1) * 1.0,
            transcript_text="Thoda ghee daal ke bhun lo.",
            matched_keywords=["thoda", "ghee", "daal", "bhun"],
        )
        for i in range(5)
    ]

    planned_capped = video_service.plan_keyframe_timestamps(
        segments=segments,
        video_duration_sec=6.0,
        max_frames=4,
        include_motion_bursts=True,
    )
    assert len(planned_capped) <= 4

    with (
        patch(
            "services.video_service.download_file_from_s3",
            side_effect=lambda _key, dest: dest.write_bytes(video_path.read_bytes()) and dest,
        ),
        patch(
            "services.video_service.upload_file_to_s3",
            side_effect=lambda _p, key, content_type=None, return_presigned_url=True: key,
        ),
    ):
        keyframes = video_service.extract_and_upload_keyframes(
            job_id=job_id,
            s3_video_key=f"uploads/{job_id}/clip.mp4",
            segments=segments[:2],
            max_frames=4,
            include_motion_bursts=True,
            return_presigned_urls=False,
        )
        assert 1 <= len(keyframes) <= 4
        manifest = video_service.build_frame_manifest(keyframes)
        assert all("amazonaws.com" not in item["s3_key"] for item in manifest)
        assert all(item["s3_key"].startswith(f"frames/{job_id}/") for item in manifest)

    video_service.cleanup_local_frames(job_id)
    assert not (get_settings().resolved_temp_dir / job_id).exists()
    get_settings.cache_clear()


def test_sanitized_fixtures_cover_required_edge_cases():
    transcript = json.loads((FIXTURES_DIR / "transcript.json").read_text(encoding="utf-8"))
    visuals = json.loads((FIXTURES_DIR / "visual_events.json").read_text(encoding="utf-8"))
    evidence = json.loads((FIXTURES_DIR / "evidence.json").read_text(encoding="utf-8"))

    relations = {s["timing_relation"] for s in transcript["segments"]}
    assert {
        "speech_before_action",
        "speech_after_action",
        "ambiguous_quantity",
        "audio_only",
    }.issubset(relations)

    visual_relations = {v["timing_relation"] for v in visuals["visual_events"]}
    assert {"silent_gesture", "visual_only"}.issubset(visual_relations)

    source_types = {e["source_type"] for e in evidence["evidence_segments"]}
    assert source_types == {"audio", "visual", "fused"}

    for rec in evidence["evidence_segments"]:
        assert 0 <= rec["start_time"] <= rec["end_time"] <= transcript["video_duration_sec"]
        for key in rec["frame_keys"]:
            assert "amazonaws.com" not in key
            assert "X-Amz-Signature" not in key
