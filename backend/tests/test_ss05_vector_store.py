import sys
from pathlib import Path

import pytest
from qdrant_client import QdrantClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from config import get_settings  # noqa: E402
from db import (  # noqa: E402
    create_job,
    init_db,
    load_evidence_segments,
    save_evidence_segments,
)
from schemas import EvidenceSegment, JobStatus  # noqa: E402
from services.embedding_service import (  # noqa: E402
    DeterministicTestEmbeddingProvider,
    EmbeddingError,
)
from services.indexing_service import (  # noqa: E402
    index_job_evidence,
    search_job_evidence_segments,
)
from services.vector_store import (  # noqa: E402
    CollectionConfigMismatchError,
    QdrantEvidenceStore,
    make_point_id,
)


@pytest.fixture()
def isolated_env(tmp_path, monkeypatch):
    monkeypatch.setenv("SQLITE_DB_PATH", str(tmp_path / "ss05_test.db"))
    get_settings.cache_clear()
    init_db()
    provider = DeterministicTestEmbeddingProvider(dimensions=64)
    qdrant_client = QdrantClient(":memory:")
    store = QdrantEvidenceStore(
        collection_name="test_snow_sage_v1_64",
        expected_dimensions=64,
        expected_embedding_model=provider.model_id,
        client=qdrant_client,
    )
    yield provider, store, qdrant_client
    get_settings.cache_clear()


def _seed_job(job_id: str, segments: list[EvidenceSegment]) -> None:
    create_job(
        job_id=job_id,
        filename=f"{job_id}.mp4",
        s3_key=f"uploads/{job_id}/video.mp4",
        status=JobStatus.COMPLETED,
    )
    save_evidence_segments(job_id, segments)


def test_deterministic_point_ids_and_collection_mismatch(isolated_env):
    provider, store, qdrant_client = isolated_env
    assert make_point_id("job-a", "seg-001") == make_point_id("job-a", "seg-001")
    assert make_point_id("job-a", "seg-001") != make_point_id("job-b", "seg-001")

    store.ensure_collection()
    assert store.get_status()["exists"] is True

    # Incompatible dimension store must raise without deleting existing collection
    wrong_store = QdrantEvidenceStore(
        collection_name="test_snow_sage_v1_64",
        expected_dimensions=128,
        expected_embedding_model=provider.model_id,
        client=qdrant_client,
    )
    with pytest.raises(CollectionConfigMismatchError):
        wrong_store.ensure_collection()
    assert qdrant_client.collection_exists("test_snow_sage_v1_64") is True


def test_indexing_idempotency_cross_job_isolation_and_retrieval(isolated_env):
    provider, store, _ = isolated_env

    _seed_job(
        "job-halwa",
        [
            EvidenceSegment(
                segment_id="seg-001",
                job_id="job-halwa",
                start_time=1.0,
                end_time=4.0,
                transcript="Kadhai garam karke thoda sa ghee daal do.",
                normalized_text="pan warm thoda ghee add",
                visual_description="One visible spoonful of melted ghee poured into kadhai.",
                action="add_ingredient",
                ingredient="ghee",
                frame_keys=["frames/job-halwa/f1.jpg"],
                source_type="fused",
                quantity_status="observed",
                alignment_score=0.91,
                observed_quantity="1 visible spoonful",
            ),
            EvidenceSegment(
                segment_id="seg-002",
                job_id="job-halwa",
                start_time=10.0,
                end_time=15.0,
                transcript="Laal gajar ko dheemi aanch pe bhuno.",
                normalized_text="red carrot slow flame saute",
                visual_description="Grated red carrots sauteed in kadhai.",
                action="saute",
                ingredient="carrot",
                frame_keys=["frames/job-halwa/f2.jpg"],
                source_type="fused",
                quantity_status="unknown",
                alignment_score=0.85,
            ),
        ],
    )

    # Second job shares identical segment_id="seg-001"
    _seed_job(
        "job-chai",
        [
            EvidenceSegment(
                segment_id="seg-001",
                job_id="job-chai",
                start_time=2.0,
                end_time=6.0,
                transcript="Adrak aur elaichi koot ke doodh mein daalo.",
                normalized_text="ginger cardamom crush milk add",
                visual_description="Crushed ginger and cardamom added to boiling tea.",
                action="add_ingredient",
                ingredient="cardamom",
                frame_keys=["frames/job-chai/f1.jpg"],
                source_type="fused",
                quantity_status="unknown",
                alignment_score=0.88,
            ),
        ],
    )

    res1 = index_job_evidence("job-halwa", provider=provider, store=store)
    assert res1.status == "indexed"
    assert res1.indexed_count == 2

    # Repeated indexing must not create duplicates
    res1_again = index_job_evidence("job-halwa", provider=provider, store=store)
    assert res1_again.status == "indexed"
    assert store.count_points("job-halwa") == 2

    res2 = index_job_evidence("job-chai", provider=provider, store=store)
    assert res2.status == "indexed"
    assert store.count_points("job-chai") == 1
    assert store.count_points() == 3

    # Query scoped to job-halwa must retrieve ghee segment and never job-chai
    hits_halwa = search_job_evidence_segments(
        "job-halwa",
        "How much ghee was added?",
        provider=provider,
        store=store,
        top_k=5,
    )
    assert len(hits_halwa) >= 1
    assert all(h.job_id == "job-halwa" for h in hits_halwa)
    assert hits_halwa[0].segment_id == "seg-001"
    assert hits_halwa[0].segment.ingredient == "ghee"
    assert hits_halwa[0].score > 0.0

    # top_k=1 limits output count
    hits_top1 = search_job_evidence_segments(
        "job-halwa",
        "ghee",
        provider=provider,
        store=store,
        top_k=1,
    )
    assert len(hits_top1) == 1

    # High score_threshold can return fewer than top_k (or 0)
    hits_high_thresh = search_job_evidence_segments(
        "job-halwa",
        "completely unrelated quantum physics",
        provider=provider,
        store=store,
        top_k=5,
        score_threshold=0.95,
    )
    assert len(hits_high_thresh) == 0


