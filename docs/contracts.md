# Snow Sage — Shared API & Evidence Contracts (`docs/contracts.md`)

**Contract Status:** Baseline routes reflect the inspected `main` (`c958822`) implementation. Proposed Snow Sage routes/schemas are marked **[PROPOSED — REQUIRES JOINT APPROVAL]** and must be agreed by both Saransh and Tanishka before incompatible changes are merged.

---

## 1. Currently Implemented API Contracts (`backend/main.py` & `backend/schemas.py`)

### Job States (`JobStatus` Enum)
```text
UPLOADING | TRANSCRIBING | EXTRACTING_FRAMES | AGENT_SYNTHESIS | COMPLETED | FAILED
```

### Existing Endpoints
| Method & Path | Request | Response (`200 OK`) | Source |
|---|---|---|---|
| `GET /api/health` | — | `{"status":"ok","aws_configured":bool,"region":str,"bedrock_model_id":str}` | `backend/main.py` |
| `POST /api/upload-url` | `UploadUrlRequest`: `{filename, content_type="video/mp4"}` | `UploadUrlResponse`: `{job_id, upload_url, s3_key, expires_in=900}` | `backend/schemas.py` |
| `POST /api/jobs/{job_id}/process` | Optional `ProcessJobRequest`: `{force=false}` | `ProcessJobResponse`: `{job_id, status, message}` | `backend/schemas.py` |
| `GET /api/jobs/{job_id}` | — | `JobStatusResponse`: `{job_id, filename, s3_key, status, progress, stage_message, error_message, video_url, recipe, is_demo, created_at, updated_at}` | `backend/schemas.py` |
| `GET /api/demo-recipe` | — | `JobStatusResponse` (`job_id="demo-gajar-halwa"`, `is_demo=true`, `status="COMPLETED"`) | `backend/main.py` |
| `GET /api/demo/frames/{step_num}.svg` | — | `image/svg+xml` | `backend/main.py` |

### Existing Core Data Schemas (`backend/schemas.py` ↔ `frontend/src/types/recipe.ts`)
- **`TranscriptSegment`:** `segment_index: int`, `start_time: float`, `end_time: float`, `transcript_text: str`, `language_code: str | null`, `matched_keywords: list[str]`
- **`KeyframeMetadata`:** `frame_index: int`, `timestamp: float`, `segment_index: int | null`, `trigger_reason: str`, `s3_key: str`, `frame_url: str`, `local_path: str | null`
- **`IngredientItem`:** `name: str`, `spoken_estimate: str`, `calibrated_quantity: str`, `confidence: "high" | "medium" | "low"`
- **`RecipeStep`:** `step_number: int`, `start_time: float`, `end_time: float`, `original_hinglish_quote: str`, `clear_english_instruction: str`, `visual_checkpoint_description: str`, `keyframe_url: str`, `pro_tip: str`
- **`RecipeOutput`:** `title: str`, `prep_summary: str`, `ingredients: list[IngredientItem]`, `steps: list[RecipeStep]`

---

## 2. Proposed Snow Sage Contracts [PROPOSED — REQUIRES JOINT APPROVAL]

### 2.1 Job State Compatibility (Coordinated Update)
Retain all existing `JobStatus` states (`UPLOADING`, `TRANSCRIBING`, `EXTRACTING_FRAMES`, `AGENT_SYNTHESIS`, `COMPLETED`, `FAILED`). Any new intermediate states (`ANALYZING_VISUALS`, `ALIGNING_EVIDENCE`, `INDEXING`) or `READY` mapping will only be added via a coordinated enum update.

