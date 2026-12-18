# Snow Sage — Architecture & Collaboration Decisions (`docs/decisions.md`)

All decisions below reflect `Snow_Sage_Shared_Development_Handbook_v2.pdf` and agreed team rules. Changes to stack, schemas, routes, shared files, or AWS configuration require joint approval from Saransh and Tanishka.

---

| Decision ID | Topic | Approved Choice | Reason / Notes | Status |
|---|---|---|---|---|
| **DEC-001** | Product Identity | Extend Andaaz Se prototype into **Snow Sage** (*Winter Wisdom. Powered by AI.*). | Preserve working ingestion/recipe foundation; add winter theme + multimodal RAG. | Approved (Handbook v2.0) |
| **DEC-002** | Application Architecture | Modular monolith: React 18 + Vite + Tailwind 3 + FastAPI + SQLite (WAL) + `BackgroundTasks`. | Avoid premature microservices, DynamoDB, SQS, Celery, or LangGraph during MVP. | Approved (Handbook v2.0) |
| **DEC-003** | AI & Retrieval Stack | S3 + Transcribe + OpenCV + Bedrock (Nova / Strands) + Bedrock text embeddings + Qdrant. | Embed fused transcript + visual observations as text; retrieve original S3 frames at answer time. | Approved (Handbook v2.0) |
| **DEC-004** | AWS Account & Local Dev Split | Tanishka operates the AWS account; Saransh develops locally with synthetic fixtures & default Boto3 credential chain support. | Prevents credential sharing while enabling parallel backend development. | Approved (Handbook v2.0) |
| **DEC-005** | Git Branching Model | `main` (stable), `develop` (integration), and task-specific feature branches off `develop` (e.g., `feature/ss-02-saransh-local-support`). | Follows Handbook v2.0 (page 18); avoids permanent per-developer branches. | Approved (Handbook v2.0) |
| **DEC-006** | Credential Resolution (SS-02) | `backend/config.py` and `recipe_agent.py` support Boto3 default credential chain, `AWS_PROFILE`, `AWS_SESSION_TOKEN`, and EC2 IAM roles while staying backward-compatible with static `.env` keys. | Required for secure local/EC2 operation without static IAM keys (`s3_service.py` update queued for Tanishka coordination). | Implemented on `feature/ss-02-saransh-local-support` (Pending Tanishka review) |
