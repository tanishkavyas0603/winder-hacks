# Andaaz Se

Convert casual, spoken Hinglish home-cooking videos (where measurements and timing are approximate, like *"thoda sa"* or *"jab tak rang badal na jaye"*) into structured, beginner-friendly, step-by-step recipes with visual checkpoints.

## Project Structure

- `backend/` — FastAPI + SQLite (WAL mode) + AWS S3 + Amazon Transcribe (`hi-IN`, `en-IN`) + OpenCV keyframe extraction + Strands Agents SDK (`strands-agents`) on Amazon Bedrock.
- `frontend/` — React + TypeScript + Vite + Tailwind CSS + Lucide icons.
- `.env.example` — Root configuration template.

## Setup

1. Copy `.env.example` to `.env` in the repository root and fill in your AWS credentials, S3 bucket name, region, and Bedrock model ID:
   ```powershell
   Copy-Item .env.example .env
   ```
2. Ensure your S3 bucket CORS policy allows direct browser `PUT` uploads from `http://localhost:5173`:
   ```json
   [
     {
       "AllowedHeaders": ["*"],
       "AllowedMethods": ["PUT", "GET", "HEAD"],
       "AllowedOrigins": ["http://localhost:5173"],
       "ExposeHeaders": ["ETag"]
     }
   ]
   ```

## Run Locally

**Terminal 1 — Backend (from `backend/`):**
```powershell
cd backend
.\.venv\Scripts\uvicorn.exe main:app --reload --port 8000
```

**Terminal 2 — Frontend (from `frontend/`):**
```powershell
cd frontend
npm run dev
```

Open `http://localhost:5173`. You can click **Load Demo Recipe (Dadi's Gajar Ka Halwa)** immediately without waiting for AWS Transcribe, or drop an MP4/MOV/WebM video to run the full S3 → Transcribe → OpenCV → Strands Agent pipeline.
