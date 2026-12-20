import json
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from botocore.exceptions import BotoCoreError, ProfileNotFound
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from config import Settings, get_settings  # noqa: E402
from main import app  # noqa: E402
from schemas import KeyframeMetadata, TranscriptSegment  # noqa: E402
from services.transcribe_service import group_transcribe_items_into_segments  # noqa: E402

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture(autouse=True)
def _disable_ec2_metadata_in_offline_tests(monkeypatch):
    """Prevent offline tests from contacting EC2 IMDS while preserving EC2 IAM role support in prod."""
    monkeypatch.setenv("AWS_EC2_METADATA_DISABLED", "true")


def test_settings_static_and_session_token_credentials():
    cfg = Settings(
        _env_file=None,
        AWS_ACCESS_KEY_ID="AKIAEXAMPLE",
        AWS_SECRET_ACCESS_KEY="secret-example",
        AWS_SESSION_TOKEN="session-token-example",
        AWS_REGION="ap-south-1",
        S3_BUCKET_NAME="snow-sage-test-bucket",
    )
    assert cfg.aws_configured() is True
    with patch("config.boto3.Session") as mock_session:
        cfg.build_boto3_session()
        mock_session.assert_called_once_with(
            aws_access_key_id="AKIAEXAMPLE",
            aws_secret_access_key="secret-example",
            aws_session_token="session-token-example",
            region_name="ap-south-1",
        )


def test_settings_aws_profile_credentials():
    cfg = Settings(
        _env_file=None,
        AWS_PROFILE="tanishka-dev",
        AWS_REGION="us-east-1",
        S3_BUCKET_NAME="snow-sage-test-bucket",
    )
    mock_sess_instance = MagicMock()
    mock_sess_instance.get_credentials.return_value = object()
    with patch("config.boto3.Session", return_value=mock_sess_instance) as mock_session:
        assert cfg.aws_configured() is True
        mock_session.assert_called_once_with(
            profile_name="tanishka-dev",
            region_name="us-east-1",
        )


def test_settings_default_credential_chain_and_missing_bucket():
    cfg_no_bucket = Settings(_env_file=None, S3_BUCKET_NAME="")
    assert cfg_no_bucket.aws_configured() is False

    cfg_iam_role = Settings(_env_file=None, S3_BUCKET_NAME="snow-sage-test-bucket")
    mock_sess = MagicMock()
    mock_sess.get_credentials.return_value = object()
    with patch("config.boto3.Session", return_value=mock_sess) as mock_session:
        assert cfg_iam_role.aws_configured() is True
        mock_session.assert_called_once_with(region_name="ap-south-1")


def test_settings_no_credentials_or_botocore_error_returns_false():
    cfg = Settings(_env_file=None, S3_BUCKET_NAME="snow-sage-test-bucket")

    mock_sess_none = MagicMock()
    mock_sess_none.get_credentials.return_value = None
    with patch("config.boto3.Session", return_value=mock_sess_none):
        assert cfg.aws_configured() is False

    with patch("config.boto3.Session", side_effect=BotoCoreError()):
        assert cfg.aws_configured() is False

    cfg_bad_profile = Settings(
        _env_file=None,
        AWS_PROFILE="nonexistent-profile-xyz",
        S3_BUCKET_NAME="snow-sage-test-bucket",
    )
    with patch(
        "config.boto3.Session",
        side_effect=ProfileNotFound(profile="nonexistent-profile-xyz"),
    ):
        assert cfg_bad_profile.aws_configured() is False


def test_health_and_demo_without_aws_credentials(monkeypatch, tmp_path):
    for key in (
        "AWS_ACCESS_KEY_ID",
        "AWS_SECRET_ACCESS_KEY",
        "AWS_SESSION_TOKEN",
        "AWS_PROFILE",
        "S3_BUCKET_NAME",
    ):
        monkeypatch.delenv(key, raising=False)
    get_settings.cache_clear()
    offline_cfg = Settings(
        _env_file=None,
        AWS_ACCESS_KEY_ID="",
        AWS_SECRET_ACCESS_KEY="",
        S3_BUCKET_NAME="",
        SQLITE_DB_PATH=str(tmp_path / "offline.db"),
        TEMP_DIR=str(tmp_path / "tmp"),
    )
    with (
        patch("main.get_settings", return_value=offline_cfg),
        patch("config.boto3.Session", return_value=MagicMock(get_credentials=lambda: None)),
    ):
        with TestClient(app) as client:
            health = client.get("/api/health")
            assert health.status_code == 200
            data = health.json()
            assert data["status"] == "ok"
            assert data["aws_configured"] is False

            demo = client.get("/api/demo-recipe")
            assert demo.status_code == 200
            assert demo.json()["job_id"] == "demo-gajar-halwa"
    get_settings.cache_clear()


def test_synthetic_fixtures_are_valid_and_complete():
    transcribe_raw = json.loads(
        (FIXTURES_DIR / "transcribe_sample.json").read_text(encoding="utf-8")
    )
    segments = group_transcribe_items_into_segments(transcribe_raw)
    assert len(segments) == 2
    assert "thoda" in segments[0].matched_keywords

    seg_items = json.loads(
        (FIXTURES_DIR / "transcript_segments.json").read_text(encoding="utf-8")
    )
    parsed_segments = [TranscriptSegment.model_validate(item) for item in seg_items]
    assert len(parsed_segments) == 4

    kf_items = json.loads(
        (FIXTURES_DIR / "keyframes_metadata.json").read_text(encoding="utf-8")
    )
    parsed_keyframes = [KeyframeMetadata.model_validate(item) for item in kf_items]
    assert len(parsed_keyframes) == 4

    visual_events = json.loads(
        (FIXTURES_DIR / "ss02_visual_events.json").read_text(encoding="utf-8")
    )
    assert len(visual_events) == 3

    scenarios = json.loads(
        (FIXTURES_DIR / "evidence_scenarios.json").read_text(encoding="utf-8")
    )
    source_types = {s["source_type"] for s in scenarios["scenarios"]}
    assert source_types == {"fused", "audio", "visual"}
    assert "s3_not_found" in scenarios["aws_error_fixtures"]
    assert "transcribe_failed" in scenarios["aws_error_fixtures"]
    assert "bedrock_throttled" in scenarios["aws_error_fixtures"]
