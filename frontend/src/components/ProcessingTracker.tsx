import {
  AlertTriangle,
  Bot,
  CheckCircle2,
  CloudUpload,
  Frame,
  Loader2,
  Mic,
  RotateCcw,
} from "lucide-react";
import type { JobStatusResponse, JobStatus } from "../types/recipe";

interface ProcessingTrackerProps {
  job: JobStatusResponse;
  onReset: () => void;
}

const PIPELINE_STEPS: {
  id: JobStatus;
  label: string;
  description: string;
  icon: typeof CloudUpload;
}[] = [
  {
    id: "UPLOADING",
    label: "Uploading to S3",
    description: "Video stored securely in Amazon S3",
    icon: CloudUpload,
  },
  {
    id: "TRANSCRIBING",
    label: "Transcribing Hinglish Audio",
    description: "Amazon Transcribe (hi-IN + en-IN) capturing timestamps",
    icon: Mic,
  },
  {
    id: "EXTRACTING_FRAMES",
    label: "Matching Visual Keyframes",
    description: "OpenCV extracting pan shots at speech & action cues",
    icon: Frame,
  },
  {
    id: "AGENT_SYNTHESIS",
    label: "Strands Agent Structuring Recipe",
    description: "Bedrock vision calibrating quantities & checkpoints",
    icon: Bot,
  },
];

const STATUS_ORDER: Record<JobStatus, number> = {
  UPLOADING: 0,
  TRANSCRIBING: 1,
  EXTRACTING_FRAMES: 2,
  AGENT_SYNTHESIS: 3,
  COMPLETED: 4,
  FAILED: -1,
};

export function ProcessingTracker({ job, onReset }: ProcessingTrackerProps) {
  const currentIdx = STATUS_ORDER[job.status];
  const isFailed = job.status === "FAILED";

  return (
    <div className="mx-auto max-w-3xl px-4 py-12 sm:px-6">
      <div className="rounded-2xl border border-cream-300 bg-cream-50 p-7 shadow-editorial sm:p-9">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <span className="font-mono text-xs uppercase tracking-wider text-espresso-500">
              Job · {job.job_id.slice(0, 8)}
            </span>
            <h2 className="mt-1 font-display text-2xl font-semibold text-espresso-900">
              {isFailed ? "Processing Interrupted" : "Decoding Kitchen Wisdom…"}
            </h2>
            <p className="mt-1 text-sm text-espresso-700">{job.filename}</p>
          </div>

          <div className="rounded-xl bg-saffron-100 px-3.5 py-2 font-mono text-sm font-semibold text-espresso-900">
            {job.progress}%
          </div>
        </div>

        {/* Overall Progress Bar */}
        <div className="mt-6 h-2.5 w-full overflow-hidden rounded-full bg-cream-200">
          <div
            className={`h-full rounded-full transition-all duration-500 ${
              isFailed ? "bg-terracotta-600" : "bg-terracotta-500"
            }`}
            style={{ width: `${Math.max(job.progress, 6)}%` }}
          />
        </div>

        <p className="mt-3 text-xs font-medium text-espresso-700">
          {job.stage_message || "Preparing pipeline…"}
        </p>

        {/* 4 Stage Cards */}
        <div className="mt-7 space-y-3">
          {PIPELINE_STEPS.map((step, index) => {
            const Icon = step.icon;
            const isDone = !isFailed && currentIdx > index;
            const isActive = !isFailed && currentIdx === index;

            return (
              <div
                key={step.id}
                className={`flex items-center gap-4 rounded-xl border px-4 py-3.5 transition-all ${
                  isActive
                    ? "border-terracotta-500/60 bg-terracotta-100/50"
                    : isDone
                    ? "border-cardamom-600/30 bg-cardamom-100/60"
                    : "border-cream-300 bg-cream-100/60 opacity-65"
                }`}
              >
                <div
                  className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl ${
                    isDone
                      ? "bg-cardamom-600 text-cream-50"
                      : isActive
                      ? "bg-terracotta-500 text-cream-50"
                      : "bg-cream-200 text-espresso-500"
                  }`}
                >
                  {isDone ? (
                    <CheckCircle2 className="h-5 w-5" />
                  ) : isActive ? (
                    <Loader2 className="h-5 w-5 animate-spin" />
                  ) : (
                    <Icon className="h-5 w-5" />
                  )}
                </div>

                <div className="min-w-0 flex-1">
                  <p className="text-sm font-semibold text-espresso-900">
                    {step.label}
                  </p>
                  <p className="text-xs text-espresso-700">{step.description}</p>
                </div>

                <span className="font-mono text-xs font-medium text-espresso-500">
                  {isDone ? "Done" : isActive ? "Active" : "Pending"}
                </span>
              </div>
            );
          })}
        </div>

        {isFailed && (
          <div className="mt-6 rounded-xl border border-terracotta-500/40 bg-terracotta-100 p-4">
            <div className="flex items-start gap-2.5 text-sm text-terracotta-600">
              <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0" />
              <div>
                <p className="font-semibold">Pipeline Error</p>
                <p className="mt-1 text-xs leading-relaxed">
                  {job.error_message || "An unexpected error occurred."}
                </p>
              </div>
            </div>
            <button
              type="button"
              onClick={onReset}
              className="mt-4 inline-flex items-center gap-2 rounded-lg bg-espresso-900 px-4 py-2 text-xs font-semibold text-cream-50 transition hover:bg-terracotta-600"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Try Another Video or Load Demo
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
