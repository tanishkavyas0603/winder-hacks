"""Shared LLM provider adapter supporting Amazon Bedrock and Google Gemini via google-genai."""

import logging
import time
from typing import Any, Optional, Type, TypeVar

from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types
from pydantic import BaseModel
from strands.models import BedrockModel
from strands.models.gemini import GeminiModel

from config import Settings, get_settings

logger = logging.getLogger(__name__)

TModel = TypeVar("TModel", bound=BaseModel)

GEMINI_HTTP_TIMEOUT_MS = 45_000
GEMINI_RETRY_DELAYS_SEC = (1.5, 3.0)


class LLMQuotaOrRateLimitError(RuntimeError):
    """Raised when the configured LLM provider returns throttling or rate limits."""


class LLMUnavailableError(RuntimeError):
    """Raised when the configured LLM provider is misconfigured or unavailable."""


def build_strands_model(
    settings: Optional[Settings] = None,
    temperature: float = 0.2,
) -> Any:
    """Create a Strands-compatible chat/reasoning model for the active LLM_PROVIDER."""
    cfg = settings or get_settings()
    if cfg.llm_provider == "gemini":
        if not cfg.gemini_configured():
            raise LLMUnavailableError(
                "GEMINI_API_KEY and GEMINI_MODEL must be configured when LLM_PROVIDER=gemini."
            )
        return GeminiModel(
            client_args={
                "api_key": cfg.gemini_api_key,
                "http_options": genai_types.HttpOptions(timeout=GEMINI_HTTP_TIMEOUT_MS),
            },
            model_id=cfg.gemini_model,
            params={"temperature": temperature},
        )

    boto_session = cfg.build_boto3_session(region_name=cfg.resolved_bedrock_region)
    if boto_session.get_credentials() is None:
        raise LLMUnavailableError(
            "AWS credentials are not configured for Amazon Bedrock inference."
        )
    return BedrockModel(
        boto_session=boto_session,
        model_id=cfg.bedrock_model_id,
        temperature=temperature,
    )


def _is_transient_gemini_error(exc: Exception) -> bool:
    code = getattr(exc, "code", None)
    status = str(getattr(exc, "status", "") or "").upper()
    msg = str(exc).upper()
    return (
        code in (429, 503, 504)
        or status in {"RESOURCE_EXHAUSTED", "UNAVAILABLE", "DEADLINE_EXCEEDED"}
        or "503" in msg
        or "DEADLINE_EXCEEDED" in msg
    )


def generate_gemini_multimodal(
    prompt: str,
    images: Optional[list[tuple[bytes, str]]] = None,
    *,
    system_prompt: Optional[str] = None,
    temperature: float = 0.1,
    max_output_tokens: int = 1200,
    response_schema: Optional[Type[TModel]] = None,
    image_labels: Optional[list[str]] = None,
    settings: Optional[Settings] = None,
    client: Any = None,
) -> tuple[str, Optional[TModel]]:
    """Invoke Google Gemini via google-genai with optional images and structured Pydantic output."""
    cfg = settings or get_settings()
    if not cfg.gemini_configured() and client is None:
        raise LLMUnavailableError(
            "GEMINI_API_KEY and GEMINI_MODEL must be configured when LLM_PROVIDER=gemini."
        )

    genai_client = client or genai.Client(
        api_key=cfg.gemini_api_key,
        http_options=genai_types.HttpOptions(timeout=GEMINI_HTTP_TIMEOUT_MS),
    )

    contents: list[Any] = []
    for idx, (img_bytes, img_fmt) in enumerate(images or []):
        if image_labels and idx < len(image_labels):
            contents.append(image_labels[idx])
        mime_fmt = "png" if img_fmt.lower() == "png" else "jpeg"
        contents.append(
            genai_types.Part.from_bytes(
                data=img_bytes,
                mime_type=f"image/{mime_fmt}",
            )
        )
    contents.append(prompt)

    config_kwargs: dict[str, Any] = {
        "temperature": temperature,
        "max_output_tokens": max_output_tokens,
    }
    if system_prompt:
        config_kwargs["system_instruction"] = system_prompt
    if response_schema is not None:
        config_kwargs["response_mime_type"] = "application/json"
        config_kwargs["response_schema"] = response_schema

    gen_config = genai_types.GenerateContentConfig(**config_kwargs)

    last_exc: Optional[Exception] = None
    for attempt in range(len(GEMINI_RETRY_DELAYS_SEC) + 1):
        try:
            response = genai_client.models.generate_content(
                model=cfg.gemini_model,
                contents=contents,
                config=gen_config,
            )
            raw_text = (getattr(response, "text", None) or "").strip()
            parsed_model: Optional[TModel] = None
            if response_schema is not None:
                parsed = getattr(response, "parsed", None)
                if isinstance(parsed, response_schema):
                    parsed_model = parsed
                elif parsed is not None:
                    parsed_model = response_schema.model_validate(parsed)
                elif raw_text:
                    parsed_model = response_schema.model_validate_json(raw_text)
            return raw_text, parsed_model
        except (genai_errors.ClientError, genai_errors.ServerError, TimeoutError) as exc:
            last_exc = exc
            if _is_transient_gemini_error(exc) and attempt < len(GEMINI_RETRY_DELAYS_SEC):
                delay = GEMINI_RETRY_DELAYS_SEC[attempt]
                logger.warning(
                    "Transient Gemini error on %s (attempt %d/%d): %s; retrying in %.1fs",
                    cfg.gemini_model,
                    attempt + 1,
                    len(GEMINI_RETRY_DELAYS_SEC) + 1,
                    type(exc).__name__,
                    delay,
                )
                time.sleep(delay)
                continue
            code = getattr(exc, "code", None)
            status = str(getattr(exc, "status", "") or "")
            if code in (429, 503) or status in {"RESOURCE_EXHAUSTED", "UNAVAILABLE"}:
                raise LLMQuotaOrRateLimitError(
                    f"Gemini model '{cfg.gemini_model}' is temporarily rate-limited or busy ({status or code})."
                ) from exc
            raise LLMUnavailableError(
                f"Gemini inference failed on model '{cfg.gemini_model}' ({status or code or type(exc).__name__})."
            ) from exc

    raise LLMUnavailableError(
        f"Gemini inference failed on model '{cfg.gemini_model}': {last_exc}"
    )
