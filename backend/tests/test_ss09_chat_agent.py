import io
import json
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from botocore.exceptions import ClientError
from fastapi.testclient import TestClient
from qdrant_client import QdrantClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from agents.chat_agent import (  # noqa: E402
    AgentOrchestrationError,
    AgentTimeoutError,
    AgentToolContext,
    CHAT_AGENT_SYSTEM_PROMPT,
    ModelBudgetExceededError,
    ToolBudgetExceededError,
    answer_job_question_agentic,
    build_job_agent_tools,
)
from config import get_settings  # noqa: E402
from db import (  # noqa: E402
    create_job,
    init_db,
    load_evidence_segments,
    save_evidence_segments,
    save_recipe,
    save_transcript_segments,
)
from demo_data import get_demo_recipe  # noqa: E402
from main import app  # noqa: E402
from schemas import EvidenceSegment, JobStatus, TranscriptSegment  # noqa: E402
from services.embedding_service import DeterministicTestEmbeddingProvider  # noqa: E402
from services.indexing_service import (  # noqa: E402
    index_job_evidence,
    search_job_evidence_segments,
)
from services.rag_service import (  # noqa: E402
    AnswerDraft,
    AnswerGenerator,
    BedrockThrottlingError,
    RAGInfrastructureError,
)
from services.vector_store import QdrantEvidenceStore, VectorStoreError  # noqa: E402


@pytest.fixture()
def agent_env(tmp_path, monkeypatch):
    monkeypatch.setenv("SQLITE_DB_PATH", str(tmp_path / "ss09_test.db"))
    monkeypatch.setenv("AWS_EC2_METADATA_DISABLED", "true")
    get_settings.cache_clear()
    init_db()

    provider = DeterministicTestEmbeddingProvider(dimensions=64)
    qdrant_client = QdrantClient(":memory:")
    store = QdrantEvidenceStore(
        collection_name="test_ss09_agent_64",
        expected_dimensions=64,
        expected_embedding_model=provider.model_id,
        client=qdrant_client,
    )
    yield provider, store, qdrant_client
    get_settings.cache_clear()


def _seed_full_job(job_id: str) -> None:
    create_job(
        job_id=job_id,
        filename=f"{job_id}.mp4",
        s3_key=f"uploads/{job_id}/video.mp4",
        status=JobStatus.COMPLETED,
    )
    save_transcript_segments(
        job_id,
        [
            TranscriptSegment(
                segment_index=0,
                start_time=1.0,
                end_time=4.0,
                transcript_text="Kadhai garam karke thoda sa ghee daal do.",
                language_code="hi-IN",
                matched_keywords=["thoda", "ghee", "daal"],
            )
        ],
    )
    save_evidence_segments(
        job_id,
        [
            EvidenceSegment(
                segment_id="seg-001",
                job_id=job_id,
                start_time=1.0,
                end_time=4.0,
                transcript="Kadhai garam karke thoda sa ghee daal do.",
                normalized_text="pan warm thoda ghee add",
                visual_description="One visible spoonful of melted ghee poured into kadhai.",
                action="add_ingredient",
                ingredient="ghee",
                frame_keys=[f"frames/{job_id}/f1.jpg"],
                source_type="fused",
                quantity_status="observed",
                alignment_score=0.91,
                observed_quantity="1 visible spoonful",
            ),
            EvidenceSegment(
                segment_id="seg-002",
                job_id=job_id,
                start_time=12.0,
                end_time=16.0,
                transcript="Dhyan rakhen ki aanch dheemi ho.",
                normalized_text="attention flame slow",
                source_type="audio",
                quantity_status="unknown",
                alignment_score=None,
            ),
            EvidenceSegment(
                segment_id="seg-003",
                job_id=job_id,
                start_time=20.0,
                end_time=24.0,
                visual_description="Cook hovers palm above pan to check heat.",
                action="gesture_heat_check",
                frame_keys=[f"frames/{job_id}/f3.jpg"],
                source_type="visual",
                quantity_status="unknown",
                alignment_score=None,
            ),
        ],
    )
    save_recipe(job_id, get_demo_recipe())


