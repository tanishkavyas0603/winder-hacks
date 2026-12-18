import {
  AlertTriangle,
  Bot,
  CheckCircle2,
  CloudUpload,
  Database,
  Eye,
  Frame,
  GitMerge,
  Loader2,
  Mic,
  RefreshCw,
  RotateCcw,
} from "lucide-react";
import type { JobStatus, JobStatusResponse } from "../types/recipe";

interface ProcessingTrackerProps {
  job: JobStatusResponse;
  seenStatuses: JobStatus[];
  onRetry: () => void;
  onReset: () => void;
}

interface StageDef {
  id: JobStatus;
  label: string;
  description: string;
  icon: typeof CloudUpload;
  optionalFutureStage?: boolean;
}

const PIPELINE_STAGES: StageDef[] = [
  {
    id: "UPLOADING",
    label: "Uploading",
    description: "Private MP4 upload stored in Amazon S3",
    icon: CloudUpload,
  },
  {
    id: "TRANSCRIBING",
    label: "Transcribing",
    description: "Amazon Transcribe extracting timestamped speech",
    icon: Mic,
  },
  {
    id: "EXTRACTING_FRAMES",
    label: "Extracting frames",
    description: "OpenCV capturing keyframes and motion frames",
    icon: Frame,
  },
  {
    id: "ANALYZING_VISUALS",
    label: "Analyzing visuals",
    description: "Bedrock Nova observing ingredients, actions, and cues",
    icon: Eye,
    optionalFutureStage: true,
  },
  {
    id: "ALIGNING_EVIDENCE",
    label: "Aligning evidence",
    description: "Matching visual events with spoken timestamps",
    icon: GitMerge,
    optionalFutureStage: true,
  },
  {
    id: "INDEXING",
    label: "Indexing evidence",
    description: "Embedding and storing job-scoped Qdrant segments",
    icon: Database,
    optionalFutureStage: true,
  },
  {
    id: "AGENT_SYNTHESIS",
    label: "Recipe synthesis",
    description: "Strands Agent structuring calibrated steps and unknowns",
    icon: Bot,
  },
];

const STATUS_ORDER: Record<JobStatus, number> = {
  UPLOADING: 0,
  TRANSCRIBING: 1,
  EXTRACTING_FRAMES: 2,
  ANALYZING_VISUALS: 3,
  ALIGNING_EVIDENCE: 4,
  INDEXING: 5,
  AGENT_SYNTHESIS: 6,
  COMPLETED: 7,
  READY: 7,
  FAILED: -1,
};

function getFriendlyStatusLabel(status: JobStatus): string {
  switch (status) {
    case "UPLOADING":
      return "Uploading";
    case "TRANSCRIBING":
      return "Transcribing";
    case "EXTRACTING_FRAMES":
      return "Extracting frames";
    case "ANALYZING_VISUALS":
      return "Analyzing visuals";
    case "ALIGNING_EVIDENCE":
      return "Aligning evidence";
    case "INDEXING":
      return "Indexing evidence";
    case "AGENT_SYNTHESIS":
      return "Recipe synthesis";
    case "COMPLETED":
    case "READY":
      return "Ready";
    case "FAILED":
      return "Failed";
  }
}

