import { Clock, FileText, Loader2, RefreshCw } from "lucide-react";
import type { EvidenceSegment } from "../types/recipe";
import { formatTimestamp } from "./EvidenceCard";

interface TranscriptPanelProps {
  segments: EvidenceSegment[];
  currentTime: number;
  isLoading: boolean;
  errorMessage: string | null;
  isDemo: boolean;
  onSeek: (timestamp: number) => void;
  onRetryLoad?: () => void;
}

export function TranscriptPanel({
  segments,
  currentTime,
  isLoading,
  errorMessage,
  isDemo,
  onSeek,
  onRetryLoad,
}: TranscriptPanelProps) {
  return (
    <section
      aria-label="Synchronized transcript"
      className="rounded-2xl border border-mist bg-white p-5 shadow-card"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-mist pb-3">
        <div className="flex items-center gap-2">
          <FileText className="h-4 w-4 text-glacier" />
          <h2 className="font-display text-lg font-semibold text-navy">
            Synchronized Transcript
          </h2>
        </div>
        <div className="flex items-center gap-2">
          {isDemo && (
            <span className="rounded-full bg-amber/20 px-2 py-0.5 text-[10px] font-semibold text-navy">
              Sample Fixture
            </span>
          )}
          <span className="font-mono text-xs text-slate">
            {segments.length} segments
          </span>
        </div>
      </div>

      {isLoading ? (
        <div className="flex items-center justify-center gap-2 py-8 text-xs text-slate">
          <Loader2 className="h-4 w-4 animate-spin text-glacier" />
          Loading timestamped transcript…
        </div>
      ) : errorMessage ? (
        <div className="mt-4 rounded-xl border border-mist bg-ice p-4 text-xs text-slate">
          <p className="font-semibold text-navy">Transcript unavailable</p>
          <p className="mt-1">{errorMessage}</p>
          {onRetryLoad && (
            <button
              type="button"
              onClick={onRetryLoad}
              className="mt-3 inline-flex items-center gap-1.5 rounded-lg border border-mist bg-white px-3 py-1.5 text-xs font-semibold text-navy hover:border-glacier"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Retry
            </button>
          )}
        </div>
      ) : segments.length === 0 ? (
        <div className="mt-4 rounded-xl border border-mist bg-ice p-4 text-xs text-slate">
          No transcript segments were returned for this video. You can still use
          the visual steps and video player above.
        </div>
      ) : (
        <ul className="mt-3 max-h-[360px] space-y-2.5 overflow-y-auto pr-1">
          {segments.map((seg) => {
            const isActive =
              currentTime >= seg.start_time && currentTime <= seg.end_time;
            return (
              <li key={seg.segment_id}>
                <button
                  type="button"
                  onClick={() => onSeek(seg.start_time)}
                  className={`w-full rounded-xl border p-3 text-left transition ${
                    isActive
                      ? "border-glacier bg-frost/25 ring-1 ring-glacier/25"
                      : "border-mist bg-ice/60 hover:border-glacier/50 hover:bg-ice"
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-1 font-mono text-[11px] font-semibold text-glacier">
                      <Clock className="h-3 w-3" />
                      {formatTimestamp(seg.start_time)} –{" "}
                      {formatTimestamp(seg.end_time)}
                    </span>
                    <div className="flex items-center gap-1.5">
                      {seg.language_code && (
                        <span className="rounded bg-white px-1.5 py-0.5 font-mono text-[10px] text-slate border border-mist">
                          {seg.language_code}
                        </span>
                      )}
                      <span className="rounded bg-white px-1.5 py-0.5 font-mono text-[10px] text-slate border border-mist">
                        {seg.source_type}
                      </span>
                    </div>
                  </div>

                  {seg.transcript ? (
                    <p className="mt-1.5 text-xs font-medium leading-relaxed text-navy">
                      “{seg.transcript}”
                    </p>
                  ) : (
                    <p className="mt-1.5 text-xs italic text-slate">
                      (Silent visual segment — no spoken narration)
                    </p>
                  )}

                  {seg.normalized_text &&
                    seg.normalized_text !== seg.transcript && (
                      <p className="mt-1 text-[11px] leading-relaxed text-slate">
                        Normalized: {seg.normalized_text}
                      </p>
                    )}
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
