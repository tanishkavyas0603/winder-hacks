import json
import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from config import get_settings  # noqa: E402
from db import (  # noqa: E402
    create_job,
    delete_evidence_segments,
    init_db,
    load_evidence_segments,
    load_recipe,
    save_evidence_segments,
    save_recipe,
)
from demo_data import get_demo_recipe  # noqa: E402
from schemas import JobStatus, TranscriptSegment, VisualEventInput  # noqa: E402
from services.alignment_service import (  # noqa: E402
    AlignmentConfig,
    align_multimodal_evidence,
)
from services.pipeline import run_evidence_alignment_stage  # noqa: E402

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture()
def isolated_db(tmp_path, monkeypatch):
    monkeypatch.setenv("SQLITE_DB_PATH", str(tmp_path / "ss04_test.db"))
    get_settings.cache_clear()
    init_db()
    yield
    get_settings.cache_clear()


def _seg(idx: int, start: float, end: float, text: str) -> TranscriptSegment:
    return TranscriptSegment(
        segment_index=idx,
        start_time=start,
        end_time=end,
        transcript_text=text,
        language_code="hi-IN",
    )


def _vis(
    event_id: str,
    start: float,
    end: float,
    desc: str,
    *,
    ingredients: list[str] | None = None,
    action: str | None = "add_ingredient",
    gesture: str | None = None,
    frame_keys: list[str] | None = None,
    qty_status: str = "unknown",
    obs_qty: str | None = None,
    timing_relation: str | None = None,
) -> VisualEventInput:
    return VisualEventInput(
        event_id=event_id,
        start_time=start,
        end_time=end,
        frame_keys=frame_keys or [f"frames/job-1/{event_id}.jpg"],
        visible_ingredients=ingredients or [],
        action=action,
        gesture=gesture,
        visual_description=desc,
        quantity_status=qty_status,  # type: ignore[arg-type]
        observed_quantity=obs_qty,
        timing_relation=timing_relation,
    )


def test_simultaneous_speech_and_action():
    segs = [_seg(0, 2.0, 5.0, "Ab isme ghee daal do.")]
    vis = [
        _vis(
            "vis-1",
            2.5,
            4.5,
            "Melted ghee poured into hot kadhai.",
            ingredients=["ghee"],
            qty_status="observed",
            obs_qty="1 visible spoonful",
        )
    ]
    out = align_multimodal_evidence("job-sim", segs, vis)
    assert len(out) == 1
    assert out[0].source_type == "fused"
    assert out[0].alignment_score is not None and out[0].alignment_score >= 0.5
    assert out[0].ingredient == "ghee"


def test_speech_before_action_and_speech_after_action():
    segs = [
        _seg(0, 1.0, 4.0, "Ab thoda sa ghee daalenge."),
        _seg(1, 21.0, 25.0, "Gajar humne daal di hai, ab bhun lo."),
    ]
    vis = [
        _vis(
            "vis-before",
            6.0,
            8.0,
            "One visible spoonful of melted ghee poured into kadhai.",
            ingredients=["ghee"],
            timing_relation="speech_before_action",
            qty_status="observed",
            obs_qty="1 visible spoonful",
        ),
        _vis(
            "vis-after",
            17.5,
            20.0,
            "Bowl of grated red carrots tipped into pan.",
            ingredients=["carrots"],
            timing_relation="speech_after_action",
        ),
    ]
    out = align_multimodal_evidence("job-offset", segs, vis)
    assert len(out) == 2
    assert all(item.source_type == "fused" for item in out)
    assert out[0].start_time == 1.0 and out[0].end_time == 8.0
    assert out[1].start_time == 17.5 and out[1].end_time == 25.0