export function ProcessingTracker({
  job,
  seenStatuses,
  onRetry,
  onReset,
}: ProcessingTrackerProps) {
  const currentIdx = STATUS_ORDER[job.status];
  const isFailed = job.status === "FAILED";
  const isReady = job.status === "COMPLETED" || job.status === "READY";
  const reportedProgress =
    typeof job.progress === "number" ? Math.min(Math.max(job.progress, 0), 100) : 0;

  return (
    <div className="mx-auto max-w-3xl px-4 py-10 sm:px-6">
      <div className="rounded-2xl border border-mist bg-white p-6 shadow-frosted sm:p-8">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <span className="font-mono text-xs uppercase tracking-wider text-slate">
              Job · {job.job_id.slice(0, 8)} · {getFriendlyStatusLabel(job.status)}
            </span>
            <h2 className="mt-1 font-display text-2xl font-bold text-navy">
              {isFailed
                ? "Processing Failed"
                : isReady
                ? "Recipe Ready"
                : "Processing Cooking Video…"}
            </h2>
            <p className="mt-1 text-sm text-slate">{job.filename}</p>
          </div>

          <div className="rounded-xl border border-mist bg-ice px-3.5 py-2 font-mono text-sm font-semibold text-navy">
            {reportedProgress}%
          </div>
        </div>

        {/* Exact Backend-Reported Progress Bar (never simulated) */}
        <div className="mt-5 h-2.5 w-full overflow-hidden rounded-full bg-mist">
          <div
            className={`h-full rounded-full transition-all duration-300 ${
              isFailed ? "bg-amber" : isReady ? "bg-pine" : "bg-glacier"
            }`}
            style={{ width: `${reportedProgress}%` }}
          />
        </div>

        <p className="mt-3 text-xs font-medium text-slate">
          {job.stage_message || "Waiting for backend status update…"}
        </p>

        {/* Backend Stage List */}
        <div className="mt-6 space-y-2.5">
          {PIPELINE_STAGES.map((stage, index) => {
            const Icon = stage.icon;
            const isActive = !isFailed && !isReady && currentIdx === index;
            const wasObserved = seenStatuses.includes(stage.id);
            const isPassed = !isFailed && currentIdx > index;
            // Only mark a stage Done if it's a core backend stage already passed OR was explicitly observed
            const isConfirmedDone =
              isPassed && (!stage.optionalFutureStage || wasObserved);
            const isNotReported =
              isPassed && stage.optionalFutureStage && !wasObserved;

            return (
              <div
                key={stage.id}
                className={`flex items-center gap-3.5 rounded-xl border px-4 py-3 transition ${
                  isActive
                    ? "border-glacier bg-frost/20"
                    : isConfirmedDone
                    ? "border-pine/30 bg-pine/10"
                    : "border-mist bg-ice/60 opacity-75"
                }`}
              >
                <div
                  className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg ${
                    isConfirmedDone
                      ? "bg-pine text-white"
                      : isActive
                      ? "bg-glacier text-white"
                      : "bg-mist text-slate"
                  }`}
                >
                  {isConfirmedDone ? (
                    <CheckCircle2 className="h-4 w-4" />
                  ) : isActive ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <Icon className="h-4 w-4" />
                  )}
                </div>

                <div className="min-w-0 flex-1">
                  <p className="text-sm font-semibold text-navy">{stage.label}</p>
                  <p className="text-xs text-slate">{stage.description}</p>
                </div>

                <span className="font-mono text-[11px] font-medium text-slate">
                  {isConfirmedDone
                    ? "Done"
                    : isActive
                    ? "Active"
                    : isNotReported
                    ? "Integrated"
                    : "Pending"}
                </span>
              </div>
            );
          })}
        </div>

        {isFailed && (
          <div
            role="alert"
            className="mt-6 rounded-xl border border-amber bg-amber/15 p-4"
          >
            <div className="flex items-start gap-2.5 text-sm text-navy">
              <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-navy" />
              <div>
                <p className="font-semibold">Processing Error</p>
                <p className="mt-1 text-xs leading-relaxed text-slate">
                  {job.error_message ||
                    "An unexpected backend error occurred while processing this video."}
                </p>
              </div>
            </div>
            <div className="mt-4 flex flex-wrap gap-2.5">
              <button
                type="button"
                onClick={onRetry}
                className="inline-flex items-center gap-1.5 rounded-lg bg-glacier px-4 py-2 text-xs font-semibold text-white transition hover:bg-navy"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                Retry Processing
              </button>
              <button
                type="button"
                onClick={onReset}
                className="inline-flex items-center gap-1.5 rounded-lg border border-mist bg-white px-4 py-2 text-xs font-semibold text-navy transition hover:border-glacier"
              >
                <RotateCcw className="h-3.5 w-3.5" />
                Choose Another Video
              </button>
            </div>
          </div>
        )}

        {!isFailed && !isReady && (
          <div className="mt-5 flex justify-end">
            <button
              type="button"
              onClick={onReset}
              className="inline-flex items-center gap-1.5 rounded-lg border border-mist bg-ice px-3.5 py-2 text-xs font-medium text-slate transition hover:border-glacier hover:text-navy"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Back to Upload
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
