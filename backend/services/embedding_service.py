import hashlib
import json
import logging
import math
import time
from abc import ABC, abstractmethod
from typing import Any, Optional

from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from config import get_settings
from schemas import EvidenceSegment
from services.alignment_service import normalize_text_for_alignment

logger = logging.getLogger(__name__)


class EmbeddingError(RuntimeError):
    """Base error for embedding generation failures."""


class EmbeddingValidationError(ValueError):
    """Raised when an embedding vector fails shape or finite-value validation."""


def build_evidence_text(segment: EvidenceSegment) -> str:
    """Convert an EvidenceSegment into deterministic, secret-free searchable text."""
    lines: list[str] = [
        f"Source: {segment.source_type} ({segment.start_time:.2f}s-{segment.end_time:.2f}s)"
    ]

    if segment.transcript:
        lines.append(f"Transcript: {segment.transcript.strip()}")

    if segment.normalized_text:
        norm = segment.normalized_text.strip()
        if not segment.transcript or norm.lower() != segment.transcript.strip().lower():
            lines.append(f"Normalized: {norm}")

    if segment.visual_description:
        lines.append(f"Visual: {segment.visual_description.strip()}")

    if segment.action:
        lines.append(f"Action: {segment.action.strip()}")

    if segment.ingredient:
        lines.append(f"Ingredient: {segment.ingredient.strip()}")

    if segment.observed_quantity:
        lines.append(
            f"Observed Quantity: {segment.observed_quantity.strip()} (status: {segment.quantity_status})"
        )
    else:
        lines.append(f"Quantity Status: {segment.quantity_status}")

    if segment.uncertainty_notes:
        lines.append(f"Uncertainty: {segment.uncertainty_notes.strip()}")

    return "\n".join(lines)


def compute_evidence_fingerprint(segment: EvidenceSegment) -> str:
    """Compute a deterministic SHA-256 fingerprint of an EvidenceSegment's content."""
    material = f"v{segment.evidence_version}:{build_evidence_text(segment)}"
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


def validate_embedding_vector(vector: Any, expected_dimensions: int) -> list[float]:
    """Validate embedding response shape, dimension count, and finite numeric values."""
    if not isinstance(vector, list) or not vector:
        raise EmbeddingValidationError("Embedding response must be a non-empty list of numbers.")

    if len(vector) != expected_dimensions:
        raise EmbeddingValidationError(
            f"Embedding dimension mismatch: expected {expected_dimensions}, got {len(vector)}."
        )

    validated: list[float] = []
    for idx, val in enumerate(vector):
        try:
            num = float(val)
        except (TypeError, ValueError) as exc:
            raise EmbeddingValidationError(
                f"Non-numeric embedding value at index {idx}: {val!r}"
            ) from exc
        if not math.isfinite(num):
            raise EmbeddingValidationError(
                f"Non-finite embedding value at index {idx}: {num!r}"
            )
        validated.append(num)
    return validated


