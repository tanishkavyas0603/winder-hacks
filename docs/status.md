# Snow Sage — Shared Project Status (`docs/status.md`)

**Last Updated:** 2026-12-19 00:45 IST  
**Base Branch / Commit:** `develop` @ `05b3c38` (`Merge pull request #7 from tanishkavyas0603/feature/ss-06-saransh-rag`)  
**Active Branch (Saransh):** `feature/ss-09-saransh-agent` (branched from `develop`)  
**Remote Feature Branches Observed (`origin`):**
- `origin/feature/ss-03-tanishka-video-vision` (`74f06a0`)
- `origin/feature/ss-07-tanishka-winter-ui` (`afa233b`)
- `origin/feature/ss-08-tanishka-workspace` (`fe15d8c`)

---

## Current Task Status

| Task ID | Phase | Owner(s) | Status | Notes |
|---|---|---|---|---|
| **SS-01** | 0 — Environment & Baseline | Saransh (backend), Tanishka (frontend) | **VERIFIED (Local)** | Backend venv, `npm ci`, `pytest`, `npm run build`, `/api/health`, `/api/demo-recipe`, Vite `/api` proxy verified. |
| **SS-02 (Local)** | 1 — Credential Chain & Fixtures | Saransh | **COMPLETED (Local)** | `config.py` & `recipe_agent.py` updated for default Boto3 credential chain / profile / session token / IAM role; synthetic fixtures added in `backend/tests/fixtures/`; 12/12 tests pass. |
| **SS-02 (Cloud)** | 1 — AWS Account & Smoke Test | Tanishka | **PENDING / UNVERIFIED** | Requires Tanishka's AWS account verification & real MP4 smoke test. |
| **SS-03** | 2 — Visual Intelligence & Evidence | Tanishka | **IN PROGRESS (Remote)** | Seen on `origin/feature/ss-03-tanishka-video-vision` (not yet merged to `develop`). |
| **SS-04** | 2 — Temporal Alignment & Persistence | Saransh | **MERGED (`0530cdf`)** | Merged into `develop` via PR #2. |
| **SS-05** | 3 — Embeddings & Qdrant | Saransh | **MERGED (`bc622f6`)** | Merged into `develop` via PR #3. |
| **SS-06** | 4 — Multimodal RAG & Chat APIs | Saransh | **MERGED (`05b3c38`)** | Merged into `develop` via PR #7. |
| **SS-09** | 5 — Strands Agent Extension | Saransh | **COMPLETED (Local + Simulated Runner)** | Implemented `chat_agent.py` (6 bounded tools, unsupported-claim guard, baseline RAG fallback), `content_hash` freshness guard, config flags, and `test_ss09_chat_agent.py`. Live Strands/Bedrock execution pending Tanishka's AWS verification. |
| **SS-07** | 6 — Winter UI/UX | Tanishka | **IN PROGRESS (Remote)** | Seen on `origin/feature/ss-07-tanishka-winter-ui` (not yet merged to `develop`). |
| **SS-08** | 6 — Interactive Video & Chat Workspace | Tanishka | **IN PROGRESS (Remote)** | Seen on `origin/feature/ss-08-tanishka-workspace` (not yet merged to `develop`). |
| **SS-09** | 5 — Strands Agent Extension | Saransh | TODO | Depends on SS-06. |
| **SS-10** | 7 — AWS Deployment | Saransh (artifacts), Tanishka (deploy) | TODO | Depends on working P0 core. |
| **SS-11** | 8 — Testing, Evaluation & Submission | Shared | TODO | Depends on SS-06/08/10. |
| **SS-12** | P1 — Guided Learning & Clarification | Tanishka (UI), Saransh (APIs) | TODO | Only after P0. |

---

## Coordination Notes for Tanishka
1. **Shared Docs & Contracts:** Review `AGENTS.md`, `docs/contracts.md`, `docs/decisions.md`, `docs/config.md`, and `docs/status.md` once published to `develop`.
2. **`backend/services/s3_service.py` (`get_boto3_client`):** Currently requires static `AWS_ACCESS_KEY_ID` & `AWS_SECRET_ACCESS_KEY` in `.env`. Recommend updating `get_boto3_client` (on your branch/coordination) to use `get_settings().build_boto3_session().client(...)` so S3 & Transcribe also support `AWS_PROFILE`, `AWS_SESSION_TOKEN`, and EC2 IAM roles.
3. **SS-03 / SS-04 Alignment:** Confirm the proposed `EvidenceSegment` & `/api/jobs/{job_id}/evidence` / `/api/jobs/{job_id}/ask` contracts in `docs/contracts.md`.