def test_stale_evidence_removal_and_empty_or_invalid_queries(isolated_env):
    provider, store, _ = isolated_env

    _seed_job(
        "job-stale",
        [
            EvidenceSegment(
                segment_id="seg-001",
                job_id="job-stale",
                start_time=1.0,
                end_time=3.0,
                transcript="Thoda ghee daal do.",
                source_type="audio",
                quantity_status="unknown",
            ),
            EvidenceSegment(
                segment_id="seg-002",
                job_id="job-stale",
                start_time=5.0,
                end_time=8.0,
                transcript="Phir cheeni daalo.",
                source_type="audio",
                quantity_status="unknown",
            ),
        ],
    )
    index_job_evidence("job-stale", provider=provider, store=store)
    assert store.count_points("job-stale") == 2

    # Replace SQLite evidence with only seg-001 and reindex
    save_evidence_segments(
        "job-stale",
        [
            EvidenceSegment(
                segment_id="seg-001",
                job_id="job-stale",
                start_time=1.0,
                end_time=3.0,
                transcript="Thoda ghee daal do.",
                source_type="audio",
                quantity_status="unknown",
            )
        ],
    )
    reindexed = index_job_evidence("job-stale", provider=provider, store=store)
    assert reindexed.status == "indexed"
    assert reindexed.stale_removed == 1
    assert store.count_points("job-stale") == 1

    # Job with no indexed evidence returns []
    assert (
        search_job_evidence_segments(
            "job-nonexistent",
            "ghee",
            provider=provider,
            store=store,
        )
        == []
    )

    with pytest.raises(ValueError):
        search_job_evidence_segments("job-stale", "   ", provider=provider, store=store)
    with pytest.raises(ValueError):
        search_job_evidence_segments("job-stale", "ghee", provider=provider, store=store, top_k=0)


def test_indexing_failure_preserves_sqlite_and_recovers_on_retry(isolated_env):
    provider, store, _ = isolated_env
    _seed_job(
        "job-retry",
        [
            EvidenceSegment(
                segment_id="seg-001",
                job_id="job-retry",
                start_time=1.0,
                end_time=4.0,
                transcript="Thoda sa ghee daal do.",
                source_type="audio",
                quantity_status="unknown",
            )
        ],
    )

    class FailingProvider(DeterministicTestEmbeddingProvider):
        def embed_text(self, text: str) -> list[float]:
            raise EmbeddingError("Simulated Bedrock throttling failure")

    failed_res = index_job_evidence(
        "job-retry",
        provider=FailingProvider(dimensions=64),
        store=store,
    )
    assert failed_res.status == "failed"
    assert "Simulated Bedrock throttling" in (failed_res.error_message or "")
    # Authoritative SQLite evidence must remain intact
    assert len(load_evidence_segments("job-retry")) == 1
    assert store.count_points("job-retry") == 0

    # Retry with working provider succeeds
    ok_res = index_job_evidence("job-retry", provider=provider, store=store)
    assert ok_res.status == "indexed"
    assert store.count_points("job-retry") == 1
