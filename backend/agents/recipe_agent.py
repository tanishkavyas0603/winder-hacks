import json
import logging
import re
from pathlib import Path
from typing import Any

import boto3
import httpx
from botocore.exceptions import BotoCoreError, ClientError
from pydantic import ValidationError
from strands import Agent, tool
from strands.models import BedrockModel

from config import get_settings
from db import load_keyframes, load_transcript_segments
from schemas import RecipeOutput
from services.s3_service import get_boto3_client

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
    """Inspect a cooking video keyframe with Amazon Bedrock multimodal vision to describe the visual state and estimate quantities."""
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

    bedrock = get_boto3_client("bedrock-runtime")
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


def synthesize_recipe_with_agent(job_id: str) -> RecipeOutput:
    """Run the Strands Agent over transcript segments and keyframes to produce RecipeOutput."""
    settings = get_settings()
    if not settings.aws_configured():
        raise RuntimeError(
            "AWS credentials or S3_BUCKET_NAME are not configured in root .env."
        )

    boto_session = boto3.Session(
        aws_access_key_id=settings.aws_access_key_id,
        aws_secret_access_key=settings.aws_secret_access_key,
        region_name=settings.aws_region,
    )
    model = BedrockModel(
        boto_session=boto_session,
        model_id=settings.bedrock_model_id,
        temperature=0.2,
    )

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
        "Invoking Strands RecipeAgent for job_id=%s with model=%s",
        job_id,
        settings.bedrock_model_id,
    )
    result = agent(prompt)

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
            raise RuntimeError(
                f"Strands Agent did not return structured RecipeOutput: {raw_text[:300]}"
            )
        recipe = RecipeOutput.model_validate_json(match.group(0))

    return _attach_nearest_keyframe_urls(job_id, recipe)
