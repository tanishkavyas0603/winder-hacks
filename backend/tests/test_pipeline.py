import json
import sys
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np
from fastapi.testclient import TestClient

# Ensure backend directory is importable when pytest runs from repo root or backend/
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from agents.recipe_agent import (  # noqa: E402
    get_transcript_segments,
    validate_recipe_schema,
)
from db import create_job, init_db, save_transcript_segments  # noqa: E402
from main import app  # noqa: E402
from schemas import JobStatus, RecipeOutput, TranscriptSegment  # noqa: E402
from services.transcribe_service import (  # noqa: E402
    find_hinglish_keywords,
    group_transcribe_items_into_segments,
)
from services.video_service import (  # noqa: E402
    extract_and_upload_keyframes,
    plan_keyframe_timestamps,
)


def test_hinglish_keyword_detection():
    found = find_hinglish_keywords(
        "Ab isme thoda sa ghee aur namak daal ke rang badalne tak bhuno"
    )
    assert "thoda" in found
    assert "ghee" in found
    assert "namak" in found
    assert "daal" in found
    assert "rang" in found
    assert "bhun" in found


def test_transcribe_word_grouping():
    payload = {
        "results": {
            "language_code": "hi-IN",
            "items": [
                {
                    "type": "pronunciation",
                    "start_time": "1.0",
                    "end_time": "1.4",
                    "alternatives": [{"content": "Thoda"}],
                },
                {
                    "type": "pronunciation",
                    "start_time": "1.45",
                    "end_time": "1.7",
                    "alternatives": [{"content": "ghee"}],
                },
                {
                    "type": "pronunciation",
                    "start_time": "1.75",
                    "end_time": "2.1",
                    "alternatives": [{"content": "daal"}],
                },
                {
                    "type": "pronunciation",
                    "start_time": "2.15",
                    "end_time": "2.4",
                    "alternatives": [{"content": "do"}],
                },
                {"type": "punctuation", "alternatives": [{"content": "."}]},
                {
                    "type": "pronunciation",
                    "start_time": "4.5",
                    "end_time": "5.0",
                    "alternatives": [{"content": "Rang"}],
                },
                {
                    "type": "pronunciation",
                    "start_time": "5.1",
                    "end_time": "5.6",
                    "alternatives": [{"content": "sunehra"}],
                },
                {
                    "type": "pronunciation",
                    "start_time": "5.7",
                    "end_time": "6.1",
                    "alternatives": [{"content": "pakao"}],
                },
                {"type": "punctuation", "alternatives": [{"content": "."}]},
            ],
        }
    }

    segments = group_transcribe_items_into_segments(payload)
    assert len(segments) == 2
    assert segments[0].transcript_text == "Thoda ghee daal do."
    assert segments[0].start_time == 1.0
    assert "ghee" in segments[0].matched_keywords
    assert segments[1].transcript_text == "Rang sunehra pakao."


def test_plan_keyframe_timestamps_adds_extra_frames_on_keywords():
    segments = [
        TranscriptSegment(
            segment_index=0,
            start_time=0.0,
            end_time=6.0,
            transcript_text="Gajar ko kaddukas kar lo.",
            matched_keywords=[],
        ),
        TranscriptSegment(
            segment_index=1,
            start_time=8.0,
            end_time=16.0,
            transcript_text="Thoda ghee daal ke bhun lo.",
            matched_keywords=["thoda", "ghee", "daal", "bhun"],
        ),
    ]
    planned = plan_keyframe_timestamps(segments, video_duration_sec=20.0)
    assert len(planned) == 4
    timestamps = [item[0] for item in planned]
    assert 3.0 in timestamps
    assert 12.0 in timestamps