def test_silent_gestures_audio_only_and_visual_only_preserved():
    segs = [
        _seg(0, 34.0, 40.0, "Dhyan rakhen ki kadhai bhaari tale ki ho."),
    ]
    vis = [
        _vis(
            "vis-silent",
            14.5,
            17.0,
            "Cook holds palm above pan surface with no spoken narration.",
            action="gesture_heat_check",
            gesture="hand hovering above pan",
            timing_relation="silent_gesture",
        ),
        _vis(
            "vis-only",
            45.0,
            50.0,
            "Carrots turn glossy tangerine-orange.",
            ingredients=["carrots"],
            action="color_texture_change",
            timing_relation="visual_only",
        ),
    ]
    out = align_multimodal_evidence("job-unmatched", segs, vis)
    assert len(out) == 3
    assert [s.source_type for s in out] == ["visual", "audio", "visual"]
    assert all(s.alignment_score is None for s in out)
    assert [s.segment_id for s in out] == ["seg-001", "seg-002", "seg-003"]


def test_ambiguous_quantity_preserves_observed_without_fabricating_grams():
    segs = [_seg(0, 1.0, 4.0, "Kadhai garam karke thoda sa ghee daal do.")]
    vis = [
        _vis(
            "vis-ghee",
            2.0,
            3.5,
            "One visible spoonful of melted ghee poured into kadhai.",
            ingredients=["ghee"],
            qty_status="observed",
            obs_qty="1 visible spoonful",
        )
    ]
    out = align_multimodal_evidence("job-ambig", segs, vis)
    assert len(out) == 1
    assert out[0].quantity_status == "observed"
    assert out[0].observed_quantity == "1 visible spoonful"
    assert out[0].transcript == "Kadhai garam karke thoda sa ghee daal do."
    assert out[0].uncertainty_notes is not None


def test_unrelated_nearby_events_and_contradictory_observations_rejected():
    segs = [
        _seg(0, 5.0, 8.0, "Ab isme cheeni daal do."),
        _seg(1, 20.0, 24.0, "Kitchen ki light achhi hai."),
    ]
    vis = [
        _vis(
            "vis-salt",
            5.5,
            7.5,
            "Cook sprinkles white salt crystals from a jar.",
            ingredients=["salt"],
            action="add_ingredient",
        ),
        _vis(
            "vis-milk",
            20.5,
            23.0,
            "Milk simmering in kadhai.",
            ingredients=["milk"],
            action="simmer",
        ),
    ]
    out = align_multimodal_evidence("job-contra", segs, vis)
    # Contradictory sugar vs salt and unrelated ambient comment vs milk must NOT force matches
    assert all(s.source_type != "fused" for s in out)
    assert len(out) == 4
    assert all(s.alignment_score is None for s in out)


def test_multiple_candidates_and_multiple_supporting_frames():
    segs = [_seg(0, 10.0, 14.0, "Thoda ghee daal ke ache se bhuno.")]
    vis = [
        _vis(
            "vis-a",
            10.5,
            12.0,
            "Spoonful of ghee added to kadhai.",
            ingredients=["ghee"],
            frame_keys=["frames/j/f1.jpg", "frames/j/f2.jpg"],
        ),
        _vis(
            "vis-b",
            12.2,
            13.8,
            "Ghee melting and coating the kadhai.",
            ingredients=["ghee"],
            action="saute",
            frame_keys=["frames/j/f2.jpg", "frames/j/f3.jpg"],
        ),
    ]
    out = align_multimodal_evidence("job-multi", segs, vis)
    assert len(out) == 1
    assert out[0].source_type == "fused"
    assert out[0].frame_keys == ["frames/j/f1.jpg", "frames/j/f2.jpg", "frames/j/f3.jpg"]
    assert out[0].source_visual_event_ids == ["vis-a", "vis-b"]


def test_overlapping_transcript_segments_and_empty_inputs():
    assert align_multimodal_evidence("job-empty", [], []) == []

    segs = [
        _seg(0, 1.0, 5.0, "Ghee daal do."),
        _seg(1, 3.0, 7.0, "Gajar bhuno."),
    ]
    out = align_multimodal_evidence("job-overlap", segs, [])
    assert len(out) == 2
    assert [s.source_type for s in out] == ["audio", "audio"]
    assert out[0].start_time <= out[1].start_time


