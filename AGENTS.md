# AGENTS.md — Snow Sage AI Collaboration Rules

**Project:** Snow Sage — *Winter Wisdom. Powered by AI.* (extending the Andaaz Se prototype for AWS Winter Hacks 2026)  
**Developers:** Saransh Neema & Tanishka Vyas  
**AWS Account / Cloud Operator:** Tanishka Vyas (AWS configured on her PC only)

---

## 1. Source of Truth (Highest to Lowest)
1. **Jointly approved Git documents:** `docs/decisions.md`, `docs/contracts.md`, and `docs/status.md`.
2. **Actual checked-out repository:** Current commit, source files, tests, and observed tool output. If code conflicts with a contract, report the discrepancy rather than silently changing the contract.
3. **Master Reference:** `Snow_Sage_Shared_Development_Handbook_v2.pdf` (especially pages 16–25).
4. **Individual AI chats:** Advisory only; never a shared source of truth.

---

## 2. Non-Negotiable Architecture & Scope Decisions
- **Identity:** Snow Sage (winter cooking first; winter/festive expansion later).
- **Stack:** React 18 + Vite + TypeScript + Tailwind CSS 3 + Lucide React; Python 3.11 + FastAPI + Pydantic + Uvicorn + Boto3 + SQLite (WAL mode) + FastAPI `BackgroundTasks`; Amazon S3 + Amazon Transcribe + OpenCV + Amazon Bedrock (Nova / Strands Agents SDK) + Bedrock text embeddings + Qdrant.
- **Deferred (Do NOT introduce during MVP):** DynamoDB, SQS, Celery/Redis, LangGraph, Neo4j/knowledge graphs, microservices rewrite, arbitrary YouTube downloading.
- **Scope Priority:** P0 MVP before P1/P2. Preserve existing demo mode, existing REST routes, and real processing pipeline. Never fabricate ingredient quantities, visual observations, or test results.

---

## 3. File-Level Ownership Matrix

| Domain / Files | Primary Owner | Boundary / Review Rule |
|---|---|---|
| `backend/main.py`, `config.py`, `db.py`, `schemas.py`, `requirements.txt` | **Saransh** | Shared contracts; Tanishka reviews API/config changes. |
| `backend/services/s3_service.py`, `transcribe_service.py`, `video_service.py` | **Tanishka** | Saransh reviews persistence & evidence output contracts. |
| `backend/services/vision_service.py` (new) | **Tanishka** | Extract reusable vision logic from recipe agent only with agreed interface. |
| `backend/services/pipeline.py` | **Saransh** | Tanishka delivers media functions; Saransh integrates stages. Do not both edit simultaneously. |
| `backend/services/alignment_service.py`, `embedding_service.py`, `vector_store.py`, `rag_service.py` (new) | **Saransh** | Tanishka provides sanitized fixtures & cloud validation. |
| `backend/agents/recipe_agent.py`, `chat_agent.py` (new) | **Saransh** | Tanishka reviews vision extraction/recipe behavior. |
| `frontend/src/**`, `frontend/index.html`, `frontend/tailwind.config.js`, `package*.json` | **Tanishka** | Saransh provides API contract; no parallel UI edits by Saransh. |
| `backend/tests/**` | **Task owner** | Saransh integrates common fixtures & `test_pipeline.py`; partner reviews. |
| `infra/**`, `Dockerfile`, `docker-compose.yml`, `.env.example` | **Saransh prepares** | Tanishka approves cloud settings & executes. No secrets. |
| `AGENTS.md`, `docs/*.md` | **Saransh integrates; both approve** | One person updates shared docs per merge; both approve contract/decision changes. |

---

## 4. Git Collaboration Rules
- **Branches:**
  - `main`: stable release (protected; never push directly).
  - `develop`: common integration branch.
  - Task-specific feature branches off `develop` (e.g., `feature/ss-02-saransh-local-support`, `feature/ss-03-tanishka-video-vision`, `feature/ss-04-saransh-evidence`). Do not create permanent per-developer branches.
- **Rules:**
  - Never force-push shared branches (`main`, `develop`), never reset another developer's work, and never discard uncommitted changes.
  - Never commit `.env`, AWS keys/tokens, SQLite DBs (`*.db*`), `.venv/`, `node_modules/`, raw media, or presigned URLs.

---

## 5. Pre-Edit & Execution Rules for AI Assistants
1. Identify developer, assigned task ID, active branch, and base SHA before editing.
2. Inspect actual files and `git status` — never guess implementations or claim unexecuted tests passed.
3. Do not edit the other developer's owned files without explicit coordination.
4. Do not invoke paid AWS services, provision cloud resources, or deploy without explicit authorization from Tanishka.
5. Produce a structured development handoff report at the end of every task.
