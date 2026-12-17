import type { JobStatusResponse, UploadUrlResponse } from "../types/recipe";

const API_BASE = "/api";

async function handleJsonResponse<T>(resp: Response): Promise<T> {
  if (!resp.ok) {
    let detail = `Request failed (${resp.status})`;
    try {
      const err = await resp.json();
      if (typeof err?.detail === "string") {
        detail = err.detail;
      }
    } catch {
      // Ignore JSON parse failure
    }
    throw new Error(detail);
  }
  return resp.json() as Promise<T>;
}

export async function requestUploadUrl(
  filename: string,
  contentType: string
): Promise<UploadUrlResponse> {
  const resp = await fetch(`${API_BASE}/upload-url`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ filename, content_type: contentType }),
  });
  return handleJsonResponse<UploadUrlResponse>(resp);
}

export function uploadFileToS3(
  uploadUrl: string,
  file: File,
  onProgress: (percent: number) => void
): Promise<void> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("PUT", uploadUrl);
    xhr.setRequestHeader("Content-Type", file.type || "video/mp4");

    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && event.total > 0) {
        onProgress(Math.round((event.loaded / event.total) * 100));
      }
    };

    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        onProgress(100);
        resolve();
      } else {
        reject(
          new Error(
            `S3 upload failed with status ${xhr.status}. Check S3 CORS configuration.`
          )
        );
      }
    };

    xhr.onerror = () => {
      reject(
        new Error(
          "Network error uploading directly to S3. Verify S3 CORS allows PUT from http://localhost:5173."
        )
      );
    };

    xhr.send(file);
  });
}

export async function startJobProcessing(jobId: string): Promise<void> {
  const resp = await fetch(`${API_BASE}/jobs/${encodeURIComponent(jobId)}/process`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ force: false }),
  });
  await handleJsonResponse(resp);
}

export async function fetchJobStatus(jobId: string): Promise<JobStatusResponse> {
  const resp = await fetch(`${API_BASE}/jobs/${encodeURIComponent(jobId)}`);
  return handleJsonResponse<JobStatusResponse>(resp);
}

export async function fetchDemoJob(): Promise<JobStatusResponse> {
  const resp = await fetch(`${API_BASE}/demo-recipe`);
  return handleJsonResponse<JobStatusResponse>(resp);
}
