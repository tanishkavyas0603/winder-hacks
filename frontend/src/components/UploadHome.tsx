import { useRef, useState } from "react";
import {
  ChefHat,
  Film,
  Sparkles,
  UploadCloud,
  UtensilsCrossed,
  AlertCircle,
} from "lucide-react";

interface UploadHomeProps {
  onFileSelected: (file: File) => void;
  onLoadDemo: () => void;
  isUploading: boolean;
  uploadProgress: number;
  uploadingFilename: string | null;
  errorMessage: string | null;
}

const ACCEPTED_EXTENSIONS = [".mp4", ".mov", ".webm"];

export function UploadHome({
  onFileSelected,
  onLoadDemo,
  isUploading,
  uploadProgress,
  uploadingFilename,
  errorMessage,
}: UploadHomeProps) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const [localError, setLocalError] = useState<string | null>(null);

  const validateAndEmit = (file: File | undefined) => {
    if (!file) return;
    const lower = file.name.toLowerCase();
    const valid = ACCEPTED_EXTENSIONS.some((ext) => lower.endsWith(ext));
    if (!valid) {
      setLocalError("Please select an MP4, MOV, or WebM cooking video.");
      return;
    }
    setLocalError(null);
    onFileSelected(file);
  };

  const displayError = localError || errorMessage;

  return (
    <div className="mx-auto max-w-5xl px-4 py-10 sm:px-6 lg:py-14">
      {/* Editorial Hero */}
      <div className="mb-10 text-center">
        <span className="inline-flex items-center gap-2 rounded-full border border-saffron-400/40 bg-saffron-100 px-3.5 py-1 text-xs font-semibold uppercase tracking-wider text-espresso-700">
          <Sparkles className="h-3.5 w-3.5 text-terracotta-500" />
          Hinglish Cooking Intelligence · Amazon Transcribe + Strands Agents
        </span>

        <h1 className="mt-5 font-display text-4xl font-semibold tracking-tight text-espresso-900 sm:text-5xl">
          Turn <span className="italic text-terracotta-500">“thoda sa”</span> into
          exact, beginner-proof recipes.
        </h1>

        <p className="mx-auto mt-4 max-w-2xl text-base leading-relaxed text-espresso-700 sm:text-lg">
          Upload a casual home-cooking video in Hindi, English, or Hinglish.{" "}
          <strong className="font-semibold text-espresso-900">Andaaz Se</strong>{" "}
          pairs spoken cues with pan-level keyframes so you know the exact
          spoonful and exact color to look for.
        </p>
      </div>

      {/* Main Split Card */}
      <div className="grid gap-6 lg:grid-cols-12">
        {/* Drag-and-Drop Video Uploader */}
        <div className="lg:col-span-7">
          <div
            role="button"
            tabIndex={0}
            onClick={() => !isUploading && inputRef.current?.click()}
            onKeyDown={(e) => {
              if ((e.key === "Enter" || e.key === " ") && !isUploading) {
                inputRef.current?.click();
              }
            }}
            onDragOver={(e) => {
              e.preventDefault();
              if (!isUploading) setIsDragging(true);
            }}
            onDragLeave={() => setIsDragging(false)}
            onDrop={(e) => {
              e.preventDefault();
              setIsDragging(false);
              if (!isUploading) validateAndEmit(e.dataTransfer.files?.[0]);
            }}
            className={`kitchen-paper relative flex min-h-[290px] cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed p-8 text-center shadow-editorial transition-all ${
              isDragging
                ? "border-terracotta-500 bg-terracotta-100/40 scale-[1.01]"
                : "border-cream-300 hover:border-terracotta-500/70"
            } ${isUploading ? "pointer-events-none opacity-95" : ""}`}
          >
            <input
              ref={inputRef}
              type="file"
              accept="video/mp4,video/quicktime,video/webm,.mp4,.mov,.webm"
              className="hidden"
              onChange={(e) => validateAndEmit(e.target.files?.[0])}
            />

            <div className="mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-terracotta-100 text-terracotta-500">
              {isUploading ? (
                <Film className="h-7 w-7 animate-pulse" />
              ) : (
                <UploadCloud className="h-7 w-7" />
              )}
            </div>

            {isUploading ? (
              <div className="w-full max-w-sm space-y-3">
                <p className="font-display text-lg font-medium text-espresso-900">
                  Uploading to Amazon S3…
                </p>
                <p className="truncate font-mono text-xs text-espresso-500">
                  {uploadingFilename}
                </p>
                <div className="h-2.5 w-full overflow-hidden rounded-full bg-cream-200">
                  <div
                    className="h-full rounded-full bg-terracotta-500 transition-all duration-200"
                    style={{ width: `${uploadProgress}%` }}
                  />
                </div>
                <p className="font-mono text-xs font-medium text-terracotta-600">
                  {uploadProgress}% uploaded
                </p>
              </div>
            ) : (
              <>
                <p className="font-display text-xl font-medium text-espresso-900">
                  Drop your cooking video here
                </p>
                <p className="mt-1.5 text-sm text-espresso-500">
                  Supports MP4, MOV, or WebM · Direct upload to S3
                </p>
                <span className="mt-5 inline-flex items-center gap-2 rounded-xl bg-espresso-900 px-5 py-2.5 text-sm font-medium text-cream-50 transition hover:bg-terracotta-600">
                  Choose Video File
                </span>
              </>
            )}
          </div>

          {displayError && (
            <div className="mt-3 flex items-start gap-2.5 rounded-xl border border-terracotta-500/30 bg-terracotta-100/70 px-4 py-3 text-sm text-terracotta-600">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{displayError}</span>
            </div>
          )}
        </div>

        {/* Instant Demo Card */}
        <div className="flex flex-col justify-between rounded-2xl border border-cream-300 bg-cream-50 p-7 shadow-editorial lg:col-span-5">
          <div>
            <div className="flex items-center justify-between">
              <span className="inline-flex items-center gap-1.5 rounded-md bg-saffron-100 px-2.5 py-1 text-xs font-semibold text-saffron-500">
                <ChefHat className="h-3.5 w-3.5" />
                Instant Walkthrough
              </span>
              <span className="font-mono text-xs text-espresso-500">6 Steps</span>
            </div>

            <h2 className="mt-4 font-display text-2xl font-semibold text-espresso-900">
              Try without waiting for AWS
            </h2>
            <p className="mt-2 text-sm leading-relaxed text-espresso-700">
              Explore a calibrated recipe built from a classic winter kitchen clip
              where measurements were spoken purely by{" "}
              <span className="italic">andaaz</span>.
            </p>

            <ul className="mt-5 space-y-2.5 text-xs text-espresso-700">
              <li className="flex items-center gap-2">
                <span className="h-1.5 w-1.5 rounded-full bg-terracotta-500" />
                “thoda sa ghee” → Calibrated to 3 tbsp total
              </li>
              <li className="flex items-center gap-2">
                <span className="h-1.5 w-1.5 rounded-full bg-saffron-500" />
                “jab tak doodh sookh na jaye” → Spatula trail check
              </li>
              <li className="flex items-center gap-2">
                <span className="h-1.5 w-1.5 rounded-full bg-cardamom-600" />
                Clickable Hinglish audio quotes & pan frames
              </li>
            </ul>
          </div>

          <button
            type="button"
            disabled={isUploading}
            onClick={onLoadDemo}
            className="mt-6 flex w-full items-center justify-center gap-2 rounded-xl bg-terracotta-500 px-5 py-3.5 text-sm font-semibold text-cream-50 shadow-sm transition hover:bg-terracotta-600 disabled:opacity-50"
          >
            <UtensilsCrossed className="h-4 w-4" />
            Load Demo Recipe (Dadi's Gajar Ka Halwa)
          </button>
        </div>
      </div>
    </div>
  );
}
