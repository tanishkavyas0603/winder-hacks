import { useCallback, useEffect, useRef, useState } from "react";
import {
  ArrowLeft,
  BookOpen,
  Bot,
  Check,
  ChevronDown,
  ChevronUp,
  Clock,
  Eye,
  FileText,
  Lightbulb,
  MessageSquareQuote,
  Pause,
  Play,
  RefreshCw,
  Scale,
  Sparkles,
  X,
} from "lucide-react";
import { fetchJobEvidence } from "../api/client";
import { buildDemoEvidenceSegments } from "../fixtures/demo-evidence";
import type {
  EvidenceSegment,
  RecipeOutput,
  RecipeStep,
} from "../types/recipe";
import { ChatPanel } from "./ChatPanel";
import { formatTimestamp } from "./EvidenceCard";
import { TranscriptPanel } from "./TranscriptPanel";

interface RecipeViewProps {
  jobId: string;
  recipe: RecipeOutput;
  videoUrl?: string | null;
  isDemo: boolean;
  onRefreshPlaybackUrl?: () => Promise<void>;
  onBackHome: () => void;
}

type LeftPanelTab = "transcript" | "ingredients";
type RightPanelTab = "split" | "chat" | "recipe";
type MobileTab = "chat" | "transcript" | "recipe" | "ingredients";

const CONFIDENCE_STYLES: Record<
  "high" | "medium" | "low",
  { label: string; className: string }
> = {
  high: {
    label: "Confirmed",
    className: "bg-pine/15 text-pine border-pine/30",
  },
  medium: {
    label: "Observed",
    className: "bg-amber/20 text-navy border-amber/50",
  },
  low: {
    label: "Unknown / Approx.",
    className: "bg-mist text-slate border-glacier/30",
  },
};