def test_strands_tools_validation_and_transcript_lookup(tmp_path, monkeypatch):
    from config import get_settings

    monkeypatch.setenv("SQLITE_DB_PATH", str(tmp_path / "test_tools.db"))
    get_settings.cache_clear()
    try:
        init_db()
        test_job_id = "test-tool-job-001"
        create_job(
            job_id=test_job_id,
            filename="test.mp4",
            s3_key="uploads/test-tool-job-001/test.mp4",
            status=JobStatus.AGENT_SYNTHESIS,
        )
        save_transcript_segments(
            test_job_id,
            [
                TranscriptSegment(
                    segment_index=0,
                    start_time=1.0,
                    end_time=5.0,
                    transcript_text="Thoda sa ghee daal do.",
                    language_code="hi-IN",
                    matched_keywords=["thoda", "ghee", "daal"],
                )
            ],
        )

        seg_out = json.loads(get_transcript_segments(test_job_id))
        assert seg_out["segment_count"] == 1
        assert seg_out["segments"][0]["transcript_text"] == "Thoda sa ghee daal do."

        valid_payload = {
            "title": "Quick Jeera Tadka",
            "prep_summary": "Prep: 2 mins",
            "ingredients": [
                {
                    "name": "Ghee",
                    "spoken_estimate": "thoda sa ghee",
                    "calibrated_quantity": "1 tbsp",
                    "confidence": "medium",
                }
            ],
            "steps": [
                {
                    "step_number": 1,
                    "start_time": 1.0,
                    "end_time": 5.0,
                    "original_hinglish_quote": "Thoda sa ghee daal do.",
                    "clear_english_instruction": "Add 1 tbsp ghee to the hot pan.",
                    "visual_checkpoint_description": "Ghee shimmers gently without smoking.",
                    "keyframe_url": "",
                    "pro_tip": "Use medium heat.",
                }
            ],
        }
        res_ok = json.loads(validate_recipe_schema(json.dumps(valid_payload)))
        assert res_ok["valid"] is True

        res_bad = json.loads(validate_recipe_schema('{"title": "Incomplete"}'))
        assert res_bad["valid"] is False
        assert len(res_bad["errors"]) >= 1
    finally:
        get_settings.cache_clear()


def test_opencv_keyframe_extraction_on_synthetic_video(tmp_path):
    job_id = "test-cv-job"
    video_path = tmp_path / "sample.mp4"
    writer = cv2.VideoWriter(
        str(video_path),
        cv2.VideoWriter_fourcc(*"mp4v"),
        10.0,
        (320, 240),
    )
    for i in range(40):
        frame = np.full((240, 320, 3), fill_value=(i * 5) % 255, dtype=np.uint8)
        writer.write(frame)
    writer.release()

    segments = [
        TranscriptSegment(
            segment_index=0,
            start_time=0.5,
            end_time=3.5,
            transcript_text="Thoda ghee daal ke pakao.",
            matched_keywords=["thoda", "ghee", "daal", "pak"],
        )
    ]

    with (
        patch("services.video_service.download_file_from_s3", return_value=video_path),
        patch(
            "services.video_service.upload_file_to_s3",
            side_effect=lambda local_p, key, content_type=None: f"https://s3.example/{key}",
        ),
    ):
        from config import get_settings

        settings = get_settings()
        job_dir = settings.resolved_temp_dir / job_id
        job_dir.mkdir(parents=True, exist_ok=True)
        local_target = job_dir / "source.mp4"
        local_target.write_bytes(video_path.read_bytes())

        keyframes = extract_and_upload_keyframes(
            job_id=job_id,
            s3_video_key=f"uploads/{job_id}/sample.mp4",
            segments=segments,
        )
        assert len(keyframes) >= 2
        assert all(kf.frame_url.startswith("https://s3.example/frames/") for kf in keyframes)


def test_api_health_demo_and_upload_url_mocked():
    with TestClient(app) as client:
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"

        demo = client.get("/api/demo-recipe")
        assert demo.status_code == 200
        body = demo.json()
        assert body["is_demo"] is True
        assert body["status"] == "COMPLETED"
        validated = RecipeOutput.model_validate(body["recipe"])
        assert len(validated.steps) == 6

        svg_resp = client.get("/api/demo/frames/1.svg")
        assert svg_resp.status_code == 200
        assert "image/svg+xml" in svg_resp.headers["content-type"]

        missing_job = client.post("/api/jobs/non-existent/process")
        assert missing_job.status_code == 404

        with patch(
            "main.generate_presigned_put_url",
            return_value="https://s3.example/presigned-put",
        ):
            up = client.post(
                "/api/upload-url",
                json={"filename": "My Halwa Video.mp4", "content_type": "video/mp4"},
            )
            assert up.status_code == 200
            up_data = up.json()
            assert up_data["upload_url"] == "https://s3.example/presigned-put"
            assert up_data["s3_key"].startswith("uploads/")
