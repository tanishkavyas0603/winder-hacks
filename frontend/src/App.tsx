import { useEffect, useState } from "react";
import { Snowflake } from "lucide-react";
import {
  fetchDemoJob,
  fetchJobStatus,
  requestUploadUrl,
  startJobProcessing,
  uploadFileToS3,
} from "./api/client";
import { ProcessingTracker } from "./components/ProcessingTracker";
import { RecipeView } from "./components/RecipeView";
import { UploadHome } from "./components/UploadHome";
import type {
  JobStatus,
  JobStatusResponse,
  UploadLanguageOption,
} from "./types/recipe";

type AppScreen = "home" | "processing" | "recipe";

function isTerminalDone(status: JobStatus): boolean {
  return status === "COMPLETED" || status === "READY";
}

export default function App() {
  const [screen, setScreen] = useState<AppScreen>("home");
  const [isUploading, setIsUploading] = useState(false);
  const [isLoadingDemo, setIsLoadingDemo] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [uploadingFilename, setUploadingFilename] = useState<string | null>(
    null
  );
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [activeJob, setActiveJob] = useState<JobStatusResponse | null>(null);
  const [seenStatuses, setSeenStatuses] = useState<JobStatus[]>([]);
  const [, setSelectedLanguage] = useState<UploadLanguageOption>("auto");

  // Poll job status while processing with clean abort/unmount cleanup
  useEffect(() => {
    if (screen !== "processing" || !activeJob) return;
    if (isTerminalDone(activeJob.status) || activeJob.status === "FAILED") {
      if (isTerminalDone(activeJob.status) && activeJob.recipe) {
        setScreen("recipe");
      }
      return;
    }

    let cancelled = false;
    const controller = new AbortController();

    const interval = window.setInterval(async () => {
      try {
        const updated = await fetchJobStatus(
          activeJob.job_id,
          controller.signal
        );
        if (cancelled) return;
        setActiveJob(updated);
        setSeenStatuses((prev) =>
          prev.includes(updated.status) ? prev : [...prev, updated.status]
        );
        if (isTerminalDone(updated.status) && updated.recipe) {
          setScreen("recipe");
        }
      } catch (err) {
        if (cancelled) return;
        if (err instanceof DOMException && err.name === "AbortError") return;
        setErrorMessage(
          err instanceof Error
            ? err.message
            : "Lost connection while polling job status."
        );
      }
    }, 3000);

    return () => {
      cancelled = true;
      controller.abort();
      window.clearInterval(interval);
    };
  }, [screen, activeJob]);

  const handleStartUpload = async (
    file: File,
    language: UploadLanguageOption
  ) => {
    if (isUploading) return;
    setErrorMessage(null);
    setSelectedLanguage(language);
    setIsUploading(true);
    setUploadProgress(0);
    setUploadingFilename(file.name);

    try {
      const contentType = file.type || "video/mp4";
      const init = await requestUploadUrl(file.name, contentType);
      await uploadFileToS3(init.upload_url, file, setUploadProgress);
      await startJobProcessing(init.job_id);
      const initialStatus = await fetchJobStatus(init.job_id);
      setActiveJob(initialStatus);
      setSeenStatuses(["UPLOADING", initialStatus.status]);
      setScreen("processing");
    } catch (err) {
      const msg =
        err instanceof Error ? err.message : "Failed to upload and start job.";
      setErrorMessage(msg);
    } finally {
      setIsUploading(false);
    }
  };

  const handleRetryProcessing = async () => {
    if (!activeJob) return;
    setErrorMessage(null);
    try {
      await startJobProcessing(activeJob.job_id, true);
      const refreshed = await fetchJobStatus(activeJob.job_id);
      setActiveJob(refreshed);
      setSeenStatuses((prev) =>
        prev.includes(refreshed.status) ? prev : [...prev, refreshed.status]
      );
    } catch (err) {
      const msg =
        err instanceof Error ? err.message : "Failed to retry job processing.";
      setErrorMessage(msg);
    }
  };

  const handleRefreshPlaybackUrl = async () => {
    if (!activeJob || activeJob.is_demo) return;
    const refreshed = await fetchJobStatus(activeJob.job_id);
    setActiveJob(refreshed);
  };

  const handleLoadDemo = async () => {
    if (isUploading || isLoadingDemo) return;
    setErrorMessage(null);
    setIsLoadingDemo(true);
    try {
      const demo = await fetchDemoJob();
      setActiveJob(demo);
      setSeenStatuses(["COMPLETED"]);
      setScreen("recipe");
    } catch (err) {
      const msg =
        err instanceof Error
          ? err.message
          : "Could not reach backend API to load sample demo.";
      setErrorMessage(msg);
    } finally {
      setIsLoadingDemo(false);
    }
  };

  const handleReset = () => {
    setActiveJob(null);
    setSeenStatuses([]);
    setErrorMessage(null);
    setUploadProgress(0);
    setUploadingFilename(null);
    setScreen("home");
  };

  return (
    <div className="min-h-screen bg-ice text-navy">
      {/* Snow Sage Header */}
      <header className="sticky top-0 z-30 border-b border-mist bg-white/85 backdrop-blur-md">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-3 sm:px-6">
          <button
            type="button"
            onClick={handleReset}
            className="flex items-center gap-2.5 text-left"
          >
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-glacier text-white shadow-sm">
              <Snowflake className="h-5 w-5" />
            </span>
            <div>
              <span className="font-display text-lg font-bold tracking-tight text-navy sm:text-xl">
                Snow Sage
              </span>
              <span className="hidden text-xs text-slate sm:block">
                Winter Wisdom. Powered by AI.
              </span>
            </div>
          </button>

          <div className="flex items-center gap-2 text-xs font-medium text-slate">
            <span className="hidden rounded-full border border-mist bg-ice px-3 py-1 sm:inline-block">
              Amazon Transcribe · Bedrock Nova · Strands
            </span>
          </div>
        </div>
      </header>

      {/* Main 3-State Content */}
      <main>
        {screen === "home" && (
          <UploadHome
            onStartUpload={handleStartUpload}
            onLoadDemo={handleLoadDemo}
            isUploading={isUploading}
            isLoadingDemo={isLoadingDemo}
            uploadProgress={uploadProgress}
            uploadingFilename={uploadingFilename}
            errorMessage={errorMessage}
          />
        )}

        {screen === "processing" && activeJob && (
          <ProcessingTracker
            job={activeJob}
            seenStatuses={seenStatuses}
            onRetry={handleRetryProcessing}
            onReset={handleReset}
          />
        )}

        {screen === "recipe" && activeJob?.recipe && (
          <RecipeView
            jobId={activeJob.job_id}
            recipe={activeJob.recipe}
            videoUrl={activeJob.video_url}
            isDemo={activeJob.is_demo}
            onRefreshPlaybackUrl={handleRefreshPlaybackUrl}
            onBackHome={handleReset}
          />
        )}
      </main>
    </div>
  );
}
