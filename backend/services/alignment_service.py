import re
from typing import Callable, Optional

from pydantic import BaseModel, Field

from schemas import (
    EvidenceSegment,
    QuantityStatus,
    TranscriptSegment,
    VisualEventInput,
)

TextSimilarityFn = Callable[[str, str], float]

_HINGLISH_SYNONYMS: dict[str, str] = {
    "ghee": "ghee",
    "tel": "oil",
    "oil": "oil",
    "cheeni": "sugar",
    "sugar": "sugar",
    "namak": "salt",
    "salt": "salt",
    "gajar": "carrot",
    "carrot": "carrot",
    "carrots": "carrot",
    "doodh": "milk",
    "milk": "milk",
    "elaichi": "cardamom",
    "cardamom": "cardamom",
    "mawa": "khoya",
    "khoya": "khoya",
    "haldi": "turmeric",
    "turmeric": "turmeric",
    "mirch": "chili",
    "jeera": "cumin",
    "paani": "water",
    "water": "water",
    "kadhai": "pan",
    "pan": "pan",
    "chamach": "spoon",
    "chammach": "spoon",
    "spoon": "spoon",
    "tablespoon": "spoon",
    "tbsp": "spoon",
    "katori": "bowl",
    "bowl": "bowl",
    "bhun": "saute",
    "bhuno": "saute",
    "bhoon": "saute",
    "saute": "saute",
    "roast": "saute",
    "daal": "add",
    "daalo": "add",
    "daalenge": "add",
    "dal": "add",
    "add": "add",
    "pour": "add",
    "poured": "add",
    "pak": "simmer",
    "pakao": "simmer",
    "pakne": "simmer",
    "simmer": "simmer",
    "boil": "simmer",
    "rang": "color",
    "color": "color",
    "stir": "stir",
    "chala": "stir",
    "chalate": "stir",
}

_KNOWN_INGREDIENTS: set[str] = {
    "ghee",
    "oil",
    "sugar",
    "salt",
    "carrot",
    "milk",
    "cardamom",
    "khoya",
    "turmeric",
    "chili",
    "cumin",
    "water",
    "almond",
    "cashew",
    "nut",
}

_ACTION_GROUPS: dict[str, set[str]] = {
    "add_ingredient": {"add", "pour", "tip", "put", "drop"},
    "saute": {"saute", "roast", "fry", "cook"},
    "simmer": {"simmer", "boil", "reduce", "cook"},
    "stir": {"stir", "mix", "fold", "scrape"},
    "color_texture_change": {"color", "glossy", "brown", "golden", "thicken", "shrink"},
    "gesture_heat_check": {"heat", "flame", "warm", "hot"},
}

_VAGUE_QUANTITY_MARKERS: tuple[str, ...] = (
    "thoda",
    "andaaz",
    "mutthi",
    "chutki",
    "hisaab",
    "kareeb",
    "aas-paas",
)

_EXACT_QUANTITY_PATTERN = re.compile(
    r"\b(\d+(?:\.\d+)?\s*(?:kg|g|gm|grams?|ml|l|litre|liter|tbsp|tsp|cups?)|ek\s+kilo|aadha\s+litre)\b",
    flags=re.IGNORECASE,
)

_STOPWORDS: set[str] = {
    "a", "an", "the", "is", "in", "on", "of", "to", "for", "and", "or", "with",
    "ko", "ke", "ki", "ka", "se", "me", "mein", "pe", "ab", "phir", "hai", "ho",
    "do", "lo", "kar", "karke", "gayi", "humne", "isme", "jab", "tak", "na", "jaye",
    "sa", "bhar", "one", "visible", "from", "into", "exact", "unconfirmed",
}


class AlignmentConfig(BaseModel):
    """Configurable parameters for deterministic temporal multimodal alignment."""

    candidate_window_sec: float = Field(default=8.0, gt=0.0)
    temporal_weight: float = Field(default=0.40, ge=0.0, le=1.0)
    text_weight: float = Field(default=0.40, ge=0.0, le=1.0)
    compatibility_weight: float = Field(default=0.20, ge=0.0, le=1.0)
    min_alignment_score: float = Field(default=0.35, ge=0.0, le=1.0)
    min_semantic_evidence: float = Field(default=0.15, ge=0.0, le=1.0)
    multi_frame_score_delta: float = Field(default=0.15, ge=0.0, le=1.0)
    evidence_version: int = Field(default=1, ge=1)


