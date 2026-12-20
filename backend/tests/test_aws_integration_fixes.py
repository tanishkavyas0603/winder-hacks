import sys
import types
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from botocore.exceptions import ClientError

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from services import s3_service, transcribe_service  # noqa: E402


def test_resolve_service_region_and_boto3_client_routing(monkeypatch, tmp_path):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "")
    monkeypatch.setenv("S3_BUCKET_NAME", "snow-sage-sydney-test")
    monkeypatch.setenv("SQLITE_DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setenv("TEMP_DIR", str(tmp_path / "tmp"))

    fake_settings = SimpleNamespace(
        aws_region="ap-southeast-2",
        s3_region="ap-southeast-2",
        transcribe_region="ap-southeast-2",
        bedrock_region="us-west-2",
        s3_bucket_name="snow-sage-sydney-test",
        aws_access_key_id="",
        aws_secret_access_key="",
        aws_session_token="",
        aws_profile="snowsage-dev",
    )

    assert s3_service.resolve_service_region("s3", fake_settings) == "ap-southeast-2"
    assert s3_service.resolve_service_region("transcribe", fake_settings) == "ap-southeast-2"
    assert s3_service.resolve_service_region("bedrock-runtime", fake_settings) == "us-west-2"

    fake_session = MagicMock()
    fake_session.get_credentials.return_value = object()

    with (
        patch("services.s3_service.get_settings", return_value=fake_settings),
        patch("services.s3_service.boto3.Session", return_value=fake_session) as mock_sess,
    ):
        s3_service.get_boto3_client("s3")
        mock_sess.assert_called_with(
            region_name="ap-southeast-2",
            profile_name="snowsage-dev",
        )

        s3_service.get_boto3_client("bedrock-runtime", require_bucket=False)
        mock_sess.assert_called_with(
            region_name="us-west-2",
            profile_name="snowsage-dev",
        )


def test_transcribe_aws_remains_default_and_does_not_silently_fallback(monkeypatch, tmp_path):
    monkeypatch.setenv("TRANSCRIBE_PROVIDER", "aws")
    monkeypatch.setenv("S3_BUCKET_NAME", "snow-sage-sydney-test")
    monkeypatch.setenv("SQLITE_DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setenv("TEMP_DIR", str(tmp_path / "tmp"))

    from config import get_settings

    get_settings.cache_clear()

    fake_transcribe = MagicMock()
    fake_transcribe.start_transcription_job.side_effect = ClientError(
        {"Error": {"Code": "AccessDeniedException", "Message": "SCP explicit deny"}},
        "StartTranscriptionJob",
    )

    with (
        patch("services.transcribe_service.get_boto3_client", return_value=fake_transcribe),
        patch("services.transcribe_service.transcribe_with_local_whisper") as mock_whisper,
    ):
        with pytest.raises(RuntimeError, match="Amazon Transcribe start failed"):
            transcribe_service.transcribe_video(
                job_id="job-scp-01",
                s3_key="uploads/job-scp-01/demo.mp4",
            )
        mock_whisper.assert_not_called()

    get_settings.cache_clear()


def test_transcribe_explicit_local_whisper_fallback_preserves_timestamps(monkeypatch, tmp_path):
    monkeypatch.setenv("S3_BUCKET_NAME", "snow-sage-sydney-test")
    monkeypatch.setenv("SQLITE_DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setenv("TEMP_DIR", str(tmp_path / "tmp"))

    from config import get_settings

    get_settings.cache_clear()

    class FakeWhisperModel:
        def __init__(self, model_size, device="cpu", compute_type="int8"):
            self.model_size = model_size
            self.device = device
            self.compute_type = compute_type

        def transcribe(self, audio_input, language=None, vad_filter=True):
            assert len(audio_input) > 0
            segments = [
                SimpleNamespace(start=1.25, end=4.8, text=" Thoda sa ghee daal do. "),
                SimpleNamespace(start=5.1, end=8.9, text=" Rang sunehra hone tak bhun lo. "),
            ]
            info = SimpleNamespace(language="hi")
            return segments, info

    fake_module = types.SimpleNamespace(WhisperModel=FakeWhisperModel)
    monkeypatch.setitem(sys.modules, "faster_whisper", fake_module)

    import numpy as np

    with (
        patch(
            "services.transcribe_service.download_file_from_s3",
            side_effect=lambda _key, dest: (
                dest.parent.mkdir(parents=True, exist_ok=True),
                dest.write_bytes(b"mp4bytes"),
                dest,
            )[-1],
        ),
        patch(
            "services.transcribe_service._decode_audio_to_float32_mono_16k",
            return_value=np.ones(16000, dtype=np.float32),
        ),
    ):
        segments = transcribe_service.transcribe_video(
            job_id="job-whisper-01",
            s3_key="uploads/job-whisper-01/halwa.mp4",
            provider="local_whisper",
            whisper_model_size="base",
        )

    assert len(segments) == 2
    assert segments[0].start_time == 1.25
    assert segments[0].end_time == 4.8
    assert segments[0].transcript_text == "Thoda sa ghee daal do."
    assert segments[0].language_code == "hi-IN"
    assert "ghee" in segments[0].matched_keywords
    assert "thoda" in segments[0].matched_keywords
    assert "bhun" in segments[1].matched_keywords
    assert not (tmp_path / "tmp" / "job-whisper-01_whisper").exists()

    get_settings.cache_clear()


def test_multiregion_settings_local_embeddings_and_embedded_qdrant(monkeypatch, tmp_path):
    from config import Settings, get_settings
    from schemas import EvidenceSegment
    from services.embedding_service import (
        LocalSentenceTransformerEmbeddingProvider,
        create_embedding_provider,
    )
    from services.vector_store import QdrantEvidenceStore

    cfg = Settings(
        _env_file=None,
        AWS_REGION="ap-southeast-2",
        S3_REGION="ap-southeast-2",
        TRANSCRIBE_REGION="ap-southeast-2",
        BEDROCK_REGION="us-west-2",
        EMBEDDING_REGION="us-west-2",
        EMBEDDING_PROVIDER="local_sentence_transformers",
        EMBEDDING_MODEL_ID="sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
        EMBEDDING_DIMENSIONS=384,
        QDRANT_URL="local",
        QDRANT_LOCAL_PATH=str(tmp_path / "qdrant_disk"),
        QDRANT_COLLECTION_NAME="snow_sage_evidence_v1_local_384",
    )
    assert cfg.resolved_s3_region == "ap-southeast-2"
    assert cfg.resolved_transcribe_region == "ap-southeast-2"
    assert cfg.resolved_bedrock_region == "us-west-2"
    assert cfg.resolved_embedding_region == "us-west-2"

    class FakeST:
        def encode(self, text, normalize_embeddings=True):
            assert normalize_embeddings is True
            vec = [0.0] * 384
            vec[0] = 1.0
            return vec

    monkeypatch.setenv("EMBEDDING_PROVIDER", "local_sentence_transformers")
    monkeypatch.setenv(
        "EMBEDDING_MODEL_ID",
        "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
    )
    monkeypatch.setenv("EMBEDDING_DIMENSIONS", "384")
    monkeypatch.setenv("QDRANT_URL", "local")
    monkeypatch.setenv("QDRANT_LOCAL_PATH", str(tmp_path / "qdrant_disk"))
    monkeypatch.setenv("QDRANT_COLLECTION_NAME", "snow_sage_evidence_v1_local_384")
    get_settings.cache_clear()

    provider = create_embedding_provider()
    assert isinstance(provider, LocalSentenceTransformerEmbeddingProvider)

    fake_provider = LocalSentenceTransformerEmbeddingProvider(
        model_id="sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
        dimensions=384,
        model_instance=FakeST(),
    )
    vec = fake_provider.embed_text("Thoda sa ghee daal do")
    assert len(vec) == 384

    seg = EvidenceSegment(
        segment_id="seg-01",
        job_id="job-local-qdrant",
        start_time=1.0,
        end_time=4.0,
        transcript="Thoda sa ghee daal do",
        visual_description="One spoonful of ghee added",
        action="add_ingredient",
        ingredient="ghee",
        frame_keys=["frames/job-local-qdrant/frame_001.jpg"],
        source_type="fused",
        quantity_status="observed",
        alignment_score=0.9,
        evidence_version=1,
    )

    store1 = QdrantEvidenceStore(
        collection_name="snow_sage_evidence_v1_local_384",
        expected_dimensions=384,
        expected_embedding_model="sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
        qdrant_url="local",
        local_path=str(tmp_path / "qdrant_disk"),
    )
    upserted = store1.upsert_evidence_points(
        "job-local-qdrant",
        [seg],
        [vec],
        "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
    )
    assert upserted == 1
    store1._get_client().close()

    # Re-open embedded Qdrant from disk to verify persistence across restarts
    store2 = QdrantEvidenceStore(
        collection_name="snow_sage_evidence_v1_local_384",
        expected_dimensions=384,
        expected_embedding_model="sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
        qdrant_url="local",
        local_path=str(tmp_path / "qdrant_disk"),
    )
    hits = store2.search_job_evidence("job-local-qdrant", vec, top_k=2)
    assert len(hits) == 1
    assert hits[0]["payload"]["segment_id"] == "seg-01"
    store2._get_client().close()
    get_settings.cache_clear()


def test_gemini_adapter_and_structured_rag_mocked(monkeypatch, tmp_path):
    from config import Settings, get_settings
    from schemas import EvidenceSegment
    from services.llm_adapter import build_strands_model
    from services.rag_service import (
        AnswerDraft,
        GeminiMultimodalAnswerGenerator,
        create_answer_generator,
    )
    from strands.models.gemini import GeminiModel

    cfg = Settings(
        _env_file=None,
        LLM_PROVIDER="gemini",
        GEMINI_API_KEY="dummy-test-key",
        GEMINI_MODEL="gemini-3.8-flash",
    )
    assert cfg.gemini_configured() is True
    assert cfg.active_llm_model_id == "gemini-3.8-flash"

    strands_model = build_strands_model(cfg, temperature=0.1)
    assert isinstance(strands_model, GeminiModel)
    assert strands_model.config["model_id"] == "gemini-3.8-flash"

    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "dummy-test-key")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.8-flash")
    get_settings.cache_clear()

    gen = create_answer_generator()
    assert isinstance(gen, GeminiMultimodalAnswerGenerator)

    captured = {}

    class FakeModels:
        def generate_content(self, **kwargs):
            captured.update(kwargs)
            draft = AnswerDraft(
                answer="One visible spoonful of ghee was added (~1 spoonful; exact ml unconfirmed).",
                status="partial",
                needs_clarification=True,
                uncertainty_reason="Visual estimate only; exact volume not stated.",
                cited_segment_ids=["seg-01"],
            )
            return type("Resp", (), {"text": draft.model_dump_json(), "parsed": draft})()

    fake_client = type("FakeClient", (), {"models": FakeModels()})()
    mocked_gen = GeminiMultimodalAnswerGenerator(client=fake_client)
    seg = EvidenceSegment(
        segment_id="seg-01",
        job_id="job-gem",
        start_time=1.0,
        end_time=4.0,
        transcript="Thoda sa ghee daal do",
        visual_description="One spoonful of ghee added",
        action="add_ingredient",
        ingredient="ghee",
        frame_keys=["frames/job-gem/frame_001.jpg"],
        source_type="fused",
        quantity_status="observed",
        alignment_score=0.9,
        evidence_version=1,
    )
    out = mocked_gen.generate(
        question="How much ghee?",
        evidence_items=[seg],
        images_by_segment_id={"seg-01": (b"\xff\xd8\xff\xd9", "jpeg")},
        current_time=2.5,
    )
    assert out.status == "partial"
    assert out.cited_segment_ids == ["seg-01"]
    assert captured["model"] == "gemini-3.8-flash"
    get_settings.cache_clear()
