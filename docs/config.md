# Snow Sage — Configuration & Runbook (`docs/config.md`)

**Security Rule:** Never commit `.env`, AWS access keys, session tokens, private S3 URLs, or account IDs. List environment variable **names** only.

---

## 1. Environment Variable Names (`.env.example`)

### Currently Used by Backend (`backend/config.py`)
| Variable Name | Default / Purpose | Verified on AWS (Tanishka) |
|---|---|---|
| `AWS_ACCESS_KEY_ID` | Optional static key (prefer `AWS_PROFILE`, default chain, or EC2 IAM role) | N/A |
| `AWS_SECRET_ACCESS_KEY` | Optional static secret (prefer `AWS_PROFILE`, default chain, or EC2 IAM role) | N/A |
| `AWS_SESSION_TOKEN` | Optional temporary session token | N/A |
| `AWS_PROFILE` | Optional AWS CLI named profile | Pending Tanishka |
| `AWS_REGION` | `ap-south-1` (must match S3 bucket, Transcribe, and Bedrock region) | Pending Tanishka |
| `S3_BUCKET_NAME` | Private S3 bucket for uploads and extracted keyframes | Pending Tanishka |
| `BEDROCK_MODEL_ID` | `us.amazon.nova-pro-v1:0` (verify regional model/inference profile access) | Pending Tanishka |
| `SQLITE_DB_PATH` | `backend/data/andaaz_se.db` (local SQLite WAL path) | Local default |
| `TEMP_DIR` | `backend/tmp` (temporary video/frame extraction folder) | Local default |
| `FRONTEND_ORIGIN` | `http://localhost:5173` (allowed CORS origin) | Local default |

### Embeddings & Qdrant (SS-05)
| Variable Name | Default / Purpose | Verified on AWS (Tanishka) |
|---|---|---|
| `EMBEDDING_MODEL_ID` | `amazon.titan-embed-text-v2:0` (Bedrock text embedding model ID) | Pending Tanishka |
| `EMBEDDING_DIMENSIONS` | `1024` (vector dimension matching collection config) | Local default |
| `QDRANT_URL` | `http://127.0.0.1:6333` (local/private Qdrant endpoint) | Local Docker default |
| `QDRANT_API_KEY` | Optional Qdrant API key (blank for local localhost Docker) | Local default |
| `QDRANT_COLLECTION_NAME` | `snow_sage_evidence_v1_1024` (versioned collection tied to model/dimension) | Local default |
| `RETRIEVAL_TOP_K` | `5` (default semantic search result count) | Local default |
| `ENABLE_CHAT_AGENT` | `true` (enables SS-09 Strands chat agent on `/ask`) | Local default |
| `RAG_MODE` | `agentic` (`agentic` or `baseline` SS-06 RAG) | Local default |
| `AGENT_MAX_TOOL_CALLS` | `6` (maximum tool invocations per question) | Local default |
| `AGENT_MAX_MODEL_CALLS` | `4` (maximum model/vision calls per question) | Local default |
| `AGENT_TIMEOUT_SEC` | `25.0` (agent execution timeout in seconds) | Local default |

---

## 2. Verified Local Run Commands

### Backend (from `backend/`)
```powershell
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\python.exe -m uvicorn main:app --reload --port 8000
```

### Frontend (from `frontend/`)
```powershell
npm run build
npm run dev
```

### Local Qdrant Vector Database (from repo root)
```powershell
docker compose up -d qdrant
```
- Bound to `127.0.0.1:6333` (HTTP) and `127.0.0.1:6334` (gRPC) using pinned `qdrant/qdrant:v1.13.4` and persistent volume `qdrant_storage`.
- Automated tests use `QdrantClient(":memory:")` + `DeterministicTestEmbeddingProvider` (no AWS or Docker required).
- **Backend Health:** `http://127.0.0.1:8000/api/health`
- **Swagger Docs:** `http://127.0.0.1:8000/docs`