def normalize_text_for_alignment(text: Optional[str]) -> str:
    """Normalize Hinglish/English culinary text into canonical tokens for matching."""
    if not text:
        return ""
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    normalized: list[str] = []
    for tok in tokens:
        mapped = _HINGLISH_SYNONYMS.get(tok, tok)
        if mapped not in _STOPWORDS:
            normalized.append(mapped)
    return " ".join(normalized)


def _extract_ingredients(normalized_text: str, extra_items: list[str] | None = None) -> set[str]:
    tokens = set(normalized_text.split())
    if extra_items:
        for item in extra_items:
            tokens.update(normalize_text_for_alignment(item).split())
    return tokens & _KNOWN_INGREDIENTS


def _extract_action_tags(normalized_text: str, explicit_action: Optional[str] = None) -> set[str]:
    tokens = set(normalized_text.split())
    tags: set[str] = set()
    if explicit_action:
        act_lower = explicit_action.lower()
        tags.add(act_lower)
        tokens.update(normalize_text_for_alignment(act_lower).split())
    for group_name, group_tokens in _ACTION_GROUPS.items():
        if tokens & group_tokens or group_name in tags:
            tags.add(group_name)
    return tags


def compute_lexical_similarity(text_a: str, text_b: str) -> float:
    """Deterministic Jaccard similarity over normalized culinary tokens."""
    tokens_a = set(normalize_text_for_alignment(text_a).split())
    tokens_b = set(normalize_text_for_alignment(text_b).split())
    if not tokens_a or not tokens_b:
        return 0.0
    intersection = tokens_a & tokens_b
    union = tokens_a | tokens_b
    return len(intersection) / float(len(union))


def compute_temporal_proximity(
    audio_start: float,
    audio_end: float,
    visual_start: float,
    visual_end: float,
    window_sec: float,
) -> tuple[float, bool]:
    """Return (proximity_score in [0, 1], within_candidate_window)."""
    if audio_end >= visual_start and visual_end >= audio_start:
        return 1.0, True
    gap = min(abs(visual_start - audio_end), abs(audio_start - visual_end))
    if gap > window_sec:
        return 0.0, False
    return max(0.0, 1.0 - (gap / window_sec)), True


def _evaluate_compatibility(
    seg: TranscriptSegment,
    vis: VisualEventInput,
) -> tuple[float, bool, Optional[str]]:
    """Return (compatibility_score, is_contradictory, contradiction_note)."""
    norm_audio = normalize_text_for_alignment(seg.transcript_text)
    vis_text = " ".join(
        part for part in [vis.visual_description, vis.gesture or "", vis.action or ""] if part
    )
    norm_vis = normalize_text_for_alignment(vis_text)

    audio_ings = _extract_ingredients(norm_audio)
    vis_ings = _extract_ingredients(norm_vis, vis.visible_ingredients)

    if audio_ings and vis_ings and not (audio_ings & vis_ings):
        return (
            0.0,
            True,
            f"Ingredient mismatch: audio mentions {sorted(audio_ings)} while visual shows {sorted(vis_ings)}.",
        )

    ing_score = 0.65 if (audio_ings & vis_ings) else 0.0

    audio_actions = _extract_action_tags(norm_audio)
    vis_actions = _extract_action_tags(norm_vis, vis.action)
    action_score = 0.35 if (audio_actions & vis_actions) else 0.0

    return min(1.0, ing_score + action_score), False, None


def _resolve_quantity_and_uncertainty(
    seg: TranscriptSegment,
    vis: Optional[VisualEventInput],
) -> tuple[QuantityStatus, Optional[str], Optional[str]]:
    """Determine quantity_status without fabricating unsupported measurements."""
    lowered = seg.transcript_text.lower()
    has_vague = any(marker in lowered for marker in _VAGUE_QUANTITY_MARKERS)
    has_exact = bool(_EXACT_QUANTITY_PATTERN.search(seg.transcript_text))

    if vis is not None:
        if vis.quantity_status == "observed" and vis.observed_quantity:
            note = (
                f"Spoken phrase is approximate; visual frame shows '{vis.observed_quantity}' (exact weight/volume unconfirmed)."
                if has_vague
                else f"Visually observed '{vis.observed_quantity}'."
            )
            return "observed", vis.observed_quantity, note
        if has_exact and not has_vague:
            return "confirmed", None, None
        if vis.observed_quantity:
            return "unknown", vis.observed_quantity, "Exact quantity remains unconfirmed."
        if has_vague:
            return "unknown", None, "Spoken quantity is approximate and not confirmed visually."
        return vis.quantity_status, None, None

    if has_exact and not has_vague:
        return "confirmed", None, None
    if has_vague:
        return "unknown", None, "Approximate spoken quantity with no confirming visual measurement."
    return "unknown", None, None


