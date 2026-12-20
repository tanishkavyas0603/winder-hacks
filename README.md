# Snow Sage (Andaaz Se)

Winter Wisdom. Powered by AI. Convert casual, spoken Hinglish home-cooking videos (where measurements and timing are approximate, like *"thoda sa"* or *"jab tak rang badal na jaye"*) into structured, evidence-grounded recipes, synchronized transcripts, and cited multimodal Q&A.

## Project Structure

- `backend/` — FastAPI + SQLite (WAL mode) + Qdrant (`docker-compose.yml` or embedded `QDRANT_LOCAL_PATH`) + AWS S3 (`ap-southeast-2`) + Amazon Transcribe / optional `faster-whisper` (`local_whisper`) + OpenCV keyframe extraction + Strands Agents SDK (`strands-agents`) on Amazon Bedrock (`apac.amazon.nova-pro-v1:0` / `us.amazon.nova-pro-v1:0`) or Google Gemini (`google-genai` / `gemini-3.5-flash-lite`) + Bedrock Titan Text Embeddings V2 / optional `paraphrase-multilingual-MiniLM-L12-v2` (`local_sentence_transformers`, 384 dims).
- `frontend/` — React 18 + TypeScript + Vite + Tailwind CSS 3 + Lucide icons.
- `deploy/` — Production Ubuntu 24.04 EC2 deployment assets (`ec2_deploy.sh`, `nginx_snowsage.conf`, `snowsage.service`).
- `.env.example` — Root configuration template (never commit `.env`).

## Setup

1. Copy `.env.example` to `.env` in the repository root and configure your AWS credentials, bucket, and regions:
   ```powershell
   Copy-Item .env.example .env
   ```
   - `S3_REGION=ap-southeast-2` & `TRANSCRIBE_REGION=ap-southeast-2` (must match your private S3 bucket)
   - `BEDROCK_REGION=ap-southeast-2` with `BEDROCK_MODEL_ID=apac.amazon.nova-pro-v1:0` (or `us-west-2` / `us.amazon.nova-pro-v1:0` if cross-region Bedrock access is permitted)
   - `EMBEDDING_REGION=ap-southeast-2` with `EMBEDDING_MODEL_ID=amazon.titan-embed-text-v2:0` (`1024` dims)
   - **AWS Sandbox Restrictions & Explicit Opt-In Local Providers:**
     If your hackathon AWS account restricts regions to `ap-southeast-2`, blocks Amazon Transcribe via Organizations SCP, or denies Bedrock Nova / Titan Embeddings (`ValidationException: Operation not allowed`), you can enable explicit opt-in local providers in `.env`:
     - `TRANSCRIBE_PROVIDER=local_whisper` (`WHISPER_MODEL_SIZE=base`, CPU INT8) for Hinglish timestamped transcription
     - `EMBEDDING_PROVIDER=local_sentence_transformers` with `EMBEDDING_MODEL_ID=sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`, `EMBEDDING_DIMENSIONS=384`, and `QDRANT_COLLECTION_NAME=snow_sage_evidence_v1_local_384`
     - `QDRANT_URL=local` and `QDRANT_LOCAL_PATH=backend/data/qdrant` for single-process embedded Qdrant without Docker
     - `LLM_PROVIDER=gemini` with `GEMINI_API_KEY` and `GEMINI_MODEL=gemini-3.5-flash-lite` (using the official `google-genai` SDK + Strands `GeminiModel` adapter) when Amazon Bedrock model inference is unavailable on your AWS account
   - When Amazon Bedrock is selected (`LLM_PROVIDER=bedrock`) and unavailable, live recipe synthesis returns a clear error explaining that Bedrock is unavailable on the AWS account, while **Demo Mode** (`Load Sample Demo (Gajar Ka Halwa)`) remains fully functional offline without fabricating live AI answers.
2. Configure Qdrant vector storage:
   - **Docker:** `docker compose up -d qdrant` (uses `QDRANT_URL=http://127.0.0.1:6333`).
   - **Single-Process Embedded (No Docker):** Set `QDRANT_URL=local` and `QDRANT_LOCAL_PATH=backend/data/qdrant` (requires `--workers 1` in Uvicorn).
3. Ensure your S3 bucket CORS policy allows direct browser `PUT` uploads from `http://localhost:5173` (and your production domain/IP when deployed):
   ```json
   [
     {
       "AllowedHeaders": ["*"],
       "AllowedMethods": ["PUT", "GET", "HEAD"],
       "AllowedOrigins": ["http://localhost:5173", "http://127.0.0.1:5173"],
       "ExposeHeaders": ["ETag"]
     }
   ]
   ```

## Run Locally

**Terminal 1 — Backend (from `backend/`):**
```powershell
cd backend
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\uvicorn.exe main:app --host 127.0.0.1 --port 8000
```

**Terminal 2 — Frontend (from `frontend/`):**
```powershell
cd frontend
npm ci
npm run build
npm run dev
```

Open `http://localhost:5173`. Click **Load Sample Demo (Gajar Ka Halwa)** to explore the complete offline Gajar Ka Halwa recipe, ingredient checklist, step-by-step storyboard/visual checkpoints, timestamps, and demo navigation without AWS inference calls, or upload a consented MP4/MOV/WebM video when AWS services are enabled.

## Deploy to Ubuntu 24.04 EC2 (`ap-southeast-2`)

1. Launch an Ubuntu Server 24.04 LTS `t3.medium` (2 vCPU, 4 GB RAM, 20 GB gp3 EBS) in `ap-southeast-2` with an EC2 IAM Instance Profile allowing `s3:PutObject`, `s3:GetObject`, `s3:HeadObject`, and `s3:DeleteObject` on your private S3 bucket (plus Bedrock/Transcribe if permitted), and security group ports `22` (your IP), `80`, and `443`.
2. Copy the repository (excluding `.env`, `.venv`, `node_modules`, and `backend/data`) to `/opt/snowsage`, create `/opt/snowsage/.env` (with `FRONTEND_ORIGIN=http://<PUBLIC_IP>` or `https://<DOMAIN>`, `SQLITE_DB_PATH=/var/lib/snowsage/db/andaaz_se.db`, `QDRANT_URL=local`, `QDRANT_LOCAL_PATH=/var/lib/snowsage/qdrant`, `TEMP_DIR=/var/lib/snowsage/tmp`), and run:
   ```bash
   sudo bash deploy/ec2_deploy.sh /opt/snowsage <PUBLIC_IP_OR_DOMAIN>
   ```
3. `deploy/ec2_deploy.sh` installs Python, Node.js 20, `ffmpeg`, OpenCV system libs, Nginx, builds the React bundle into `/var/www/snowsage`, enables a 2 GB swap file if RAM < 6 GB, sets up the single-worker `snowsage.service` systemd unit with `HF_HOME=/var/lib/snowsage/hf_cache`, and proxies `/api/` to `127.0.0.1:8000`. Use `sudo htpasswd -c /etc/nginx/.htpasswd reviewer` and uncomment the `auth_basic` lines in `/etc/nginx/sites-available/snowsage` if you want reviewer-only gating, and configure Certbot/TLS for HTTPS on port 443.
