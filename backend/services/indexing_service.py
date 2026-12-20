import logging
from typing import Literal, Optional

from pydantic import BaseModel, Field

from config import get_settings
from db import load_evidence_segments
from schemas import EvidenceSegment, QuantityStatus, SourceType
from services.embedding_service import (
    EmbeddingError,
    EmbeddingProvider,
    EmbeddingValidationError,
    build_evidence_text,
    compute_evidence_fingerprint,
    create_embedding_provider,
)
from services.vector_store import (
    CollectionConfigMismatchError,
    QdrantEvidenceStore,
    VectorStoreError,
)

logger = logging.getLogger(__name__)


class IndexingResult(BaseModel):
    """Summary of a job-scoped evidence indexing run."""

    job_id: str
    status: Literal["indexed", "skipped_empty", "failed"]
    total_segments: int = 0
    indexed_count: int = 0
    stale_removed: int = 0
    embedding_model: str
    collection_name: str
    error_message: Optional[str] = None


class SearchResultItem(BaseModel):
    """Hydrated semantic retrieval result grounded in SQLite EvidenceSegment."""

    segment_id: str
    job_id: str
    start_time: float
    end_time: float
    score: float = Field(..., description="Cosine similarity retrieval relevance, not factual confidence.")
    source_type: SourceType
    quantity_status: QuantityStatus
    transcript: Optional[str] = None
    visual_description: Optional[str] = None
    frame_keys: list[str] = Field(default_factory=list)
    segment: EvidenceSegment


def index_job_evidence(
    job_id: str,
    provider: Optional[EmbeddingProvider] = None,
    store: Optional[QdrantEvidenceStore] = None,
) -> IndexingResult:
    """Load SQLite evidence for job_id, generate embeddings, and idempotently sync Qdrant."""
    if not job_id or not job_id.strip():
        raise ValueError("job_id is required for indexing.")

    emb_provider = provider or create_embedding_provider()
    vec_store = store or QdrantEvidenceStore(
        expected_dimensions=emb_provider.dimensions,
        expected_embedding_model=emb_provider.model_id,
    )

    if emb_provider.dimensions != vec_store.expected_dimensions:
        return IndexingResult(
            job_id=job_id,
            status="failed",
            embedding_model=emb_provider.model_id,
            collection_name=vec_store.collection_name,
            error_message=(
                f"Embedding dimension mismatch: provider={emb_provider.dimensions}, "
                f"store={vec_store.expected_dimensions}."
            ),
        )

    if emb_provider.model_id != vec_store.expected_embedding_model:
        return IndexingResult(
            job_id=job_id,
            status="failed",
            embedding_model=emb_provider.model_id,
            collection_name=vec_store.collection_name,
            error_message=(
                f"Embedding model mismatch: provider='{emb_provider.model_id}', "
                f"store='{vec_store.expected_embedding_model}'."
            ),
        )

    segments = load_evidence_segments(job_id)
    if not segments:
        return IndexingResult(
            job_id=job_id,
            status="skipped_empty",
            total_segments=0,
            indexed_count=0,
            stale_removed=0,
            embedding_model=emb_provider.model_id,
            collection_name=vec_store.collection_name,
        )

    try:
        texts = [build_evidence_text(seg) for seg in segments]
        vectors = emb_provider.embed_texts(texts)

        # Ensure collection compatibility before modifying points
        vec_store.ensure_collection()
        upserted = vec_store.upsert_evidence_points(
            job_id=job_id,
            segments=segments,
            vectors=vectors,
            embedding_model=emb_provider.model_id,
        )

        active_ids = {seg.segment_id for seg in segments}
        stale_removed = vec_store.delete_stale_points(
            job_id=job_id,
            active_segment_ids=active_ids,
        )
        return IndexingResult(
            job_id=job_id,
            status="indexed",
            total_segments=len(segments),
            indexed_count=upserted,
            stale_removed=stale_removed,
            embedding_model=emb_provider.model_id,
            collection_name=vec_store.collection_name,
        )
    except (
        EmbeddingError,
        EmbeddingValidationError,
        CollectionConfigMismatchError,
        VectorStoreError,
    ) as exc:
        logger.warning("Evidence indexing failed for job_id=%s: %s", job_id, exc)
        return IndexingResult(
            job_id=job_id,
            status="failed",
            total_segments=len(segments),
            indexed_count=0,
            stale_removed=0,
            embedding_model=emb_provider.model_id,
            collection_name=vec_store.collection_name,
            error_message=str(exc),
        )
    finally:
        if store is None:
            vec_store.close()


def search_job_evidence_segments(
    job_id: str,
    query: str,
    provider: Optional[EmbeddingProvider] = None,
    store: Optional[QdrantEvidenceStore] = None,
    top_k: Optional[int] = None,
    score_threshold: Optional[float] = None,
) -> list[SearchResultItem]:
    """Retrieve job-scoped evidence segments from Qdrant and hydrate from SQLite."""
    if not job_id or not job_id.strip():
        raise ValueError("job_id is required for retrieval.")
    cleaned_query = (query or "").strip()
    if not cleaned_query:
        raise ValueError("Search query cannot be empty.")

    settings = get_settings()
    limit = top_k if top_k is not None else settings.retrieval_top_k
    if limit < 1:
        raise ValueError("top_k must be >= 1.")

    emb_provider = provider or create_embedding_provider()
    vec_store = store or QdrantEvidenceStore(
        expected_dimensions=emb_provider.dimensions,
        expected_embedding_model=emb_provider.model_id,
    )

    # Hydrate authoritative SQLite segments first; if none exist, return empty cleanly
    sqlite_segments = load_evidence_segments(job_id)
    if not sqlite_segments:
        return []
    sqlite_by_id = {seg.segment_id: seg for seg in sqlite_segments}

    query_vec = emb_provider.embed_query(cleaned_query)
    try:
        hits = vec_store.search_job_evidence(
            job_id=job_id,
            query_vector=query_vec,
            top_k=limit,
            score_threshold=score_threshold,
        )
    finally:
        if store is None:
            vec_store.close()

    results: list[SearchResultItem] = []
    for hit in hits:
        payload = hit.get("payload", {})
        if payload.get("job_id") != job_id:
            continue
        seg_id = payload.get("segment_id")
        if not seg_id or seg_id not in sqlite_by_id:
            # Reject stale or missing SQLite records
            continue
        seg = sqlite_by_id[seg_id]
        indexed_hash = payload.get("content_hash")
        if indexed_hash and indexed_hash != compute_evidence_fingerprint(seg):
            # Reject stale Qdrant vectors whose underlying SQLite evidence changed
            continue
        results.append(
            SearchResultItem(
                segment_id=seg.segment_id,
                job_id=seg.job_id,
                start_time=seg.start_time,
                end_time=seg.end_time,
                score=float(hit["score"]),
                source_type=seg.source_type,
                quantity_status=seg.quantity_status,
                transcript=seg.transcript,
                visual_description=seg.visual_description,
                frame_keys=list(seg.frame_keys),
                segment=seg,
            )
        )
    return results
