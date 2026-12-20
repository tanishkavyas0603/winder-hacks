import { Clock, Eye, Layers, Mic, Play, ShieldAlert } from "lucide-react";
import type {
  CitationItem,
  EvidenceSegment,
  QuantityStatus,
  SourceType,
} from "../types/recipe";

interface EvidenceCardProps {
  citation: CitationItem;
  matchedSegment?: EvidenceSegment;
  onSeek: (timestamp: number) => void;
  onInspectFrame?: (url: string, caption: string) => void;
}

export function formatTimestamp(seconds: number): string {
  const safe = Math.max(0, seconds);
  const mins = Math.floor(safe / 60);
  const secs = Math.floor(safe % 60);
  return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
}

const SOURCE_BADGES: Record<
  SourceType,
  { label: string; icon: typeof Mic; className: string }
> = {
  audio: {
    label: "Audio",
    icon: Mic,
    className: "bg-mist text-glacier border-glacier/25",
  },
  visual: {
    label: "Visual",
    icon: Eye,
    className: "bg-pine/15 text-pine border-pine/30",
  },
  fused: {
    label: "Fused Audio + Visual",
    icon: Layers,
    className: "bg-frost/45 text-navy border-glacier/30",
  },
};

const QUANTITY_BADGES: Record<
  QuantityStatus,
  { label: string; className: string }
> = {
  confirmed: {
    label: "Confirmed qty",
    className: "bg-pine/15 text-pine border-pine/30",
  },
  observed: {
    label: "Observed only",
    className: "bg-amber/20 text-navy border-amber/50",
  },
  unknown: {
    label: "Qty unknown",
    className: "bg-mist text-slate border-slate/25",
  },
};

export function EvidenceCard({
  citation,
  matchedSegment,
  onSeek,
  onInspectFrame,
}: EvidenceCardProps) {
  const sourceType =
    citation.source_type ?? matchedSegment?.source_type ?? "fused";
  const quantityStatus =
    citation.quantity_status ?? matchedSegment?.quantity_status ?? "unknown";
  const transcript = citation.transcript ?? matchedSegment?.transcript ?? null;
  const visualDescription =
    citation.visual_description ?? matchedSegment?.visual_description ?? null;
  const frameUrl =
    citation.frame_url ?? matchedSegment?.frame_urls?.[0] ?? null;

  const sourceMeta = SOURCE_BADGES[sourceType];
  const SourceIcon = sourceMeta.icon;
  const qtyMeta = QUANTITY_BADGES[quantityStatus];

  return (
    <div className="rounded-xl border border-mist bg-ice/80 p-3 text-left transition hover:border-glacier">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="rounded-md bg-white px-2 py-0.5 font-mono text-[11px] font-semibold text-navy border border-mist">
            {citation.segment_id}
          </span>
          <span
            className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-semibold ${sourceMeta.className}`}
          >
            <SourceIcon className="h-3 w-3" />
            {sourceMeta.label}
          </span>
          <span
            className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-semibold ${qtyMeta.className}`}
          >
            {quantityStatus !== "confirmed" && (
              <ShieldAlert className="h-3 w-3" />
            )}
            {qtyMeta.label}
          </span>
        </div>

        <button
          type="button"
          onClick={() => onSeek(citation.start_time)}
          className="inline-flex items-center gap-1 rounded-lg bg-glacier px-2.5 py-1 font-mono text-[11px] font-semibold text-white transition hover:bg-navy"
        >
          <Play className="h-3 w-3" />
          <Clock className="h-3 w-3" />
          {formatTimestamp(citation.start_time)} –{" "}
          {formatTimestamp(citation.end_time)}
        </button>
      </div>

      <div className="mt-2.5 flex flex-col gap-2.5 sm:flex-row">
        {frameUrl && (
          <button
            type="button"
            onClick={() => {
              if (onInspectFrame) {
                onInspectFrame(
                  frameUrl,
                  `${citation.segment_id} (${formatTimestamp(
                    citation.start_time
                  )} – ${formatTimestamp(citation.end_time)}): ${
                    visualDescription || "Supporting frame"
                  }`
                );
              } else {
                onSeek(citation.start_time);
              }
            }}
            className="group relative h-20 w-full shrink-0 overflow-hidden rounded-lg border border-mist bg-navy sm:w-32"
          >
            <img
              src={frameUrl}
              alt={`Evidence frame for ${citation.segment_id}`}
              className="h-full w-full object-cover transition group-hover:scale-105"
            />
          </button>
        )}

        <div className="min-w-0 flex-1 space-y-1.5 text-xs">
          {transcript && (
            <p className="italic text-navy">
              <span className="font-semibold not-italic text-slate">
                Spoken:
              </span>{" "}
              “{transcript}”
            </p>
          )}
          {visualDescription && (
            <p className="text-slate">
              <span className="font-semibold text-pine">Visual:</span>{" "}
              {visualDescription}
            </p>
          )}
          {!transcript && !visualDescription && (
            <p className="text-slate">
              Click timestamp to jump to supporting evidence moment.
            </p>
          )}
        </div>
      </div>
    </div>
  );
}
