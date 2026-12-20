import json
import logging
import re
from pathlib import Path
from typing import Any

import boto3
import httpx
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from pydantic import ValidationError
from strands import Agent, tool

from config import get_settings
from db import load_keyframes, load_transcript_segments
from schemas import RecipeOutput
from services.llm_adapter import (
    LLMQuotaOrRateLimitError,
    LLMUnavailableError,
    build_strands_model,
    generate_gemini_multimodal,
)

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are "Andaaz Se", a patient, beginner-friendly Indian culinary instructor who translates casual Hinglish home-cooking videos into exact, confidence-building recipes.

Your workflow for a given job_id:
1. Always call `get_transcript_segments(job_id)` first to read all timestamped Hinglish spoken segments and see the available extracted keyframes (with local_path / frame_url and timestamp).
2. For segments involving vague measurements ("thoda sa", "andaaz se", "mutthi bhar", "chutki bhar") or visual transformations ("rang badalne tak", "doodh sookhne tak", "bhun lo", "pakao"), call `inspect_keyframe(frame_path_or_url, spoken_context)` using the segment's frame path or URL and the Hinglish spoken context.
3. Combine the spoken Hinglish context and visual observations into concrete, beginner-safe measurements and crisp "Visual Check" descriptions.
   - Never hallucinate an exact measurement if neither audio nor the frame clearly shows it; mark confidence as "low" and state e.g. "Approx. estimate (not precisely measured on camera)".
