import logging
import uuid
from typing import Any, Optional

from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    MatchValue,
    PayloadSchemaType,
    PointIdsList,
    PointStruct,
    VectorParams,
)

from config import get_settings
from schemas import EvidenceSegment
from services.embedding_service import (
    compute_evidence_fingerprint,
    validate_embedding_vector,
)

logger = logging.getLogger(__name__)


class VectorStoreError(RuntimeError):
    """Raised on Qdrant connection or operational failures."""


class CollectionConfigMismatchError(VectorStoreError):
    """Raised when an existing Qdrant collection has incompatible vector config or model."""


def make_point_id(job_id: str, segment_id: str) -> str:
    """Generate a deterministic UUID5 from both job_id and segment_id."""
    if not job_id or not segment_id:
        raise ValueError("Both job_id and segment_id are required to build a Qdrant point ID.")
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"snow-sage:{job_id}:{segment_id}"))


class QdrantEvidenceStore:
    """Modular Qdrant vector store wrapper for job-scoped EvidenceSegment retrieval."""

    def __init__(
        self,
        collection_name: Optional[str] = None,
        expected_dimensions: Optional[int] = None,
        expected_embedding_model: Optional[str] = None,
        qdrant_url: Optional[str] = None,
        api_key: Optional[str] = None,
        client: Optional[QdrantClient] = None,
        local_path: Optional[str] = None,
    ) -> None:
        settings = get_settings()
        self.collection_name = collection_name or settings.qdrant_collection_name
        self.expected_dimensions = expected_dimensions or settings.embedding_dimensions
        self.expected_embedding_model = (
            expected_embedding_model or settings.embedding_model_id
        )
        self.qdrant_url = qdrant_url or settings.qdrant_url
        resolved_path = getattr(settings, "resolved_qdrant_local_path", None)
        self.local_path = local_path or (
            str(resolved_path)
            if resolved_path and self.qdrant_url.strip().lower() in {"", "local"}
            else None
        )
        self.api_key = api_key if api_key is not None else (settings.qdrant_api_key or None)
        self._client = client

    def close(self) -> None:
        """Close the underlying QdrantClient if owned by this store (releases local disk lock)."""
        if self._client is not None:
            try:
                self._client.close()
            except Exception:
                pass
            self._client = None

    def _get_client(self) -> QdrantClient:
        if self._client is not None:
            return self._client
        try:
            if self.local_path:
                self._client = QdrantClient(path=self.local_path)
                return self._client
            self._client = QdrantClient(
                url=self.qdrant_url,
                api_key=self.api_key,
                timeout=10.0,
            )
            return self._client
        except Exception as exc:
            target = self.local_path or self.qdrant_url
            raise VectorStoreError(
                f"Failed to initialize Qdrant client at '{target}': {exc}"
            ) from exc

    @staticmethod
    def _job_filter(job_id: str) -> Filter:
        return Filter(
            must=[
                FieldCondition(
                    key="job_id",
                    match=MatchValue(value=job_id),
                )
            ]
        )

    def ensure_collection(self) -> None:
        """Create collection if absent, or validate existing dimensions & cosine distance."""
        client = self._get_client()
        try:
            exists = client.collection_exists(self.collection_name)
        except Exception as exc:
            raise VectorStoreError(
                f"Could not check Qdrant collection '{self.collection_name}': {exc}"
            ) from exc

        if not exists:
            try:
                client.create_collection(
                    collection_name=self.collection_name,
                    vectors_config=VectorParams(
                        size=self.expected_dimensions,
                        distance=Distance.COSINE,
                    ),
                )
                try:
                    client.create_payload_index(
                        collection_name=self.collection_name,
                        field_name="job_id",
                        field_schema=PayloadSchemaType.KEYWORD,
                    )
                except Exception:
                    # In-memory Qdrant or older server modes may not require payload index
                    pass
                return
            except Exception as exc:
                raise VectorStoreError(
                    f"Failed creating Qdrant collection '{self.collection_name}': {exc}"
                ) from exc

        try:
            info = client.get_collection(self.collection_name)
            vectors_cfg = info.config.params.vectors
            if isinstance(vectors_cfg, dict):
                raise CollectionConfigMismatchError(
                    f"Collection '{self.collection_name}' uses named vectors, expected single unnamed vector."
                )
            actual_size = getattr(vectors_cfg, "size", None)
            actual_distance = getattr(vectors_cfg, "distance", None)
        except CollectionConfigMismatchError:
            raise
        except Exception as exc:
            raise VectorStoreError(
                f"Failed inspecting Qdrant collection '{self.collection_name}': {exc}"
            ) from exc

        if actual_size != self.expected_dimensions:
            raise CollectionConfigMismatchError(
                f"Collection '{self.collection_name}' dimension mismatch: "
                f"expected {self.expected_dimensions}, found {actual_size}."
            )
        if actual_distance != Distance.COSINE:
            raise CollectionConfigMismatchError(
                f"Collection '{self.collection_name}' distance mismatch: "
                f"expected COSINE, found {actual_distance}."
            )

    def upsert_evidence_points(
        self,
        job_id: str,
        segments: list[EvidenceSegment],
        vectors: list[list[float]],
        embedding_model: str,
    ) -> int:
        """Upsert validated EvidenceSegment vectors and metadata into Qdrant."""
        if not segments:
            return 0
        if len(segments) != len(vectors):
            raise ValueError(
                f"Segment/vector count mismatch: {len(segments)} segments vs {len(vectors)} vectors."
            )
        if embedding_model != self.expected_embedding_model:
            raise CollectionConfigMismatchError(
                f"Embedding model mismatch: store expects '{self.expected_embedding_model}', got '{embedding_model}'."
            )

        self.ensure_collection()
        client = self._get_client()

        points: list[PointStruct] = []
        for seg, vec in zip(segments, vectors):
            if seg.job_id != job_id:
                raise ValueError(
                    f"Segment '{seg.segment_id}' belongs to job '{seg.job_id}', expected '{job_id}'."
                )
            clean_vec = validate_embedding_vector(vec, self.expected_dimensions)
            payload: dict[str, Any] = {
                "job_id": seg.job_id,
                "segment_id": seg.segment_id,
                "start_time": seg.start_time,
                "end_time": seg.end_time,
                "source_type": seg.source_type,
                "transcript": seg.transcript,
                "normalized_text": seg.normalized_text,
                "visual_description": seg.visual_description,
                "action": seg.action,
                "ingredient": seg.ingredient,
                "quantity_status": seg.quantity_status,
                "frame_keys": list(seg.frame_keys),
                "evidence_version": seg.evidence_version,
                "embedding_model": embedding_model,
                "content_hash": compute_evidence_fingerprint(seg),
            }
            points.append(
                PointStruct(
                    id=make_point_id(job_id, seg.segment_id),
                    vector=clean_vec,
                    payload=payload,
                )
            )

        try:
            client.upsert(collection_name=self.collection_name, points=points, wait=True)
            return len(points)
        except Exception as exc:
            raise VectorStoreError(
                f"Failed upserting {len(points)} points for job '{job_id}': {exc}"
            ) from exc

    def delete_job_points(self, job_id: str) -> None:
        """Delete all Qdrant points belonging to a specific job."""
        client = self._get_client()
        try:
            if not client.collection_exists(self.collection_name):
                return
            client.delete(
                collection_name=self.collection_name,
                points_selector=self._job_filter(job_id),
                wait=True,
            )
        except Exception as exc:
            raise VectorStoreError(
                f"Failed deleting Qdrant points for job '{job_id}': {exc}"
            ) from exc

    def delete_stale_points(self, job_id: str, active_segment_ids: set[str]) -> int:
        """Remove Qdrant points for job_id whose segment_id is no longer active."""
        client = self._get_client()
        try:
            if not client.collection_exists(self.collection_name):
                return 0
            stale_ids: list[str] = []
            next_offset: Any = None
            while True:
                records, next_offset = client.scroll(
                    collection_name=self.collection_name,
                    scroll_filter=self._job_filter(job_id),
                    limit=256,
                    offset=next_offset,
                    with_payload=True,
                    with_vectors=False,
                )
                for rec in records:
                    seg_id = (rec.payload or {}).get("segment_id")
                    if seg_id not in active_segment_ids:
                        stale_ids.append(str(rec.id))
                if next_offset is None:
                    break

            if stale_ids:
                client.delete(
                    collection_name=self.collection_name,
                    points_selector=PointIdsList(points=stale_ids),
                    wait=True,
                )
            return len(stale_ids)
        except Exception as exc:
            raise VectorStoreError(
                f"Failed removing stale Qdrant points for job '{job_id}': {exc}"
            ) from exc

    def search_job_evidence(
        self,
        job_id: str,
        query_vector: list[float],
        top_k: int = 5,
        score_threshold: Optional[float] = None,
    ) -> list[dict[str, Any]]:
        """Perform job-scoped cosine similarity search in Qdrant."""
        if not job_id or not job_id.strip():
            raise ValueError("job_id is required for job-scoped search.")
        if top_k < 1:
            raise ValueError("top_k must be >= 1.")

        clean_query = validate_embedding_vector(query_vector, self.expected_dimensions)
        client = self._get_client()
        try:
            if not client.collection_exists(self.collection_name):
                return []
            self.ensure_collection()
            response = client.query_points(
                collection_name=self.collection_name,
                query=clean_query,
                query_filter=self._job_filter(job_id),
                limit=top_k,
                score_threshold=score_threshold,
                with_payload=True,
            )
            results: list[dict[str, Any]] = []
            for pt in getattr(response, "points", []):
                payload = dict(pt.payload or {})
                results.append(
                    {
                        "point_id": str(pt.id),
                        "score": float(pt.score),
                        "payload": payload,
                    }
                )
            return results
        except CollectionConfigMismatchError:
            raise
        except Exception as exc:
            raise VectorStoreError(
                f"Qdrant search failed for job '{job_id}': {exc}"
            ) from exc

    def count_points(self, job_id: Optional[str] = None) -> int:
        """Return total point count in collection or scoped to job_id."""
        client = self._get_client()
        try:
            if not client.collection_exists(self.collection_name):
                return 0
            count_filter = self._job_filter(job_id) if job_id else None
            res = client.count(
                collection_name=self.collection_name,
                count_filter=count_filter,
                exact=True,
            )
            return int(res.count)
        except Exception as exc:
            raise VectorStoreError(
                f"Failed counting Qdrant points: {exc}"
            ) from exc

    def get_status(self) -> dict[str, Any]:
        """Return non-secret collection status and point count."""
        client = self._get_client()
        try:
            exists = client.collection_exists(self.collection_name)
            total = self.count_points() if exists else 0
            return {
                "collection_name": self.collection_name,
                "exists": exists,
                "expected_dimensions": self.expected_dimensions,
                "expected_embedding_model": self.expected_embedding_model,
                "point_count": total,
            }
        except Exception as exc:
            return {
                "collection_name": self.collection_name,
                "exists": False,
                "error": str(exc),
            }