def test_all_six_agent_tools_and_argument_validation(agent_env):
    provider, store, _ = agent_env
    _seed_full_job("job-tools-1")
    _seed_full_job("job-other-99")
    index_job_evidence("job-tools-1", provider=provider, store=store)
    index_job_evidence("job-other-99", provider=provider, store=store)

    mock_s3 = MagicMock()
    mock_s3.get_object.return_value = {"Body": io.BytesIO(b"\xff\xd8\xff\xe0jpeg-bytes")}

    ctx = AgentToolContext(
        job_id="job-tools-1",
        provider=provider,
        store=store,
        max_tool_calls=10,
        max_model_calls=4,
        s3_client=mock_s3,
        vision_fn=lambda b, fmt, spoken, focus: "Golden melted ghee visible on spoon.",
    )
    tools = {t.__name__: t for t in build_job_agent_tools(ctx)}
    assert set(tools.keys()) == {
        "search_evidence",
        "get_transcript",
        "inspect_frame",
        "get_recipe_steps",
        "inspect_timestamp",
        "request_clarification",
    }

    # 1. search_evidence
    s_out = json.loads(tools["search_evidence"]("Kitna ghee daala?", top_k=3))
    assert s_out["untrusted_data"] is True
    assert s_out["count"] >= 1
    assert s_out["results"][0]["segment_id"] == "seg-001"

    # 2. get_transcript
    t_out = json.loads(tools["get_transcript"](0.0, 10.0))
    assert t_out["untrusted_data"] is True
    assert len(t_out["evidence_transcripts"]) == 1
    assert t_out["raw_transcript_segments"][0]["transcript_text"].startswith("Kadhai")

    # 3. inspect_frame (authorized)
    f_out = json.loads(tools["inspect_frame"]("seg-001", "check ghee amount"))
    assert f_out["image_inspected"] is True
    assert "Golden melted ghee" in f_out["visual_observation"]

    # 4. get_recipe_steps
    r_out = json.loads(tools["get_recipe_steps"]())
    assert r_out["available"] is True
    assert r_out["recipe"]["title"] == get_demo_recipe().title

    # 5. inspect_timestamp
    ts_out = json.loads(tools["inspect_timestamp"](21.0, 5.0))
    assert any(s["segment_id"] == "seg-003" for s in ts_out["segments"])

    # 6. request_clarification (must NOT modify SQLite)
    c_out = json.loads(tools["request_clarification"]("seg-001", "Confirm exact tbsp of ghee."))
    assert c_out["accepted"] is True
    assert c_out["persisted_evidence_modified"] is False
    assert len(load_evidence_segments("job-tools-1")) == 3

    # Invalid tool arguments & cross-job rejection
    with pytest.raises(ValueError):
        tools["search_evidence"](" ")
    with pytest.raises(ValueError):
        tools["get_transcript"](10.0, 2.0)
    with pytest.raises(ValueError):
        tools["inspect_timestamp"](-1.0)
    missing_frame = json.loads(tools["inspect_frame"]("seg-nonexistent"))
    assert "does not exist" in missing_frame["error"]


def test_agent_workflow_clarification_and_multimodal_grounding(agent_env):
    provider, store, _ = agent_env
    _seed_full_job("job-agent-1")
    index_job_evidence("job-agent-1", provider=provider, store=store)

    mock_s3 = MagicMock()
    mock_s3.get_object.return_value = {"Body": io.BytesIO(b"\xff\xd8\xff\xe0jpeg-bytes")}

    def simulated_runner(ctx, tools, question, current_time):
        tmap = {t.__name__: t for t in tools}
        tmap["search_evidence"](question, top_k=3)
        tmap["inspect_frame"]("seg-001", "ghee quantity")
        tmap["request_clarification"]("seg-001", "Could you confirm exact tablespoons of ghee?")
        return AnswerDraft(
            answer="Approximately 1 visible spoonful of ghee was observed; 'thoda sa' is approximate.",
            status="answered",
            needs_clarification=False,
            cited_segment_ids=["seg-001"],
        )

    res = answer_job_question_agentic(
        "job-agent-1",
        "Kitna ghee daala?",
        current_time=2.5,
        provider=provider,
        store=store,
        agent_runner=simulated_runner,
        s3_client=mock_s3,
        vision_fn=lambda b, fmt, spoken, focus: "1 visible spoonful melted ghee",
        url_generator=lambda k: f"https://s3.example/{k}",
    )
    assert res.status == "partial"
    assert res.needs_clarification is True
    assert "exact tablespoons" in (res.uncertainty_reason or "")
    assert res.grounding_mode == "multimodal_images"
    assert res.citations[0].segment_id == "seg-001"
    assert res.citations[0].frame_url == "https://s3.example/frames/job-agent-1/f1.jpg"


def test_unsupported_claim_guard_and_prompt_injection_safety(agent_env):
    provider, store, _ = agent_env
    _seed_full_job("job-guard-1")
    index_job_evidence("job-guard-1", provider=provider, store=store)

    assert "UNTRUSTED DATA" in CHAT_AGENT_SYSTEM_PROMPT

    def hallucinating_runner(ctx, tools, question, current_time):
        tmap = {t.__name__: t for t in tools}
        tmap["search_evidence"](question)
        return AnswerDraft(
            answer="Add 250 grams of sugar and bake for 40 minutes.",
            status="answered",
            needs_clarification=False,
            cited_segment_ids=["seg-999-fabricated"],
        )

    res = answer_job_question_agentic(
        "job-guard-1",
        "How much ghee?",
        provider=provider,
        store=store,
        agent_runner=hallucinating_runner,
    )
    # Fabricated answer MUST be replaced, never left intact
    assert "250 grams" not in res.answer
    assert res.status == "unknown"
    assert res.needs_clarification is True
    assert res.citations == []