### 2.2 Visual Evidence Record (SS-03 — Tanishka Output -> Saransh Input)
Observed on `origin/feature/ss-03-tanishka-video-vision` (`backend/tests/fixtures/visual_events.json`, unmerged):
```json
{
  "event_id": "vis-01",
  "start_time": 6.0,
  "end_time": 8.0,
  "frame_ids": ["frame-001", "frame-002"],
  "frame_keys": ["frames/job-fixture-01/frame_001_6000ms.jpg"],
  "visible_ingredients": ["ghee"],
  "action": "add_ingredient",
  "gesture": "pouring from tablespoon",
  "visual_description": "One visible spoonful of melted ghee poured into heated kadhai; exact gram weight unconfirmed.",
  "quantity_status": "observed",
  "observed_quantity": "1 visible spoonful",
  "timing_relation": "speech_before_action"
}
```
*Compatibility Note:* Tanishka's SS-03 visual events use `start_time`/`end_time`, `frame_keys[]`, `visible_ingredients[]`, `gesture`, `observed_quantity`, and `timing_relation` (`speech_before_action | speech_after_action | silent_gesture | visual_only`). Store S3 `frame_key`s, never expiring presigned URLs, in canonical persistence.

### 2.3 Temporally Aligned Multimodal Evidence Segment (Schema v1, SS-04)
```json
{
  "segment_id": "seg-01",
  "job_id": "job-test-01",
  "start_time": 1.0,
  "end_time": 3.95,
  "audio_start_time": 1.0,
  "audio_end_time": 3.95,
  "visual_timestamp": 2.48,
  "transcript": "Kadhai garam karke thoda sa ghee daal do.",
  "visual_description": "Heavy steel kadhai with ~2 tbsp melted golden ghee.",
  "action": "add_ingredient",
  "ingredient": "ghee",
  "frame_keys": ["frames/job-test-01/frame_001_2480ms.jpg"],
  "source_type": "fused",
  "quantity_status": "observed",
  "alignment_score": 0.91,
  "evidence_version": 1,
  "embedding_model": "amazon.titan-embed-text-v2:0"
}
```
- `source_type`: `"audio" | "visual" | "fused"` (retain unmatched audio-only and visual-only events; never force matches).
- `quantity_status`: `"confirmed" | "observed" | "unknown"` (separate from `alignment_score`).
- `alignment_score`: `float | null` (Tanishka's SS-03 `evidence.json` uses `null` for unmatched `audio`/`visual`-only segments; `SS-04` should treat `alignment_score` as nullable).
- `audio_start_time`, `audio_end_time`, `visual_timestamp`, and `embedding_model` are proposed optional/nullable extensions beyond the base Handbook v2.0 `evidence.json` fields.
- Validation: `0 <= start_time <= end_time <= video_duration` (when duration is known).

### 2.4 Evidence Retrieval Endpoint (`SS-06`)
- **`GET /api/jobs/{job_id}/evidence`**
  - Returns ordered `TranscriptSegment`s and aligned `EvidenceSegment`s with stable `segment_id`s, source timestamps, and authorized `frame_url`s generated at response time.

### 2.5 Multimodal RAG / Q&A Endpoint (`SS-06`)
- **`POST /api/jobs/{job_id}/ask`**
  - **Request:**
    ```json
    {
      "question": "How much ghee?",
      "current_time": 41.2
    }
    ```
    (`current_time` optional; seconds from video start)
  - **Response (`200 OK`):**
    ```json
    {
      "answer": "One visible spoonful; exact volume is unknown.",
      "status": "partial",
      "needs_clarification": true,
      "uncertainty_reason": "Spoken phrase 'thoda sa' and camera angle do not confirm exact milliliters.",
      "citations": [
        {
          "segment_id": "seg-01",
          "start_time": 1.0,
          "end_time": 3.95,
          "source_type": "fused",
          "transcript_quote": "Kadhai garam karke thoda sa ghee daal do.",
          "frame_url": null
        }
      ]
    }
    ```
  - `status`: `"answered" | "partial" | "unknown"`
  - `citations[]`: Backend validates every `segment_id` against retrieved, job-scoped evidence; `frame_url` is nullable and generated at response time.
  - **Error Codes:** `404` missing/unauthorized job, `409` job not ready, `422` invalid input, `429` quota, `5xx` sanitized service failure (no raw model errors or signed URLs in logs).

### 2.6 Interactive Clarification Endpoint (`SS-12` — P1)
- **`POST /api/jobs/{job_id}/clarify`**
  - Creator-confirmed correction for an `unknown`/`partial` `segment_id`; preserves original source evidence, stores correction separately with provenance, and triggers targeted reindex.