def test_invalid_timestamps_raise_value_error():
    bad_seg = TranscriptSegment(
        segment_index=0,
        start_time=10.0,
        end_time=5.0,
        transcript_text="Invalid range.",
    )
    with pytest.raises(ValueError):
        align_multimodal_evidence("job-bad", [bad_seg], [])

    with pytest.raises(ValueError):
        VisualEventInput(
            event_id="vis-bad",
            start_time=8.0,
            end_time=4.0,
            visual_description="Invalid",
        )

    ok_seg = _seg(0, 1.0, 12.0, "Ghee daal do.")
    with pytest.raises(ValueError):
        align_multimodal_evidence("job-dur", [ok_seg], [], video_duration_sec=10.0)


def test_ss02_fixtures_and_pluggable_similarity_fn():
    raw_segs = json.loads(
        (FIXTURES_DIR / "transcript_segments.json").read_text(encoding="utf-8")
    )
    segs = [TranscriptSegment.model_validate(item) for item in raw_segs]
    raw_vis = json.loads(
        (FIXTURES_DIR / "ss02_visual_events.json").read_text(encoding="utf-8")
    )
    vis = [
        VisualEventInput(
            event_id=f"ss02-{idx}",
            start_time=max(0.0, item["timestamp"] - 1.0),
            end_time=item["timestamp"] + 1.0,
            frame_keys=[item["frame_key"]],
            visible_ingredients=[item["ingredient"]] if item.get("ingredient") else [],
            action=item.get("action"),
            visual_description=item["pan_or_bowl_state"],
            quantity_status="observed" if "tbsp" in item.get("estimated_quantity", "") else "unknown",
            observed_quantity=item.get("estimated_quantity"),
        )
        for idx, item in enumerate(raw_vis)
    ]

    # Pluggable similarity hook (SS-05 readiness)
    out = align_multimodal_evidence(
        "job-fixture-001",
        segs,
        vis,
        config=AlignmentConfig(candidate_window_sec=8.0),
        similarity_fn=lambda a, b: 0.8 if ("ghee" in a.lower() and "ghee" in b.lower()) else 0.1,
    )
    assert len(out) >= 4
    assert any(s.source_type == "fused" and s.ingredient == "ghee" for s in out)


def test_sqlite_persistence_idempotency_and_job_compatibility(isolated_db):
    job_id = "ss04-db-job-001"
    create_job(
        job_id=job_id,
        filename="halwa.mp4",
        s3_key=f"uploads/{job_id}/halwa.mp4",
        status=JobStatus.COMPLETED,
    )
    demo_recipe = get_demo_recipe()
    save_recipe(job_id, demo_recipe)

    segs = [
        _seg(0, 1.0, 4.0, "Thoda sa ghee daal do."),
        _seg(1, 10.0, 14.0, "Ab gajar bhun lo."),
    ]
    vis = [
        _vis(
            "vis-1",
            2.0,
            3.5,
            "Ghee melting in kadhai.",
            ingredients=["ghee"],
            qty_status="observed",
            obs_qty="1 visible spoonful",
        )
    ]

    first = run_evidence_alignment_stage(job_id, segs, visual_events=vis)
    assert len(first) == 2

    # Repeat processing must replace atomically without creating duplicates
    second = run_evidence_alignment_stage(job_id, segs, visual_events=vis)
    loaded = load_evidence_segments(job_id)
    assert len(loaded) == len(second) == 2
    assert [s.segment_id for s in loaded] == ["seg-001", "seg-002"]
    assert loaded[0].start_time <= loaded[1].start_time

    # Existing recipe persistence remains intact
    loaded_recipe = load_recipe(job_id)
    assert loaded_recipe is not None
    assert loaded_recipe.title == demo_recipe.title

    # Explicit save/delete helpers
    save_evidence_segments(job_id, list(reversed(loaded)))
    reloaded = load_evidence_segments(job_id)
    assert [s.start_time for s in reloaded] == [1.0, 10.0]

    delete_evidence_segments(job_id)
    assert load_evidence_segments(job_id) == []
