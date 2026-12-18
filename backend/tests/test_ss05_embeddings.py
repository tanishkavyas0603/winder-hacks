import io
import json
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from botocore.exceptions import ClientError
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from main import app  # noqa: E402
from schemas import EvidenceSegment  # noqa: E402
from services.embedding_service import (  # noqa: E402
    BedrockEmbeddingProvider,
    DeterministicTestEmbeddingProvider,
    EmbeddingError,
    EmbeddingValidationError,
    build_evidence_text,
    validate_embedding_vector,
)


def _sample_segments() -> list[EvidenceSegment]:
    return [
        EvidenceSegment(
            segment_id="seg-001",
            job_id="job-emb-1",
            start_time=1.0,
            end_time=4.0,
            transcript="Kadhai garam karke thoda sa ghee daal do.",
            normalized_text="pan warm thoda ghee add",
            visual_description="One visible spoonful of melted ghee poured into kadhai.",
            action="add_ingredient",
            ingredient="ghee",
            frame_keys=["frames/job-emb-1/frame_001.jpg"],
            source_type="fused",
            quantity_status="observed",
            alignment_score=0.91,
            observed_quantity="1 visible spoonful",
            uncertainty_notes="Spoken phrase is approximate; visual frame shows '1 visible spoonful'.",
        ),
        EvidenceSegment(
            segment_id="seg-002",
            job_id="job-emb-1",
            start_time=10.0,
            end_time=14.0,
            transcript="Dhyan rakhen ki kadhai bhaari tale ki ho.",
            source_type="audio",
            quantity_status="unknown",
            alignment_score=None,
        ),
        EvidenceSegment(
            segment_id="seg-003",
            job_id="job-emb-1",
            start_time=15.0,
            end_time=18.0,
            visual_description="Cook hovers palm above pan to check heat.",
            action="gesture_heat_check",
            frame_keys=["frames/job-emb-1/frame_002.jpg"],
            source_type="visual",
            quantity_status="unknown",
            alignment_score=None,
        ),
    ]


def test_build_evidence_text_for_fused_audio_and_visual():
    fused, audio_only, visual_only = _sample_segments()

    fused_text = build_evidence_text(fused)
    assert "Source: fused (1.00s-4.00s)" in fused_text
    assert "Transcript: Kadhai garam karke thoda sa ghee daal do." in fused_text
    assert "Visual: One visible spoonful of melted ghee poured into kadhai." in fused_text
    assert "Observed Quantity: 1 visible spoonful (status: observed)" in fused_text
    assert "https://" not in fused_text
    assert "AKIA" not in fused_text

    audio_text = build_evidence_text(audio_only)
    assert "Source: audio (10.00s-14.00s)" in audio_text
    assert "Visual:" not in audio_text

    visual_text = build_evidence_text(visual_only)
    assert "Source: visual (15.00s-18.00s)" in visual_text
    assert "Transcript:" not in visual_text
    assert "Action: gesture_heat_check" in visual_text


def test_validate_embedding_vector_rejects_bad_shapes_and_non_finite():
    assert validate_embedding_vector([0.1, 0.2, 0.3], 3) == [0.1, 0.2, 0.3]

    with pytest.raises(EmbeddingValidationError):
        validate_embedding_vector([], 3)
    with pytest.raises(EmbeddingValidationError):
        validate_embedding_vector([0.1, 0.2], 3)
    with pytest.raises(EmbeddingValidationError):
        validate_embedding_vector([0.1, float("nan"), 0.3], 3)
    with pytest.raises(EmbeddingValidationError):
        validate_embedding_vector([0.1, float("inf"), 0.3], 3)
    with pytest.raises(EmbeddingValidationError):
        validate_embedding_vector(["bad", 0.2, 0.3], 3)


def test_bedrock_embedding_provider_mocked_request_and_response():
    mock_client = MagicMock()
    expected_vec = [0.01] * 1024
    mock_client.invoke_model.return_value = {
        "body": io.BytesIO(json.dumps({"embedding": expected_vec}).encode("utf-8"))
    }

    provider = BedrockEmbeddingProvider(
        model_id="amazon.titan-embed-text-v2:0",
        dimensions=1024,
        bedrock_client=mock_client,
    )
    vec = provider.embed_text("thoda sa ghee daal do")
    assert len(vec) == 1024
    mock_client.invoke_model.assert_called_once()
    call_kwargs = mock_client.invoke_model.call_args.kwargs
    assert call_kwargs["modelId"] == "amazon.titan-embed-text-v2:0"
    sent_body = json.loads(call_kwargs["body"])
    assert sent_body == {
        "inputText": "thoda sa ghee daal do",
        "dimensions": 1024,
        "normalize": True,
    }


def test_bedrock_embedding_empty_malformed_throttling_and_missing_creds():
    mock_client = MagicMock()
    provider = BedrockEmbeddingProvider(
        dimensions=4,
        bedrock_client=mock_client,
        max_retries=1,
        retry_delay_sec=0.0,
    )

    with pytest.raises(ValueError):
        provider.embed_text("   ")

    # Malformed JSON response
    mock_client.invoke_model.return_value = {"body": io.BytesIO(b"not-json")}
    with pytest.raises(EmbeddingValidationError):
        provider.embed_text("ghee")

    # Throttling retry then success
    throttle_err = ClientError(
        {"Error": {"Code": "ThrottlingException", "Message": "Rate exceeded"}},
        "InvokeModel",
    )
    mock_client.invoke_model.side_effect = [
        throttle_err,
        {"body": io.BytesIO(json.dumps({"embedding": [0.5, 0.5, 0.5, 0.5]}).encode("utf-8"))},
    ]
    vec = provider.embed_text("ghee")
    assert vec == [0.5, 0.5, 0.5, 0.5]

    # Timeout failure after retries
    mock_client.invoke_model.side_effect = TimeoutError("timed out")
    with pytest.raises(EmbeddingError):
        provider.embed_text("ghee")

    # Missing AWS credentials when no client injected
    with patch("services.embedding_service.get_settings") as mock_get_settings:
        mock_sess = MagicMock()
        mock_sess.get_credentials.return_value = None
        mock_settings = MagicMock(
            embedding_model_id="amazon.titan-embed-text-v2:0",
            embedding_dimensions=4,
        )
        mock_settings.build_boto3_session.return_value = mock_sess
        mock_get_settings.return_value = mock_settings

        no_cred_provider = BedrockEmbeddingProvider(dimensions=4)
        with pytest.raises(EmbeddingError, match="AWS credentials"):
            no_cred_provider.embed_text("ghee")


def test_deterministic_test_provider_and_offline_health_demo():
    provider = DeterministicTestEmbeddingProvider(dimensions=64)
    v1 = provider.embed_text("thoda sa ghee")
    v2 = provider.embed_text("thoda sa ghee")
    assert v1 == v2
    assert len(v1) == 64

    with TestClient(app) as client:
        assert client.get("/api/health").status_code == 200
        assert client.get("/api/demo-recipe").status_code == 200