export function RecipeView({
  jobId,
  recipe,
  videoUrl,
  isDemo,
  onRefreshPlaybackUrl,
  onBackHome,
}: RecipeViewProps) {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const [activeStepNum, setActiveStepNum] = useState<number>(
    recipe.steps[0]?.step_number ?? 1
  );
  const [currentTime, setCurrentTime] = useState<number>(
    recipe.steps[0]?.start_time ?? 0
  );
  const [demoPlaying, setDemoPlaying] = useState<boolean>(false);
  const [isRefreshingUrl, setIsRefreshingUrl] = useState<boolean>(false);
  const [videoError, setVideoError] = useState<string | null>(null);
  const [checkedIngredients, setCheckedIngredients] = useState<
    Record<number, boolean>
  >({});
  const [openQuotes, setOpenQuotes] = useState<Record<number, boolean>>(() => {
    const initial: Record<number, boolean> = {};
    recipe.steps.forEach((s) => {
      initial[s.step_number] = true;
    });
    return initial;
  });
  const [lightboxImage, setLightboxImage] = useState<{
    url: string;
    caption: string;
  } | null>(null);

  const [leftTab, setLeftTab] = useState<LeftPanelTab>("transcript");
  const [rightTab, setRightTab] = useState<RightPanelTab>("split");
  const [mobileTab, setMobileTab] = useState<MobileTab>("chat");

  const [evidenceSegments, setEvidenceSegments] = useState<EvidenceSegment[]>(
    () => (isDemo ? buildDemoEvidenceSegments(jobId, recipe) : [])
  );
  const [isLoadingEvidence, setIsLoadingEvidence] = useState<boolean>(false);
  const [evidenceError, setEvidenceError] = useState<string | null>(null);

  const maxTimelineTime =
    recipe.steps[recipe.steps.length - 1]?.end_time ?? 60;

  const loadEvidence = useCallback(async () => {
    if (isDemo) {
      setEvidenceSegments(buildDemoEvidenceSegments(jobId, recipe));
      setEvidenceError(null);
      return;
    }

    setIsLoadingEvidence(true);
    setEvidenceError(null);
    try {
      const resp = await fetchJobEvidence(jobId);
      setEvidenceSegments(resp.segments);
    } catch (err) {
      setEvidenceSegments([]);
      setEvidenceError(
        err instanceof Error
          ? err.message
          : "Synchronized evidence segments are not available yet."
      );
    } finally {
      setIsLoadingEvidence(false);
    }
  }, [isDemo, jobId, recipe]);

  useEffect(() => {
    void loadEvidence();
  }, [loadEvidence]);

  // Demo storyboard timer when no binary video URL is attached
  useEffect(() => {
    if (videoUrl || !demoPlaying) return;
    const timer = window.setInterval(() => {
      setCurrentTime((prev) => {
        const next = prev + 0.5;
        if (next >= maxTimelineTime) {
          setDemoPlaying(false);
          return maxTimelineTime;
        }
        return next;
      });
    }, 500);
    return () => window.clearInterval(timer);
  }, [videoUrl, demoPlaying, maxTimelineTime]);

  // Sync active step highlight with currentTime
  useEffect(() => {
    const match = recipe.steps.find(
      (s) => currentTime >= s.start_time && currentTime <= s.end_time
    );
    if (match) {
      setActiveStepNum(match.step_number);
    }
  }, [currentTime, recipe.steps]);

  // Close lightbox with Escape key
  useEffect(() => {
    if (!lightboxImage) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setLightboxImage(null);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [lightboxImage]);

  const seekToTimestamp = (seconds: number) => {
    const clamped = Math.max(0, seconds);
    setCurrentTime(clamped);

    const match = recipe.steps.find(
      (s) => clamped >= s.start_time && clamped <= s.end_time
    );
    if (match) {
      setActiveStepNum(match.step_number);
    }

    if (videoUrl && videoRef.current) {
      videoRef.current.currentTime = clamped;
      videoRef.current.play().catch(() => {
        // Browser autoplay policy may prevent unmuted play; seek still succeeded
      });
    } else if (!videoUrl) {
      setDemoPlaying(true);
    }
  };

  const jumpToStep = (step: RecipeStep) => {
    setActiveStepNum(step.step_number);
    seekToTimestamp(step.start_time);
  };

  const handleRefreshUrl = async () => {
    if (!onRefreshPlaybackUrl || isRefreshingUrl) return;
    setIsRefreshingUrl(true);
    setVideoError(null);
    try {
      await onRefreshPlaybackUrl();
    } catch (err) {
      setVideoError(
        err instanceof Error
          ? err.message
          : "Could not refresh authorized video playback URL."
      );
    } finally {
      setIsRefreshingUrl(false);
    }
  };

  const toggleQuote = (stepNumber: number) => {
    setOpenQuotes((prev) => ({ ...prev, [stepNumber]: !prev[stepNumber] }));
  };

  const toggleIngredient = (idx: number) => {
    setCheckedIngredients((prev) => ({ ...prev, [idx]: !prev[idx] }));
  };

  const activeStep =
    recipe.steps.find((s) => s.step_number === activeStepNum) ?? recipe.steps[0];

  const renderIngredientsCard = () => (
    <section
      aria-label="Calibrated ingredients"
      className="rounded-2xl border border-mist bg-white p-5 shadow-card"
    >
      <div className="flex items-center justify-between border-b border-mist pb-3">
        <div className="flex items-center gap-2">
          <Scale className="h-4 w-4 text-glacier" />
          <h2 className="font-display text-lg font-semibold text-navy">
            Ingredients &amp; Evidence
          </h2>
        </div>
        <span className="font-mono text-xs text-slate">
          {recipe.ingredients.length} items
        </span>
      </div>

      <ul className="mt-3 divide-y divide-mist">
        {recipe.ingredients.map((item, idx) => {
          const badge = CONFIDENCE_STYLES[item.confidence];
          const checked = !!checkedIngredients[idx];
          return (
            <li key={`${item.name}-${idx}`} className="py-3 first:pt-1 last:pb-1">
              <button
                type="button"
                onClick={() => toggleIngredient(idx)}
                className="flex w-full items-start gap-3 text-left"
              >
                <span
                  className={`mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-md border transition ${
                    checked
                      ? "border-pine bg-pine text-white"
                      : "border-mist bg-ice"
                  }`}
                >
                  {checked && <Check className="h-3.5 w-3.5" />}
                </span>

                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span
                      className={`text-sm font-semibold ${
                        checked ? "text-slate line-through" : "text-navy"
                      }`}
                    >
                      {item.name}
                    </span>
                    <span
                      className={`rounded-full border px-2 py-0.5 text-[11px] font-semibold ${badge.className}`}
                    >
                      {badge.label}
                    </span>
                  </div>

                  <p className="mt-1 text-sm font-semibold text-glacier">
                    {item.calibrated_quantity}
                  </p>
                  <p className="mt-0.5 text-xs italic text-slate">
                    Spoken: “{item.spoken_estimate}”
                  </p>
                </div>
              </button>
            </li>
          );
        })}
      </ul>
    </section>
  );

  const renderRecipeSteps = () => (
    <section aria-label="Structured recipe steps" className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="font-display text-xl font-bold text-navy sm:text-2xl">
          Step-by-Step Cooking Guide
        </h2>
        <span className="text-xs text-slate">
          Click any step or quote to jump video
        </span>
      </div>

      {recipe.steps.map((step) => {
        const isActive = step.step_number === activeStepNum;
        const quoteOpen = !!openQuotes[step.step_number];

        return (
          <article
            key={step.step_number}
            onClick={() => jumpToStep(step)}
            className={`cursor-pointer rounded-2xl border p-5 transition sm:p-6 ${
              isActive
                ? "border-glacier bg-white shadow-frosted ring-1 ring-glacier/25"
                : "border-mist bg-white/95 shadow-card hover:border-glacier/50"
            }`}
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2.5">
                <span
                  className={`flex h-8 w-8 items-center justify-center rounded-xl font-mono text-sm font-bold ${
                    isActive ? "bg-glacier text-white" : "bg-mist text-navy"
                  }`}
                >
                  {step.step_number}
                </span>
                <span className="inline-flex items-center gap-1.5 rounded-lg bg-ice px-2.5 py-1 font-mono text-xs font-medium text-navy">
                  <Clock className="h-3.5 w-3.5 text-glacier" />
                  {formatTimestamp(step.start_time)} –{" "}
                  {formatTimestamp(step.end_time)}
                </span>
              </div>

              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation();
                  toggleQuote(step.step_number);
                }}
                className="inline-flex items-center gap-1.5 rounded-full border border-amber/60 bg-amber/15 px-3 py-1 text-xs font-semibold text-navy transition hover:bg-amber/25"
              >
                <MessageSquareQuote className="h-3.5 w-3.5 text-navy" />
                Spoken Audio
                {quoteOpen ? (
                  <ChevronUp className="h-3.5 w-3.5" />
                ) : (
                  <ChevronDown className="h-3.5 w-3.5" />
                )}
              </button>
            </div>

            {quoteOpen && (
              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation();
                  jumpToStep(step);
                }}
                className="mt-3 flex w-full items-start gap-2 rounded-xl border border-amber/40 bg-amber/10 px-3.5 py-2.5 text-left text-xs italic text-navy transition hover:bg-amber/20"
              >
                <Play className="mt-0.5 h-3.5 w-3.5 shrink-0 text-glacier" />
                <span>“{step.original_hinglish_quote}”</span>
              </button>
            )}

            <p className="mt-4 text-base font-medium leading-relaxed text-navy">
              {step.clear_english_instruction}
            </p>

            <div className="mt-4 grid gap-4 sm:grid-cols-12">
              <div
                className={`rounded-xl border border-pine/25 bg-pine/10 p-3.5 ${
                  step.keyframe_url ? "sm:col-span-7" : "sm:col-span-12"
                }`}
              >
                <div className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-pine">
                  <Eye className="h-3.5 w-3.5" />
                  Visual Check
                </div>
                <p className="mt-1.5 text-xs leading-relaxed text-navy sm:text-sm">
                  {step.visual_checkpoint_description}
                </p>
              </div>

              {step.keyframe_url && (
                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation();
                    setLightboxImage({
                      url: step.keyframe_url,
                      caption: `Step ${step.step_number} (${formatTimestamp(
                        step.start_time
                      )}): ${step.visual_checkpoint_description}`,
                    });
                  }}
                  className="group relative overflow-hidden rounded-xl border border-mist bg-navy sm:col-span-5"
                >
                  <img
                    src={step.keyframe_url}
                    alt={`Step ${step.step_number} keyframe`}
                    className="h-32 w-full object-cover transition duration-300 group-hover:scale-105"
                  />
                  <span className="absolute bottom-1.5 right-1.5 rounded bg-navy/85 px-2 py-0.5 font-mono text-[10px] text-ice">
                    Inspect frame
                  </span>
                </button>
              )}
            </div>

            {step.pro_tip && (
              <div className="mt-3.5 flex items-start gap-2 rounded-xl bg-ice px-3.5 py-2.5 text-xs text-slate">
                <Lightbulb className="mt-0.5 h-4 w-4 shrink-0 text-amber" />
                <span>
                  <strong className="font-semibold text-navy">Tip:</strong>{" "}
                  {step.pro_tip}
                </span>
              </div>
            )}
          </article>
        );
      })}
    </section>
  );

  const renderVideoPlayer = () => (
    <div className="overflow-hidden rounded-2xl border border-mist bg-navy shadow-frosted">
      {videoUrl ? (
        <video
          ref={videoRef}
          src={videoUrl}
          controls
          onTimeUpdate={(e) => setCurrentTime(e.currentTarget.currentTime)}
          onError={() => {
            setVideoError(
              "Authorized playback link may have expired. Refresh the link to resume."
            );
          }}
          className="aspect-video w-full bg-black object-contain"
        />
      ) : (
        <div className="relative aspect-video w-full bg-navy">
          {activeStep?.keyframe_url ? (
            <img
              src={activeStep.keyframe_url}
              alt={`Step ${activeStep.step_number} visual frame`}
              className="h-full w-full object-cover"
            />
          ) : null}
          <div className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-navy/95 via-navy/60 to-transparent p-4">
            <div className="flex items-center justify-between gap-3">
              <button
                type="button"
                onClick={() => setDemoPlaying((p) => !p)}
                className="inline-flex items-center gap-1.5 rounded-lg bg-amber px-3 py-1.5 text-xs font-semibold text-navy transition hover:bg-amber/90"
              >
                {demoPlaying ? (
                  <>
                    <Pause className="h-3.5 w-3.5" /> Pause Preview
                  </>
                ) : (
                  <>
                    <Play className="h-3.5 w-3.5" /> Play Timeline
                  </>
                )}
              </button>
              <span className="font-mono text-xs text-ice">
                {formatTimestamp(currentTime)} /{" "}
                {formatTimestamp(maxTimelineTime)}
              </span>
            </div>
          </div>
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-2 bg-navy px-4 py-2.5 text-xs text-mist">
        <span className="truncate font-medium">
          Active: Step {activeStepNum}
        </span>
        <div className="flex items-center gap-3">
          {!isDemo && onRefreshPlaybackUrl && (
            <button
              type="button"
              disabled={isRefreshingUrl}
              onClick={handleRefreshUrl}
              className="inline-flex items-center gap-1 text-[11px] font-medium text-frost hover:text-white disabled:opacity-50"
            >
              <RefreshCw
                className={`h-3 w-3 ${isRefreshingUrl ? "animate-spin" : ""}`}
              />
              Refresh URL
            </button>
          )}
          <span className="font-mono text-amber">
            @ {formatTimestamp(currentTime)}
          </span>
        </div>
      </div>

      {videoError && (
        <div className="flex items-center justify-between gap-2 border-t border-slate/30 bg-amber/20 px-4 py-2 text-xs text-ice">
          <span>{videoError}</span>
          {onRefreshPlaybackUrl && (
            <button
              type="button"
              onClick={handleRefreshUrl}
              className="rounded bg-amber px-2.5 py-1 text-[11px] font-semibold text-navy"
            >
              Refresh
            </button>
          )}
        </div>
      )}
    </div>
  );

  return (
    <div className="mx-auto max-w-7xl px-4 py-7 sm:px-6 lg:py-9">
      {/* Top Bar */}
      <div className="mb-5 flex flex-wrap items-center justify-between gap-4">
        <button
          type="button"
          onClick={onBackHome}
          className="inline-flex items-center gap-2 rounded-xl border border-mist bg-white px-3.5 py-2 text-xs font-semibold text-navy shadow-sm transition hover:border-glacier hover:text-glacier"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Upload
        </button>

        {isDemo && (
          <span className="inline-flex items-center gap-1.5 rounded-full border border-amber/60 bg-amber/20 px-3 py-1 text-xs font-semibold text-navy">
            <Sparkles className="h-3.5 w-3.5 text-glacier" />
            Sample Demo Mode · Static Fixture (Not Live AWS)
          </span>
        )}
      </div>

      {/* Recipe Title Header */}
      <header className="mb-6 border-b border-mist pb-5">
        <h1 className="font-display text-3xl font-bold tracking-tight text-navy sm:text-4xl">
          {recipe.title}
        </h1>
        <p className="mt-2 max-w-3xl text-sm leading-relaxed text-slate sm:text-base">
          {recipe.prep_summary}
        </p>
      </header>

      {/* Mobile View (Video pinned above stacked tabs) */}
      <div className="space-y-5 lg:hidden">
        {renderVideoPlayer()}

        <div
          role="tablist"
          aria-label="Workspace panels"
          className="grid grid-cols-4 gap-1 rounded-xl border border-mist bg-white p-1"
        >
          {(
            [
              { id: "chat", label: "AI Chat", icon: Bot },
              { id: "transcript", label: "Transcript", icon: FileText },
              { id: "recipe", label: "Steps", icon: BookOpen },
              { id: "ingredients", label: "Items", icon: Scale },
            ] as const
          ).map((tab) => {
            const Icon = tab.icon;
            const active = mobileTab === tab.id;
            return (
              <button
                key={tab.id}
                role="tab"
                aria-selected={active}
                type="button"
                onClick={() => setMobileTab(tab.id)}
                className={`flex items-center justify-center gap-1 rounded-lg px-2 py-2 text-xs font-semibold transition ${
                  active
                    ? "bg-glacier text-white"
                    : "text-slate hover:bg-ice hover:text-navy"
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                <span>{tab.label}</span>
              </button>
            );
          })}
        </div>

        {mobileTab === "chat" && (
          <ChatPanel
            jobId={jobId}
            isDemo={isDemo}
            currentTime={currentTime}
            evidenceSegments={evidenceSegments}
            onSeek={seekToTimestamp}
            onInspectFrame={(url, caption) =>
              setLightboxImage({ url, caption })
            }
          />
        )}
        {mobileTab === "transcript" && (
          <TranscriptPanel
            segments={evidenceSegments}
            currentTime={currentTime}
            isLoading={isLoadingEvidence}
            errorMessage={evidenceError}
            isDemo={isDemo}
            onSeek={seekToTimestamp}
            onRetryLoad={loadEvidence}
          />
        )}
        {mobileTab === "recipe" && renderRecipeSteps()}
        {mobileTab === "ingredients" && renderIngredientsCard()}
      </div>

      {/* Desktop Split Workspace: Video + Transcript/Ingredients (left) & Chat/Recipe (right) */}
      <div className="hidden gap-7 lg:grid lg:grid-cols-12">
        <aside className="space-y-5 lg:col-span-5">
          <div className="space-y-5 lg:sticky lg:top-20">
            {renderVideoPlayer()}

            <div className="grid grid-cols-2 gap-1 rounded-xl border border-mist bg-white p-1">
              <button
                type="button"
                onClick={() => setLeftTab("transcript")}
                className={`inline-flex items-center justify-center gap-1.5 rounded-lg px-3 py-2 text-xs font-semibold transition ${
                  leftTab === "transcript"
                    ? "bg-glacier text-white"
                    : "text-slate hover:bg-ice hover:text-navy"
                }`}
              >
                <FileText className="h-3.5 w-3.5" />
                Transcript ({evidenceSegments.length})
              </button>
              <button
                type="button"
                onClick={() => setLeftTab("ingredients")}
                className={`inline-flex items-center justify-center gap-1.5 rounded-lg px-3 py-2 text-xs font-semibold transition ${
                  leftTab === "ingredients"
                    ? "bg-glacier text-white"
                    : "text-slate hover:bg-ice hover:text-navy"
                }`}
              >
                <Scale className="h-3.5 w-3.5" />
                Ingredients ({recipe.ingredients.length})
              </button>
            </div>

            {leftTab === "transcript" ? (
              <TranscriptPanel
                segments={evidenceSegments}
                currentTime={currentTime}
                isLoading={isLoadingEvidence}
                errorMessage={evidenceError}
                isDemo={isDemo}
                onSeek={seekToTimestamp}
                onRetryLoad={loadEvidence}
              />
            ) : (
              renderIngredientsCard()
            )}
          </div>
        </aside>

        <div className="space-y-5 lg:col-span-7">
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-mist bg-white p-1.5">
            <div className="grid flex-1 grid-cols-3 gap-1">
              {(
                [
                  { id: "split", label: "Chat + Recipe", icon: Sparkles },
                  { id: "chat", label: "AI Chat Only", icon: Bot },
                  { id: "recipe", label: "Recipe Only", icon: BookOpen },
                ] as const
              ).map((tab) => {
                const Icon = tab.icon;
                const active = rightTab === tab.id;
                return (
                  <button
                    key={tab.id}
                    type="button"
                    onClick={() => setRightTab(tab.id)}
                    className={`inline-flex items-center justify-center gap-1.5 rounded-lg px-3 py-2 text-xs font-semibold transition ${
                      active
                        ? "bg-navy text-white"
                        : "text-slate hover:bg-ice hover:text-navy"
                    }`}
                  >
                    <Icon className="h-3.5 w-3.5" />
                    {tab.label}
                  </button>
                );
              })}
            </div>
          </div>

          {(rightTab === "split" || rightTab === "chat") && (
            <ChatPanel
              jobId={jobId}
              isDemo={isDemo}
              currentTime={currentTime}
              evidenceSegments={evidenceSegments}
              onSeek={seekToTimestamp}
              onInspectFrame={(url, caption) =>
                setLightboxImage({ url, caption })
              }
            />
          )}

          {(rightTab === "split" || rightTab === "recipe") &&
            renderRecipeSteps()}
        </div>
      </div>

      {/* Keyframe Lightbox */}
      {lightboxImage && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Keyframe visual inspection"
          onClick={() => setLightboxImage(null)}
          className="fixed inset-0 z-50 flex items-center justify-center bg-navy/80 p-4 backdrop-blur-sm"
        >
          <div
            onClick={(e) => e.stopPropagation()}
            className="relative max-w-3xl overflow-hidden rounded-2xl border border-mist bg-white shadow-2xl"
          >
            <button
              type="button"
              aria-label="Close frame preview"
              onClick={() => setLightboxImage(null)}
              className="absolute right-3 top-3 rounded-full bg-navy/80 p-1.5 text-white hover:bg-navy"
            >
              <X className="h-4 w-4" />
            </button>
            <img
              src={lightboxImage.url}
              alt={lightboxImage.caption}
              className="max-h-[70vh] w-full bg-navy object-contain"
            />
            <p className="p-4 text-sm text-navy">{lightboxImage.caption}</p>
          </div>
        </div>
      )}
    </div>
  );
}
