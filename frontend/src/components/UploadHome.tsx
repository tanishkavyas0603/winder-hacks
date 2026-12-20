import { useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  ChefHat,
  FileVideo,
  Film,
  Languages,
  RefreshCw,
  ShieldCheck,
  Snowflake,
  Sparkles,
  UploadCloud,
  UtensilsCrossed,
} from "lucide-react";
import type { UploadLanguageOption } from "../types/recipe";
import { WinterBackdropSnow, WinterPixelLandscape } from "./WinterScene";

interface UploadHomeProps {
  onStartUpload: (file: File, language: UploadLanguageOption) => void;
  onLoadDemo: () => void;
  isUploading: boolean;
  isLoadingDemo: boolean;
  uploadProgress: number;
  uploadingFilename: string | null;
  errorMessage: string | null;
}

const MAX_FILE_SIZE_BYTES = 200 * 1024 * 1024; // 200 MB MVP limit
const ACCEPTED_EXTENSIONS = [".mp4", ".mov", ".webm"];
const ACCEPTED_MIME_TYPES = new Set(["video/mp4", "video/quicktime", "video/webm"]);

function formatFileSize(bytes: number): string {
  if (bytes < 1024 * 1024) {
    return `${(bytes / 1024).toFixed(1)} KB`;
  }
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function UploadHome({
  onStartUpload,
  onLoadDemo,
  isUploading,
  isLoadingDemo,
  uploadProgress,
  uploadingFilename,
  errorMessage,
}: UploadHomeProps) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [hasConsent, setHasConsent] = useState(false);
  const [language, setLanguage] = useState<UploadLanguageOption>("auto");
  const [localError, setLocalError] = useState<string | null>(null);

  useEffect(() => {
    if (!selectedFile) {
      setPreviewUrl(null);
      return;
    }
    const objectUrl = URL.createObjectURL(selectedFile);
    setPreviewUrl(objectUrl);
    return () => {
      URL.revokeObjectURL(objectUrl);
    };
  }, [selectedFile]);

  const validateAndSelect = (file: File | undefined) => {
    if (!file || isUploading) return;

    const lowerName = file.name.toLowerCase();
    const isSupportedExtension = ACCEPTED_EXTENSIONS.some((ext) =>
      lowerName.endsWith(ext)
    );
    const isSupportedMime = !file.type || ACCEPTED_MIME_TYPES.has(file.type);

    if (!isSupportedExtension || !isSupportedMime) {
      setSelectedFile(null);
      setLocalError(
        "Unsupported file format. Please choose an MP4, MOV, or WebM cooking video."
      );
      return;
    }

    if (file.size <= 0) {
      setSelectedFile(null);
      setLocalError("The selected MP4 file is empty.");
      return;
    }

    if (file.size > MAX_FILE_SIZE_BYTES) {
      setSelectedFile(null);
      setLocalError(
        `File is ${formatFileSize(file.size)}, which exceeds the 200 MB upload limit.`
      );
      return;
    }

    setLocalError(null);
    setSelectedFile(file);
  };

  const handleSubmitUpload = () => {
    if (isUploading) return;
    if (!selectedFile) {
      setLocalError("Please select an MP4 cooking video first.");
      return;
    }
    if (!hasConsent) {
      setLocalError(
        "Please confirm video ownership or creator consent before uploading."
      );
      return;
    }
    setLocalError(null);
    onStartUpload(selectedFile, language);
  };

  const clearSelection = () => {
    if (isUploading) return;
    setSelectedFile(null);
    setLocalError(null);
    if (inputRef.current) {
      inputRef.current.value = "";
    }
  };

  const displayError = localError || errorMessage;
  const canSubmit = Boolean(selectedFile && hasConsent && !isUploading);

  return (
    <div className="relative overflow-hidden">
      {/* Winter Sky Hero Banner */}
      <section className="winter-sky-gradient relative border-b border-mist">
        <WinterBackdropSnow />

        <div className="relative mx-auto max-w-5xl px-4 pt-10 pb-4 text-center sm:px-6 lg:pt-14">
          <div className="inline-flex items-center gap-2 rounded-full border border-glacier/25 bg-white/80 px-3.5 py-1 text-xs font-semibold text-navy shadow-sm backdrop-blur-sm">
            <Snowflake className="h-3.5 w-3.5 text-glacier" />
            <span className="font-pixel tracking-wide text-glacier">SNOW SAGE</span>
            <span aria-hidden="true" className="text-slate">·</span>
            <span>Winter Wisdom. Powered by AI.</span>
          </div>

          <h1 className="mt-5 font-display text-4xl font-bold tracking-tight text-navy sm:text-5xl">
            Turn <span className="text-glacier">“thoda sa”</span> into{" "}
            <span className="underline decoration-amber decoration-4 underline-offset-4">
              evidence-grounded
            </span>{" "}
            cooking lessons.
          </h1>

          <p className="mx-auto mt-4 max-w-2xl text-base leading-relaxed text-slate sm:text-lg">
            Upload a consented winter cooking video in Hindi, English, or Hinglish.{" "}
            <strong className="font-semibold text-navy">Snow Sage</strong> pairs
            timestamped speech with pan-level keyframes so you can see what was
            said, what was shown, and what remains unconfirmed.
          </p>
        </div>

        <WinterPixelLandscape />
      </section>

      {/* Main Split Card */}
      <section className="mx-auto max-w-5xl px-4 py-10 sm:px-6 lg:py-12">
        <div className="grid gap-6 lg:grid-cols-12">
          {/* Drag-and-Drop MP4 Uploader */}
          <div className="rounded-2xl border border-mist bg-white p-6 shadow-frosted lg:col-span-7">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="font-display text-xl font-semibold text-navy">
                  Upload Consented Cooking Video
                </h2>
                <p className="text-xs text-slate">
                  MP4, MOV, or WebM · Max 200 MB · Recommended 2–5 min clip · Private S3 storage
                </p>
              </div>
              <span className="rounded-full bg-mist px-2.5 py-1 font-mono text-[11px] font-medium text-glacier">
                MP4 / MOV / WebM
              </span>
            </div>

            <div
              role="button"
              tabIndex={isUploading ? -1 : 0}
              aria-label="Drop MP4 video file or press Enter to choose a file"
              onClick={() => !isUploading && inputRef.current?.click()}
              onKeyDown={(e) => {
                if ((e.key === "Enter" || e.key === " ") && !isUploading) {
                  e.preventDefault();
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
                if (!isUploading) validateAndSelect(e.dataTransfer.files?.[0]);
              }}
              className={`relative flex min-h-[190px] cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed p-6 text-center transition ${
                isDragging
                  ? "border-glacier bg-frost/25"
                  : "border-frost bg-ice/70 hover:border-glacier hover:bg-ice"
              } ${isUploading ? "pointer-events-none opacity-90" : ""}`}
            >
              <input
                ref={inputRef}
                type="file"
                accept="video/mp4,video/quicktime,video/webm,.mp4,.mov,.webm"
                className="hidden"
                disabled={isUploading}
                onChange={(e) => validateAndSelect(e.target.files?.[0])}
              />

              <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-xl bg-mist text-glacier">
                {isUploading ? (
                  <Film className="h-6 w-6 animate-pulse" />
                ) : (
                  <UploadCloud className="h-6 w-6" />
                )}
              </div>

              {isUploading ? (
                <div className="w-full max-w-sm space-y-2.5">
                  <p className="font-display text-base font-semibold text-navy">
                    Uploading to Private S3…
                  </p>
                  <p className="truncate font-mono text-xs text-slate">
                    {uploadingFilename}
                  </p>
                  <div className="h-2.5 w-full overflow-hidden rounded-full bg-mist">
                    <div
                      className="h-full rounded-full bg-glacier transition-all duration-200"
                      style={{ width: `${uploadProgress}%` }}
                    />
                  </div>
                  <p className="font-mono text-xs font-semibold text-glacier">
                    {uploadProgress}% uploaded
                  </p>
                </div>
              ) : (
                <>
                  <p className="font-display text-lg font-semibold text-navy">
                    {selectedFile
                      ? "Drop another video to replace selection"
                      : "Drag and drop your cooking video here"}
                  </p>
                  <p className="mt-1 text-xs text-slate">
                    or click to browse MP4, MOV, or WebM files from your device
                  </p>
                  <span className="mt-4 inline-flex items-center gap-2 rounded-lg bg-navy px-4 py-2 text-xs font-semibold text-white transition hover:bg-glacier">
                    Choose Video File
                  </span>
                </>
              )}
            </div>

            {/* Selected File Preview */}
            {selectedFile && !isUploading && (
              <div className="mt-4 rounded-xl border border-mist bg-ice p-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="flex min-w-0 items-center gap-2.5">
                    <FileVideo className="h-5 w-5 shrink-0 text-glacier" />
                    <div className="min-w-0">
                      <p className="truncate text-sm font-semibold text-navy">
                        {selectedFile.name}
                      </p>
                      <p className="font-mono text-xs text-slate">
                        {formatFileSize(selectedFile.size)} · {selectedFile.type || "video/mp4"}
                      </p>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={clearSelection}
                    className="rounded-lg border border-mist bg-white px-2.5 py-1 text-xs font-medium text-slate transition hover:border-glacier hover:text-navy"
                  >
                    Remove
                  </button>
                </div>

                {previewUrl && (
                  <video
                    src={previewUrl}
                    controls
                    preload="metadata"
                    className="mt-3 aspect-video max-h-48 w-full rounded-lg bg-navy object-contain"
                  />
                )}
              </div>
            )}

            {/* Language Selection & Consent */}
            <div className="mt-4 space-y-3.5">
              <div>
                <label
                  htmlFor="video-language"
                  className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold text-navy"
                >
                  <Languages className="h-3.5 w-3.5 text-glacier" />
                  Spoken Video Language
                </label>
                <select
                  id="video-language"
                  value={language}
                  disabled={isUploading}
                  onChange={(e) =>
                    setLanguage(e.target.value as UploadLanguageOption)
                  }
                  className="w-full rounded-xl border border-mist bg-ice px-3 py-2 text-sm text-navy transition focus:border-glacier disabled:opacity-60"
                >
                  <option value="auto">
                    Auto-detect (Hindi + English / Hinglish)
                  </option>
                  <option value="hi-IN">Hindi (hi-IN)</option>
                  <option value="en-IN">Indian English (en-IN)</option>
                </select>
              </div>

              <label className="flex cursor-pointer items-start gap-2.5 rounded-xl border border-mist bg-ice/70 p-3 text-xs leading-relaxed text-navy">
                <input
                  type="checkbox"
                  checked={hasConsent}
                  disabled={isUploading}
                  onChange={(e) => {
                    setHasConsent(e.target.checked);
                    if (e.target.checked) setLocalError(null);
                  }}
                  className="mt-0.5 h-4 w-4 rounded border-slate text-glacier accent-glacier"
                />
                <span>
                  <span className="inline-flex items-center gap-1 font-semibold">
                    <ShieldCheck className="h-3.5 w-3.5 text-pine" />
                    Consented media confirmation:
                  </span>{" "}
                  I own or have explicit creator permission to upload and analyze
                  this cooking video privately in AWS.
                </span>
              </label>

              {displayError && (
                <div
                  role="alert"
                  className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber bg-amber/15 px-4 py-3 text-xs text-navy"
                >
                  <div className="flex items-start gap-2">
                    <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-navy" />
                    <span>{displayError}</span>
                  </div>
                  {selectedFile && hasConsent && !isUploading && (
                    <button
                      type="button"
                      onClick={handleSubmitUpload}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-navy px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-glacier"
                    >
                      <RefreshCw className="h-3.5 w-3.5" />
                      Retry Upload
                    </button>
                  )}
                </div>
              )}

              <button
                type="button"
                disabled={!canSubmit}
                onClick={handleSubmitUpload}
                className="flex w-full items-center justify-center gap-2 rounded-xl bg-glacier px-5 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-navy disabled:cursor-not-allowed disabled:bg-mist disabled:text-slate"
              >
                <CheckCircle2 className="h-4 w-4" />
                {isUploading ? "Uploading Video…" : "Upload & Analyze Video"}
              </button>
            </div>
          </div>

          {/* Clearly Labeled Sample Demo Card */}
          <aside className="flex flex-col justify-between rounded-2xl border border-mist bg-white p-6 shadow-frosted lg:col-span-5">
            <div>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1.5 rounded-full border border-amber/50 bg-amber/20 px-2.5 py-1 text-xs font-semibold text-navy">
                  <ChefHat className="h-3.5 w-3.5 text-navy" />
                  Sample Demo · Static Data
                </span>
                <span className="font-mono text-xs text-slate">
                  No AWS calls
                </span>
              </div>

              <h2 className="mt-4 font-display text-2xl font-semibold text-navy">
                Explore the Winter Demo
              </h2>
              <p className="mt-2 text-sm leading-relaxed text-slate">
                Preview a static walkthrough of{" "}
                <strong className="font-semibold text-navy">
                  Dadi&apos;s Gajar Ka Halwa
                </strong>{" "}
                with pre-built SVG frames and timeline cues—no AWS credentials or
                cloud calls required.
              </p>

              <ul className="mt-5 space-y-3 text-xs text-navy">
                <li className="flex items-start gap-2.5">
                  <span className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-amber" />
                  <span>
                    <strong>“thoda sa ghee”</strong> → Calibrated to 3 tbsp total
                  </span>
                </li>
                <li className="flex items-start gap-2.5">
                  <span className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-glacier" />
                  <span>
                    <strong>“jab tak doodh sookh na jaye”</strong> → Spatula trail check
                  </span>
                </li>
                <li className="flex items-start gap-2.5">
                  <span className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-pine" />
                  <span>
                    Clickable timestamps, ingredient checklist &amp; visual frames
                  </span>
                </li>
              </ul>
            </div>

            <div className="mt-6 space-y-2.5">
              <button
                type="button"
                disabled={isUploading || isLoadingDemo}
                onClick={onLoadDemo}
                className="flex w-full items-center justify-center gap-2 rounded-xl border border-amber bg-amber px-5 py-3 text-sm font-semibold text-navy shadow-sm transition hover:bg-amber/90 disabled:opacity-50"
              >
                <UtensilsCrossed className="h-4 w-4" />
                {isLoadingDemo
                  ? "Loading Sample Demo…"
                  : "Load Sample Demo (Gajar Ka Halwa)"}
              </button>
              <p className="flex items-center justify-center gap-1.5 text-[11px] text-slate">
                <Sparkles className="h-3 w-3 text-glacier" />
                Explicitly labeled static demo fixture
              </p>
            </div>
          </aside>
        </div>
      </section>
    </div>
  );
}