4. Before returning your final answer, pass your candidate JSON to `validate_recipe_schema(recipe_json)` to guarantee strict schema compliance.
5. Return the final validated RecipeOutput.
"""


def _load_image_bytes_and_format(frame_path_or_url: str) -> tuple[bytes, str]:
    """Load JPEG/PNG bytes from a local file path or HTTP/S3 URL."""
    candidate_path = Path(frame_path_or_url)
    if candidate_path.exists() and candidate_path.is_file():
        ext = candidate_path.suffix.lower().lstrip(".")
        fmt = "png" if ext == "png" else "jpeg"
        return candidate_path.read_bytes(), fmt

    if frame_path_or_url.startswith(("http://", "https://")):
        with httpx.Client(timeout=30.0) as client:
            resp = client.get(frame_path_or_url)
            resp.raise_for_status()
            content_type = resp.headers.get("content-type", "image/jpeg").lower()
            fmt = "png" if "png" in content_type else "jpeg"
            return resp.content, fmt

    raise FileNotFoundError(
        f"Keyframe not accessible at '{frame_path_or_url}'."
    )


@tool
def get_transcript_segments(job_id: str) -> str:
    """Retrieve timestamped Hinglish transcript segments and matched keyframe references for a job."""
    segments = load_transcript_segments(job_id)
    keyframes = load_keyframes(job_id)

    payload: dict[str, Any] = {
        "job_id": job_id,
        "segment_count": len(segments),
        "segments": [seg.model_dump() for seg in segments],
        "keyframes": [
            {
                "frame_index": kf.frame_index,
                "timestamp": kf.timestamp,
                "segment_index": kf.segment_index,
                "trigger_reason": kf.trigger_reason,
                "frame_path_for_inspection": kf.local_path or kf.frame_url,
                "frame_url": kf.frame_url,
            }
            for kf in keyframes
        ],
    }
    return json.dumps(payload, ensure_ascii=False)


@tool
def inspect_keyframe(frame_path_or_url: str, spoken_context: str) -> str:
    """Inspect a cooking video keyframe with configured multimodal vision (Gemini or Bedrock) to describe the visual state and estimate quantities."""
    settings = get_settings()
    try:
        image_bytes, img_format = _load_image_bytes_and_format(frame_path_or_url)
    except Exception as exc:
        logger.warning("Failed loading keyframe %s: %s", frame_path_or_url, exc)
        return json.dumps(
            {
                "error": f"Could not load keyframe: {exc}",
                "visual_state": "Unavailable",
                "quantity_estimate": "Unconfirmed",
            }
        )

    vision_prompt = (
        "You are inspecting a frame from a home-cooking video.\n"
        f"Spoken Hinglish context at this moment: \"{spoken_context}\"\n\n"
        "Describe concisely in JSON with keys:\n"
        "- pan_or_bowl_state: exact color, browning, texture, bubbling, oil/ghee separation, or liquid reduction visible.\n"
        "- utensils_and_ingredients: visible vessels, spoons, ladles, or ingredients.\n"
        "- estimated_quantity: concrete practical kitchen estimate (e.g., '~2 tbsp ghee', '~1/2 tsp turmeric') ONLY if visually inferable; otherwise 'Unconfirmed (pour/amount not clearly measurable)'.\n"
        "- confidence: 'high', 'medium', or 'low'.\n"
        "- beginner_visual_cue: one clear sentence telling a beginner what to look for in their pan."
    )

    if settings.llm_provider == "gemini":
        try:
            logger.info(
                "Calling Gemini multimodal vision (%s) for context='%s'",
                settings.gemini_model,
                spoken_context[:60],
            )
            text_out, _ = generate_gemini_multimodal(
                prompt=vision_prompt,
                images=[(image_bytes, img_format)],
                temperature=0.1,
                max_output_tokens=500,
                settings=settings,
            )
            return text_out or "No visual observation returned."
        except (LLMQuotaOrRateLimitError, LLMUnavailableError, Exception) as exc:
            logger.exception("Gemini vision call failed")
            return json.dumps(
                {
                    "error": f"Gemini vision call failed: {exc}",
                    "visual_state": "Vision inspection unavailable",
                    "confidence": "low",
                }
            )

    bedrock = settings.build_boto3_session(
        region_name=settings.resolved_bedrock_region
    ).client(
        "bedrock-runtime",
        config=Config(retries={"max_attempts": 3}),
    )

    try:
        logger.info(
            "Calling Bedrock Converse vision (%s) for context='%s'",
            settings.bedrock_model_id,
            spoken_context[:60],
        )
        response = bedrock.converse(
            modelId=settings.bedrock_model_id,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "image": {
                                "format": img_format,
                                "source": {"bytes": image_bytes},
                            }
                        },
                        {"text": vision_prompt},
                    ],
                }
            ],
            inferenceConfig={"maxTokens": 500, "temperature": 0.1},
        )
        blocks = response.get("output", {}).get("message", {}).get("content", [])
        text_out = "\n".join(b.get("text", "") for b in blocks if "text" in b).strip()
        return text_out or "No visual observation returned."
    except (BotoCoreError, ClientError) as exc:
        logger.exception("Bedrock Converse vision call failed")
        return json.dumps(
            {
                "error": f"Bedrock vision call failed: {exc}",
                "visual_state": "Vision inspection unavailable",
                "confidence": "low",
            }
        )


@tool
def validate_recipe_schema(recipe_json: str) -> str:
    """Validate candidate recipe JSON against the strict RecipeOutput Pydantic schema."""
    try:
        cleaned = recipe_json.strip()
        if cleaned.startswith("```"):
            cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.DOTALL)
        validated = RecipeOutput.model_validate_json(cleaned)
        return json.dumps(
            {
                "valid": True,
                "step_count": len(validated.steps),
                "ingredient_count": len(validated.ingredients),
                "normalized_recipe": validated.model_dump(),
            },
            ensure_ascii=False,
        )
    except ValidationError as exc:
        return json.dumps(
            {
                "valid": False,
                "errors": exc.errors(),
            },
            ensure_ascii=False,
        )
    except Exception as exc:
        return json.dumps({"valid": False, "errors": [str(exc)]})


def _attach_nearest_keyframe_urls(job_id: str, recipe: RecipeOutput) -> RecipeOutput:
    """Ensure every RecipeStep carries a valid S3 keyframe URL from the job."""
    keyframes = load_keyframes(job_id)
    if not keyframes:
        return recipe

    valid_urls = {kf.frame_url for kf in keyframes}
    for step in recipe.steps:
        if not step.keyframe_url or step.keyframe_url not in valid_urls:
            mid = (step.start_time + step.end_time) / 2.0
            nearest = min(keyframes, key=lambda kf: abs(kf.timestamp - mid))
            step.keyframe_url = nearest.frame_url
    return recipe


def _synthesize_recipe_with_gemini_direct(job_id: str, settings: Any) -> RecipeOutput:
    """Direct multimodal Gemini fallback passing Hinglish transcript, timestamps, and keyframe images."""
    segments = load_transcript_segments(job_id)
    keyframes = load_keyframes(job_id)

    selected_kfs = keyframes[:8]
    images: list[tuple[bytes, str]] = []
    labels: list[str] = []
    for kf in selected_kfs:
        source = kf.local_path or kf.frame_url
        if not source:
            continue
        try:
            img_bytes, img_fmt = _load_image_bytes_and_format(source)
            images.append((img_bytes, img_fmt))
            labels.append(
                f"KEYFRAME frame_index={kf.frame_index} timestamp={kf.timestamp:.2f}s url={kf.frame_url}:"
            )
        except Exception as exc:
            logger.warning("Skipping inaccessible keyframe for direct Gemini call: %s", exc)

    transcript_payload = [seg.model_dump() for seg in segments]
    keyframe_payload = [
        {
            "frame_index": kf.frame_index,
            "timestamp": kf.timestamp,
            "segment_index": kf.segment_index,
            "trigger_reason": kf.trigger_reason,
            "frame_url": kf.frame_url,
        }
        for kf in keyframes
    ]
    prompt = (
        f"Synthesize a calibrated, beginner-friendly structured RecipeOutput JSON for job_id='{job_id}'.\n"
        "Preserve all timestamps accurately, never fabricate exact quantities when visuals/speech are ambiguous, "
        "and attach each step's matching `keyframe_url` from KEYFRAMES.\n\n"
        f"HINGLISH_TRANSCRIPT_SEGMENTS:\n{json.dumps(transcript_payload, ensure_ascii=False)}\n\n"
        f"KEYFRAMES:\n{json.dumps(keyframe_payload, ensure_ascii=False)}"
    )
    raw_text, parsed = generate_gemini_multimodal(
        prompt=prompt,
        images=images,
        image_labels=labels,
        system_prompt=SYSTEM_PROMPT,
        temperature=0.2,
        max_output_tokens=2048,
        response_schema=RecipeOutput,
        settings=settings,
    )
    if parsed is not None:
        return parsed
    match = re.search(r"\{.*\}", raw_text, flags=re.DOTALL)
    if not match:
        raise RuntimeError(
            f"Gemini did not return structured RecipeOutput: {raw_text[:300]}"
        )
    return RecipeOutput.model_validate_json(match.group(0))


def synthesize_recipe_with_agent(job_id: str) -> RecipeOutput:
    """Run the Strands Agent over transcript segments and keyframes to produce RecipeOutput."""
    settings = get_settings()
    if settings.llm_provider == "gemini":
        if not settings.gemini_configured():
            raise RuntimeError(
                "GEMINI_API_KEY and GEMINI_MODEL must be configured when LLM_PROVIDER=gemini."
            )
    elif not settings.aws_configured():
        raise RuntimeError(
            "AWS credentials or S3_BUCKET_NAME are not configured."
        )

    model = build_strands_model(settings, temperature=0.2)

    agent = Agent(
        model=model,
        tools=[get_transcript_segments, inspect_keyframe, validate_recipe_schema],
        system_prompt=SYSTEM_PROMPT,
        structured_output_model=RecipeOutput,
    )

    prompt = (
        f"Process cooking video job_id='{job_id}'. "
        "Fetch the transcript segments and keyframes using `get_transcript_segments`, "
        "inspect relevant keyframes with `inspect_keyframe` whenever Hinglish measurements "
        "or visual cooking cues occur, validate the structured JSON using `validate_recipe_schema`, "
        "and produce the final RecipeOutput."
    )

    logger.info(
        "Invoking Strands RecipeAgent for job_id=%s with provider=%s model=%s",
        job_id,
        settings.llm_provider,
        settings.active_llm_model_id,
    )
    try:
        result = agent(prompt)
    except (BotoCoreError, ClientError) as exc:
        msg = str(exc)
        if "Operation not allowed" in msg or "AccessDeniedException" in msg or "verified" in msg:
            raise RuntimeError(
                "Amazon Bedrock model inference is currently unavailable on this AWS account/region "
                "(Operation not allowed). Transcript, keyframes, and evidence were preserved; "
                "use Sample Demo Mode to explore a complete interactive recipe."
            ) from exc
        raise
    except Exception as exc:
        msg = str(exc)
        if settings.llm_provider == "gemini":
            logger.warning(
                "Strands Gemini RecipeAgent failed for job_id=%s (%s); using direct multimodal structured Gemini pass.",
                job_id,
                exc,
            )
            recipe = _synthesize_recipe_with_gemini_direct(job_id, settings)
            return _attach_nearest_keyframe_urls(job_id, recipe)
        if "Operation not allowed" in msg or "AccessDeniedException" in msg:
            raise RuntimeError(
                "Amazon Bedrock model inference is currently unavailable on this AWS account/region "
                "(Operation not allowed). Transcript, keyframes, and evidence were preserved; "
                "use Sample Demo Mode to explore a complete interactive recipe."
            ) from exc
        raise

    recipe: RecipeOutput | None = None
    structured = getattr(result, "structured_output", None)
    if isinstance(structured, RecipeOutput):
        recipe = structured
    elif structured is not None:
        recipe = RecipeOutput.model_validate(structured)
    else:
        raw_text = str(result).strip()
        match = re.search(r"\{.*\}", raw_text, flags=re.DOTALL)
        if not match:
            if settings.llm_provider == "gemini":
                recipe = _synthesize_recipe_with_gemini_direct(job_id, settings)
                return _attach_nearest_keyframe_urls(job_id, recipe)
            raise RuntimeError(
                f"Strands Agent did not return structured RecipeOutput: {raw_text[:300]}"
            )
        recipe = RecipeOutput.model_validate_json(match.group(0))

    return _attach_nearest_keyframe_urls(job_id, recipe)
