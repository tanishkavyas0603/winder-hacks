import { useEffect, useState } from "react";
import { Flame } from "lucide-react";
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
import type { JobStatusResponse } from "./types/recipe";

type AppScreen = "home" | "processing" | "recipe";

export default function App() {
  const [screen, setScreen] = useState<AppScreen>("home");
  const [isUploading, setIsUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [uploadingFilename, setUploadingFilename] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [activeJob, setActiveJob] = useState<JobStatusResponse | null>(null);

  // Poll job status while processing
  useEffect(() => {
    if (screen !== "processing" || !activeJob) return;
    if (activeJob.status === "COMPLETED" || activeJob.status === "FAILED") {
      if (activeJob.status === "COMPLETED" && activeJob.recipe) {
        setScreen("recipe");
      }
      return;
    }

    const interval = window.setInterval(async () => {
      try {
        const updated = await fetchJobStatus(activeJob.job_id);
        setActiveJob(updated);
        if (updated.status === "COMPLETED" && updated.recipe) {
          setScreen("recipe");
        }
      } catch (err) {
        console.error("Failed polling job status:", err);
      }
    }, 3000);

    return () => window.clearInterval(interval);
  }, [screen, activeJob]);

  const handleFileSelected = async (file: File) => {
    setErrorMessage(null);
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
      setScreen("processing");
    } catch (err) {
      const msg =
        err instanceof Error ? err.message : "Failed to upload and start job.";
      setErrorMessage(msg);
    } finally {
      setIsUploading(false);
    }
  };

  const handleLoadDemo = async () => {
    setErrorMessage(null);
    try {
      const demo = await fetchDemoJob();
      setActiveJob(demo);
      setScreen("recipe");
    } catch (err) {
      const msg =
        err instanceof Error
          ? err.message
          : "Could not reach backend API to load demo recipe.";
      setErrorMessage(msg);
    }
  };

  const handleReset = () => {
    setActiveJob(null);
    setErrorMessage(null);
    setUploadProgress(0);
    setUploadingFilename(null);
    setScreen("home");
  };

  return (
    <div className="min-h-screen bg-cream-100 text-espresso-900">
      {/* Editorial Header */}
      <header className="border-b border-cream-300 bg-cream-50/85 backdrop-blur-sm">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-3.5 sm:px-6">
          <button
            type="button"
            onClick={handleReset}
            className="flex items-center gap-2.5 text-left"
          >
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-terracotta-500 text-cream-50 shadow-sm">
              <Flame className="h-5 w-5" />
            </span>
            <div>
              <span className="font-display text-xl font-semibold tracking-tight text-espresso-900">
                Andaaz Se
              </span>
              <span className="hidden text-xs text-espresso-500 sm:block">
                Visual Hinglish Recipe Calibrator
              </span>
            </div>
          </button>

          <div className="flex items-center gap-3 text-xs font-medium text-espresso-700">
            <span className="hidden rounded-full border border-cream-300 bg-cream-100 px-3 py-1 sm:inline-block">
              Amazon Transcribe · Bedrock Strands Agent
            </span>
          </div>
        </div>
      </header>

      {/* Main 3-State Content */}
      <main>
        {screen === "home" && (
          <UploadHome
            onFileSelected={handleFileSelected}
            onLoadDemo={handleLoadDemo}
            isUploading={isUploading}
            uploadProgress={uploadProgress}
            uploadingFilename={uploadingFilename}
            errorMessage={errorMessage}
          />
        )}

        {screen === "processing" && activeJob && (
          <ProcessingTracker job={activeJob} onReset={handleReset} />
        )}

        {screen === "recipe" && activeJob?.recipe && (
          <RecipeView
            recipe={activeJob.recipe}
            videoUrl={activeJob.video_url}
            isDemo={activeJob.is_demo}
            onBackHome={handleReset}
          />
        )}
      </main>
    </div>
  );
}