def test_tool_and_model_budgets_timeout_and_baseline_fallback(agent_env):
    provider, store, _ = agent_env
    _seed_full_job("job-budget-1")
    index_job_evidence("job-budget-1", provider=provider, store=store)

    class FallbackGen(AnswerGenerator):
        def generate(self, question, evidence_items, images_by_segment_id, current_time=None):
            return AnswerDraft(
                answer="Fallback RAG: 1 visible spoonful observed.",
                status="partial",
                needs_clarification=True,
                cited_segment_ids=[evidence_items[0].segment_id],
            )

    def greedy_tool_runner(ctx, tools, question, current_time):
        tmap = {t.__name__: t for t in tools}
        for _ in range(5):
            tmap["get_recipe_steps"]()
        return AnswerDraft(answer="unreachable", status="answered", cited_segment_ids=[])

    # Without fallback, budget limit raises RAGInfrastructureError
    with pytest.raises(RAGInfrastructureError, match="maximum tool calls"):
        answer_job_question_agentic(
            "job-budget-1",
            "How much ghee?",
            provider=provider,
            store=store,
            agent_runner=greedy_tool_runner,
            max_tool_calls=2,
            allow_baseline_fallback=False,
        )

    # With controlled fallback enabled, recovers cleanly via SS-06 baseline RAG
    res_fb = answer_job_question_agentic(
        "job-budget-1",
        "How much ghee?",
        provider=provider,
        store=store,
        agent_runner=greedy_tool_runner,
        fallback_answer_generator=FallbackGen(),
        max_tool_calls=2,
        allow_baseline_fallback=True,
    )
    assert res_fb.answer == "Fallback RAG: 1 visible spoonful observed."
    assert res_fb.citations[0].segment_id == "seg-001"

    # Model budget check
    ctx_model = AgentToolContext(job_id="job-budget-1", provider=provider, store=store, max_model_calls=1)
    ctx_model.record_model_call()
    with pytest.raises(ModelBudgetExceededError):
        ctx_model.record_model_call()

    # Timeout fallback
    def timeout_runner(ctx, tools, question, current_time):
        raise AgentTimeoutError("Timed out")

    res_to = answer_job_question_agentic(
        "job-budget-1",
        "How much ghee?",
        provider=provider,
        store=store,
        agent_runner=timeout_runner,
        fallback_answer_generator=FallbackGen(),
        allow_baseline_fallback=True,
    )
    assert "Fallback RAG" in res_to.answer


def test_content_hash_freshness_rejects_stale_qdrant_vectors(agent_env):
    provider, store, _ = agent_env
    _seed_full_job("job-fresh-1")
    index_job_evidence("job-fresh-1", provider=provider, store=store)

    # Mutate SQLite content for seg-001 WITHOUT reindexing Qdrant
    save_evidence_segments(
        "job-fresh-1",
        [
            EvidenceSegment(
                segment_id="seg-001",
                job_id="job-fresh-1",
                start_time=1.0,
                end_time=4.0,
                transcript="Updated transcript: 2 tbsp ghee.",
                source_type="audio",
                quantity_status="confirmed",
            )
        ],
    )
    hits = search_job_evidence_segments(
        "job-fresh-1",
        "ghee",
        provider=provider,
        store=store,
    )
    assert hits == []


def test_infrastructure_errors_not_hidden_and_api_compatibility(agent_env):
    provider, store, _ = agent_env
    _seed_full_job("job-api-9")
    index_job_evidence("job-api-9", provider=provider, store=store)

    # Qdrant unavailable must raise RAGInfrastructureError (503), not fallback
    broken_store = MagicMock(spec=QdrantEvidenceStore)
    broken_store.count_points.side_effect = VectorStoreError("Qdrant down")
    with pytest.raises(RAGInfrastructureError):
        answer_job_question_agentic(
            "job-api-9",
            "Ghee?",
            provider=provider,
            store=broken_store,
        )

    # Endpoint compatibility + health/demo preserved
    with TestClient(app) as client:
        assert client.get("/api/health").status_code == 200
        assert client.get("/api/demo-recipe").status_code == 200

        with patch(
            "main.answer_job_question_agentic",
            return_value=answer_job_question_agentic(
                "job-api-9",
                "How much ghee?",
                provider=provider,
                store=store,
                agent_runner=lambda ctx, tools, q, t: (
                    {f.__name__: f for f in tools}["search_evidence"](q)
                    and False
                    or AnswerDraft(
                        answer="1 visible spoonful ghee observed.",
                        status="partial",
                        needs_clarification=True,
                        uncertainty_reason="Approximate spoken measurement.",
                        cited_segment_ids=["seg-001"],
                    )
                ),
            ),
        ):
            resp = client.post(
                "/api/jobs/job-api-9/ask",
                json={"question": "How much ghee?", "current_time": 2.0},
            )
            assert resp.status_code == 200
            data = resp.json()
            assert data["status"] == "partial"
            assert data["citations"][0]["segment_id"] == "seg-001"