class EmbeddingProvider(ABC):
    """Modular embedding provider interface for indexing and query embedding."""

    model_id: str
    dimensions: int

    @abstractmethod
    def embed_text(self, text: str) -> list[float]:
        """Generate a validated embedding vector for a single text input."""

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Generate validated embeddings for a batch of text inputs."""
        if not texts:
            return []
        return [self.embed_text(t) for t in texts]

    def embed_query(self, query: str) -> list[float]:
        """Generate a validated embedding vector for a retrieval query."""
        return self.embed_text(query)


class BedrockEmbeddingProvider(EmbeddingProvider):
    """Amazon Bedrock text embedding provider using Settings.build_boto3_session()."""

    def __init__(
        self,
        model_id: Optional[str] = None,
        dimensions: Optional[int] = None,
        normalize: bool = True,
        bedrock_client: Any = None,
        max_retries: int = 2,
        retry_delay_sec: float = 0.5,
    ) -> None:
        settings = get_settings()
        self.model_id = model_id or settings.embedding_model_id
        self.dimensions = dimensions or settings.embedding_dimensions
        self.normalize = normalize
        self._client = bedrock_client
        self.max_retries = max(0, max_retries)
        self.retry_delay_sec = max(0.0, retry_delay_sec)

    def _get_client(self) -> Any:
        if self._client is not None:
            return self._client
        settings = get_settings()
        session = settings.build_boto3_session(
            region_name=settings.resolved_embedding_region
        )
        if session.get_credentials() is None:
            raise EmbeddingError(
                "AWS credentials are not configured for Bedrock embeddings."
            )
        self._client = session.client(
            "bedrock-runtime",
            config=Config(
                connect_timeout=5,
                read_timeout=15,
                retries={"max_attempts": 2, "mode": "standard"},
            ),
        )
        return self._client

    def _build_request_body(self, text: str) -> str:
        if "titan-embed-text-v2" in self.model_id:
            payload: dict[str, Any] = {
                "inputText": text,
                "dimensions": self.dimensions,
                "normalize": self.normalize,
            }
        else:
            payload = {"inputText": text}
        return json.dumps(payload)

    def _parse_response_vector(self, raw_body: Any) -> list[float]:
        try:
            raw_bytes = raw_body.read() if hasattr(raw_body, "read") else raw_body
            data = json.loads(raw_bytes)
        except Exception as exc:
            raise EmbeddingValidationError(
                f"Malformed JSON from Bedrock embedding response: {exc}"
            ) from exc

        if not isinstance(data, dict) or "embedding" not in data:
            raise EmbeddingValidationError(
                "Bedrock embedding response missing 'embedding' field."
            )
        return validate_embedding_vector(data["embedding"], self.dimensions)

    def embed_text(self, text: str) -> list[float]:
        cleaned = (text or "").strip()
        if not cleaned:
            raise ValueError("Cannot generate embedding for empty text.")

        client = self._get_client()
        body = self._build_request_body(cleaned)
        retryable_codes = {
            "ThrottlingException",
            "TooManyRequestsException",
            "ServiceUnavailableException",
            "InternalServerException",
        }

        last_exc: Optional[Exception] = None
        for attempt in range(self.max_retries + 1):
            try:
                resp = client.invoke_model(
                    modelId=self.model_id,
                    contentType="application/json",
                    accept="application/json",
                    body=body,
                )
                return self._parse_response_vector(resp.get("body"))
            except EmbeddingValidationError:
                raise
            except ClientError as exc:
                code = exc.response.get("Error", {}).get("Code", "")
                last_exc = exc
                if code in retryable_codes and attempt < self.max_retries:
                    if self.retry_delay_sec > 0:
                        time.sleep(self.retry_delay_sec * (2**attempt))
                    continue
                raise EmbeddingError(
                    f"Bedrock embedding failed ({code or 'ClientError'}): {exc}"
                ) from exc
            except (BotoCoreError, TimeoutError) as exc:
                last_exc = exc
                if attempt < self.max_retries:
                    if self.retry_delay_sec > 0:
                        time.sleep(self.retry_delay_sec * (2**attempt))
                    continue
                raise EmbeddingError(f"Bedrock embedding failed: {exc}") from exc

        raise EmbeddingError(f"Bedrock embedding failed after retries: {last_exc}")


class LocalSentenceTransformerEmbeddingProvider(EmbeddingProvider):
    """Explicit opt-in local multilingual sentence-transformers fallback (384-dim)."""

    def __init__(
        self,
        model_id: Optional[str] = None,
        dimensions: Optional[int] = None,
        model_instance: Any = None,
    ) -> None:
        settings = get_settings()
        self.model_id = (
            model_id
            or settings.embedding_model_id
            or "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
        )
        self.dimensions = dimensions or settings.embedding_dimensions or 384
        self._model = model_instance

    def _get_model(self) -> Any:
        if self._model is not None:
            return self._model
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise EmbeddingError(
                "EMBEDDING_PROVIDER='local_sentence_transformers' requires 'sentence-transformers'."
            ) from exc
        self._model = SentenceTransformer(self.model_id, device="cpu")
        return self._model

    def embed_text(self, text: str) -> list[float]:
        cleaned = (text or "").strip()
        if not cleaned:
            raise ValueError("Cannot generate embedding for empty text.")
        model = self._get_model()
        raw = model.encode(cleaned, normalize_embeddings=True)
        vec = raw.tolist() if hasattr(raw, "tolist") else list(raw)
        return validate_embedding_vector(vec, self.dimensions)


def create_embedding_provider() -> EmbeddingProvider:
    """Instantiate the explicitly configured embedding provider without silent substitution."""
    settings = get_settings()
    if settings.embedding_provider == "local_sentence_transformers":
        return LocalSentenceTransformerEmbeddingProvider()
    return BedrockEmbeddingProvider()


class DeterministicTestEmbeddingProvider(EmbeddingProvider):
    """Test-only deterministic normalized embedding provider (never used as prod fallback)."""

    def __init__(
        self,
        model_id: str = "test-deterministic-v1",
        dimensions: int = 64,
    ) -> None:
        if dimensions <= 0:
            raise ValueError("dimensions must be positive.")
        self.model_id = model_id
        self.dimensions = dimensions

    def embed_text(self, text: str) -> list[float]:
        cleaned = (text or "").strip()
        if not cleaned:
            raise ValueError("Cannot generate embedding for empty text.")

        norm_text = normalize_text_for_alignment(cleaned) or cleaned.lower()
        tokens = norm_text.split()
        vec = [0.0] * self.dimensions

        for tok in tokens:
            digest = hashlib.sha256(tok.encode("utf-8")).digest()
            bucket = int.from_bytes(digest[:4], "big") % self.dimensions
            sign = 1.0 if (digest[4] % 2 == 0) else -1.0
            vec[bucket] += sign

        # Add character trigram features for minor morphological variants
        compact = "".join(tokens)
        for idx in range(max(0, len(compact) - 2)):
            tri = compact[idx : idx + 3]
            digest = hashlib.sha256(f"tri:{tri}".encode("utf-8")).digest()
            bucket = int.from_bytes(digest[:4], "big") % self.dimensions
            vec[bucket] += 0.25

        norm = math.sqrt(sum(v * v for v in vec))
        if norm == 0.0:
            vec[0] = 1.0
            return vec
        return validate_embedding_vector([v / norm for v in vec], self.dimensions)
