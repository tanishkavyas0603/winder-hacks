import type { JobStatusResponse, UploadUrlResponse } from "../types/recipe";

const API_BASE = "/api";

function mapStatusMessage(status: number, serverDetail?: string): string {
  if (status === 404) {
    return serverDetail || "Job or resource was not found (404).";
  }
  if (status === 409) {
    return serverDetail || "Job is not ready yet (409). Please wait for processing to finish.";
  }
  if (status === 422) {
    return serverDetail || "Invalid request input (422). Check file type or fields.";
  }
  if (status === 429) {
    return serverDetail || "Rate limit or quota reached (429). Please retry shortly.";
  }
  if (status >= 500) {
    return serverDetail || `Backend service error (${status}). Please try again.`;
  }
  return serverDetail || `Request failed (${status}).`;
}

async function handleJsonResponse<T>(resp: Response): Promise<T> {
  if (!resp.ok) {
    let serverDetail: string | undefined;
    try {
      const err = await resp.json();
      if (typeof err?.detail === "string") {
        serverDetail = err.detail;
      }
    } catch {
      // Ignore JSON parse failure
    }
    throw new Error(mapStatusMessage(resp.status, serverDetail));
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
            `Upload to storage failed (HTTP ${xhr.status}). Verify S3 CORS and bucket permissions.`
          )
        );
      }
    };

    xhr.onerror = () => {
      reject(
        new Error(
          "Network error uploading directly to S3. Verify S3 CORS allows PUT from this origin."
        )
      );
    };

    xhr.send(file);
  });
}

export async function startJobProcessing(
  jobId: string,
  force = false
): Promise<void> {
  const resp = await fetch(`${API_BASE}/jobs/${encodeURIComponent(jobId)}/process`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ force }),
  });
  await handleJsonResponse(resp);
}

export async function fetchJobStatus(
  jobId: string,
  signal?: AbortSignal
): Promise<JobStatusResponse> {
  const resp = await fetch(`${API_BASE}/jobs/${encodeURIComponent(jobId)}`, {
    signal,
  });
  return handleJsonResponse<JobStatusResponse>(resp);
}

export async function fetchDemoJob(signal?: AbortSignal): Promise<JobStatusResponse> {
  const resp = await fetch(`${API_BASE}/demo-recipe`, { signal });
  return handleJsonResponse<JobStatusResponse>(resp);
}