def _validate_inputs(
    transcript_segments: list[TranscriptSegment],
    visual_events: list[VisualEventInput],
    video_duration_sec: Optional[float],
) -> None:
    if video_duration_sec is not None and video_duration_sec < 0.0:
        raise ValueError("video_duration_sec cannot be negative.")
    for seg in transcript_segments:
        if seg.end_time < seg.start_time:
            raise ValueError(
                f"TranscriptSegment {seg.segment_index} has end_time ({seg.end_time}) < start_time ({seg.start_time})."
            )
        if video_duration_sec is not None and seg.end_time > video_duration_sec:
            raise ValueError(
                f"TranscriptSegment {seg.segment_index} end_time ({seg.end_time}) exceeds video_duration_sec ({video_duration_sec})."
            )
    for vis in visual_events:
        if video_duration_sec is not None and vis.end_time > video_duration_sec:
            raise ValueError(
                f"VisualEventInput '{vis.event_id}' end_time ({vis.end_time}) exceeds video_duration_sec ({video_duration_sec})."
            )


def align_multimodal_evidence(
    job_id: str,
    transcript_segments: list[TranscriptSegment],
    visual_events: list[VisualEventInput],
    config: Optional[AlignmentConfig] = None,
    similarity_fn: Optional[TextSimilarityFn] = None,
    video_duration_sec: Optional[float] = None,
) -> list[EvidenceSegment]:
    """Align timestamped transcript segments with visual events into ordered EvidenceSegments."""
    cfg = config or AlignmentConfig()
    sim_fn = similarity_fn or compute_lexical_similarity

    _validate_inputs(transcript_segments, visual_events, video_duration_sec)
    if not transcript_segments and not visual_events:
        return []

    ordered_audio = sorted(
        transcript_segments,
        key=lambda s: (s.start_time, s.end_time, s.segment_index),
    )
    ordered_visual = sorted(
        visual_events,
        key=lambda v: (v.start_time, v.end_time, v.event_id),
    )

    consumed_visual_ids: set[str] = set()
    raw_segments: list[EvidenceSegment] = []

    for seg in ordered_audio:
        candidates: list[tuple[float, VisualEventInput]] = []
        for vis in ordered_visual:
            temporal, in_window = compute_temporal_proximity(
                seg.start_time,
                seg.end_time,
                vis.start_time,
                vis.end_time,
                cfg.candidate_window_sec,
            )
            if not in_window:
                continue

            vis_text = " ".join(
                p
                for p in [
                    vis.visual_description,
                    vis.gesture or "",
                    vis.action or "",
                    " ".join(vis.visible_ingredients),
                ]
                if p
            )
            text_rel = max(0.0, min(1.0, sim_fn(seg.transcript_text, vis_text)))
            compat, contradictory, _note = _evaluate_compatibility(seg, vis)
            if contradictory:
                continue
            if text_rel < cfg.min_semantic_evidence and compat < cfg.min_semantic_evidence:
                continue

            total_score = round(
                cfg.temporal_weight * temporal
                + cfg.text_weight * text_rel
                + cfg.compatibility_weight * compat,
                4,
            )
            if total_score >= cfg.min_alignment_score:
                candidates.append((total_score, vis))

        if candidates:
            candidates.sort(key=lambda item: (-item[0], item[1].start_time, item[1].event_id))
            best_score, best_vis = candidates[0]

            supporting = [best_vis]
            for score, vis in candidates[1:]:
                if best_score - score <= cfg.multi_frame_score_delta:
                    _, contradictory, _ = _evaluate_compatibility(seg, vis)
                    if not contradictory:
                        supporting.append(vis)

            supporting.sort(key=lambda v: (v.start_time, v.end_time, v.event_id))
            frame_keys: list[str] = []
            seen_keys: set[str] = set()
            for v in supporting:
                consumed_visual_ids.add(v.event_id)
                for fk in v.frame_keys:
                    if fk and fk not in seen_keys:
                        seen_keys.add(fk)
                        frame_keys.append(fk)

            vis_start = min(v.start_time for v in supporting)
            vis_end = max(v.end_time for v in supporting)
            merged_desc = " ".join(
                dict.fromkeys(v.visual_description.strip() for v in supporting if v.visual_description.strip())
            )
            primary_ing = (
                best_vis.visible_ingredients[0]
                if best_vis.visible_ingredients
                else next(iter(_extract_ingredients(normalize_text_for_alignment(seg.transcript_text))), None)
            )
            qty_status, obs_qty, unc_note = _resolve_quantity_and_uncertainty(seg, best_vis)

            raw_segments.append(
                EvidenceSegment(
                    segment_id="pending",
                    job_id=job_id,
                    start_time=round(min(seg.start_time, vis_start), 2),
                    end_time=round(max(seg.end_time, vis_end), 2),
                    transcript=seg.transcript_text,
                    visual_description=merged_desc or None,
                    action=best_vis.action,
                    ingredient=primary_ing,
                    frame_keys=frame_keys,
                    source_type="fused",
                    quantity_status=qty_status,
                    alignment_score=min(1.0, best_score),
                    evidence_version=cfg.evidence_version,
                    normalized_text=normalize_text_for_alignment(seg.transcript_text) or None,
                    language_code=seg.language_code,
                    audio_start_time=seg.start_time,
                    audio_end_time=seg.end_time,
                    visual_start_time=vis_start,
                    visual_end_time=vis_end,
                    observed_quantity=obs_qty,
                    uncertainty_notes=unc_note,
                    source_segment_indices=[seg.segment_index],
                    source_visual_event_ids=[v.event_id for v in supporting],
                )
            )
        else:
            norm_audio = normalize_text_for_alignment(seg.transcript_text)
            primary_ing = next(iter(_extract_ingredients(norm_audio)), None)
            qty_status, obs_qty, unc_note = _resolve_quantity_and_uncertainty(seg, None)
            raw_segments.append(
                EvidenceSegment(
                    segment_id="pending",
                    job_id=job_id,
                    start_time=seg.start_time,
                    end_time=seg.end_time,
                    transcript=seg.transcript_text,
                    visual_description=None,
                    action=None,
                    ingredient=primary_ing,
                    frame_keys=[],
                    source_type="audio",
                    quantity_status=qty_status,
                    alignment_score=None,
                    evidence_version=cfg.evidence_version,
                    normalized_text=norm_audio or None,
                    language_code=seg.language_code,
                    audio_start_time=seg.start_time,
                    audio_end_time=seg.end_time,
                    observed_quantity=obs_qty,
                    uncertainty_notes=unc_note,
                    source_segment_indices=[seg.segment_index],
                    source_visual_event_ids=[],
                )
            )

    for vis in ordered_visual:
        if vis.event_id in consumed_visual_ids:
            continue
        primary_ing = vis.visible_ingredients[0] if vis.visible_ingredients else None
        raw_segments.append(
            EvidenceSegment(
                segment_id="pending",
                job_id=job_id,
                start_time=vis.start_time,
                end_time=vis.end_time,
                transcript=None,
                visual_description=vis.visual_description or None,
                action=vis.action,
                ingredient=primary_ing,
                frame_keys=list(dict.fromkeys(fk for fk in vis.frame_keys if fk)),
                source_type="visual",
                quantity_status=vis.quantity_status,
                alignment_score=None,
                evidence_version=cfg.evidence_version,
                visual_start_time=vis.start_time,
                visual_end_time=vis.end_time,
                observed_quantity=vis.observed_quantity,
                uncertainty_notes=(
                    "Visual-only observation with no matching spoken audio."
                    if vis.quantity_status == "unknown"
                    else None
                ),
                source_segment_indices=[],
                source_visual_event_ids=[vis.event_id],
            )
        )

    raw_segments.sort(key=lambda s: (s.start_time, s.end_time, s.source_type))
    finalized: list[EvidenceSegment] = []
    for idx, seg in enumerate(raw_segments, start=1):
        finalized.append(seg.model_copy(update={"segment_id": f"seg-{idx:03d}"}))
    return finalized
