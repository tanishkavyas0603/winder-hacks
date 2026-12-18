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

### Proposed Additions for Phases 3–4 (Jointly Confirmed Before SS-05)
| Variable Name | Purpose |
|---|---|
| `EMBEDDING_MODEL_ID` | Bedrock text embedding model ID (e.g., Titan Text Embeddings V2 candidate) |
| `QDRANT_URL` | Local/private Qdrant endpoint (e.g., `http://127.0.0.1:6333`) |
| `QDRANT_COLLECTION` | Versioned Qdrant collection name tied to embedding dimension |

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

- **Local UI:** `http://localhost:5173`
- **Backend Health:** `http://127.0.0.1:8000/api/health`
- **Swagger Docs:** `http://127.0.0.1:8000/docs`
