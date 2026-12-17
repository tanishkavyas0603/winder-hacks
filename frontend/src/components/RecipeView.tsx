import { useEffect, useRef, useState } from "react";
import {
  ArrowLeft,
  Check,
  ChevronDown,
  ChevronUp,
  Clock,
  Eye,
  Lightbulb,
  MessageSquareQuote,
  Pause,
  Play,
  Scale,
  Sparkles,
  X,
} from "lucide-react";
import type { RecipeOutput, RecipeStep } from "../types/recipe";

interface RecipeViewProps {
  recipe: RecipeOutput;
  videoUrl?: string | null;
  isDemo: boolean;
  onBackHome: () => void;
}

function formatTimestamp(seconds: number): string {
  const mins = Math.floor(seconds / 60);
  const secs = Math.floor(seconds % 60);
  return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
}

const CONFIDENCE_STYLES: Record<
  "high" | "medium" | "low",
  { label: string; className: string }
> = {
  high: {
    label: "Exact",
    className: "bg-cardamom-100 text-cardamom-600 border-cardamom-600/20",
  },
  medium: {
    label: "Calibrated",
    className: "bg-saffron-100 text-saffron-500 border-saffron-400/30",
  },
  low: {
    label: "Approx.",
    className: "bg-terracotta-100 text-terracotta-600 border-terracotta-500/30",
  },
};

export function RecipeView({
  recipe,
  videoUrl,
  isDemo,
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
  const [checkedIngredients, setCheckedIngredients] = useState<Record<number, boolean>>({});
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

  const maxTimelineTime =
    recipe.steps[recipe.steps.length - 1]?.end_time ?? 60;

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

  const jumpToStep = (step: RecipeStep) => {
    setActiveStepNum(step.step_number);
    setCurrentTime(step.start_time);

    if (videoUrl && videoRef.current) {
      videoRef.current.currentTime = step.start_time;
      videoRef.current.play().catch(() => {
        // Browser autoplay policy may prevent unmuted play; seek still succeeded
      });
    } else if (!videoUrl) {
      setDemoPlaying(true);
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

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:py-10">
      {/* Top Bar */}
      <div className="mb-6 flex flex-wrap items-center justify-between gap-4">
        <button
          type="button"
          onClick={onBackHome}
          className="inline-flex items-center gap-2 rounded-xl border border-cream-300 bg-cream-50 px-3.5 py-2 text-xs font-semibold text-espresso-700 transition hover:border-terracotta-500 hover:text-espresso-900"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Upload
        </button>

        {isDemo && (
          <span className="inline-flex items-center gap-1.5 rounded-full bg-saffron-100 px-3 py-1 text-xs font-semibold text-espresso-700">
            <Sparkles className="h-3.5 w-3.5 text-terracotta-500" />
            Demo Recipe Mode · Interactive Timeline
          </span>
        )}
      </div>

      {/* Editorial Recipe Title Header */}
      <header className="mb-8 border-b border-cream-300 pb-6">
        <h1 className="font-display text-3xl font-semibold tracking-tight text-espresso-900 sm:text-4xl">
          {recipe.title}
        </h1>
        <p className="mt-2.5 max-w-3xl text-sm leading-relaxed text-espresso-700 sm:text-base">
          {recipe.prep_summary}
        </p>
      </header>

      {/* Main 2-Column Layout */}
      <div className="grid gap-8 lg:grid-cols-12">
        {/* Left Sticky Column: Video Player + Calibrated Ingredients */}
        <aside className="space-y-6 lg:col-span-5">
          <div className="lg:sticky lg:top-6 space-y-6">
            {/* Sticky Video / Storyboard Player */}
            <div className="overflow-hidden rounded-2xl border border-cream-300 bg-espresso-900 shadow-editorial">
              {videoUrl ? (
                <video
                  ref={videoRef}
                  src={videoUrl}
                  controls
                  onTimeUpdate={(e) => setCurrentTime(e.currentTarget.currentTime)}
                  className="aspect-video w-full bg-black object-contain"
                />
              ) : (
                <div className="relative aspect-video w-full bg-espresso-900">
                  {activeStep?.keyframe_url ? (
                    <img
                      src={activeStep.keyframe_url}
                      alt={`Step ${activeStep.step_number}`}
                      className="h-full w-full object-cover"
                    />
                  ) : null}
                  <div className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/85 via-black/40 to-transparent p-4">
                    <div className="flex items-center justify-between gap-3">
                      <button
                        type="button"
                        onClick={() => setDemoPlaying((p) => !p)}
                        className="inline-flex items-center gap-1.5 rounded-lg bg-terracotta-500 px-3 py-1.5 text-xs font-semibold text-cream-50 hover:bg-terracotta-600"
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
                      <span className="font-mono text-xs text-cream-100">
                        {formatTimestamp(currentTime)} /{" "}
                        {formatTimestamp(maxTimelineTime)}
                      </span>
                    </div>
                  </div>
                </div>
              )}

              <div className="flex items-center justify-between bg-espresso-900 px-4 py-2.5 text-xs text-cream-200">
                <span className="truncate font-medium">
                  Active: Step {activeStepNum}
                </span>
                <span className="font-mono text-saffron-400">
                  @ {formatTimestamp(currentTime)}
                </span>
              </div>
            </div>

            {/* Calibrated Ingredients Card */}
            <section className="rounded-2xl border border-cream-300 bg-cream-50 p-5 shadow-editorial">
              <div className="flex items-center justify-between border-b border-cream-200 pb-3">
                <div className="flex items-center gap-2">
                  <Scale className="h-4 w-4 text-terracotta-500" />
                  <h2 className="font-display text-lg font-semibold text-espresso-900">
                    Calibrated Ingredients
                  </h2>
                </div>
                <span className="font-mono text-xs text-espresso-500">
                  {recipe.ingredients.length} items
                </span>
              </div>

              <ul className="mt-3 divide-y divide-cream-200">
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
                              ? "border-cardamom-600 bg-cardamom-600 text-cream-50"
                              : "border-cream-300 bg-white"
                          }`}
                        >
                          {checked && <Check className="h-3.5 w-3.5" />}
                        </span>

                        <div className="min-w-0 flex-1">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span
                              className={`text-sm font-semibold ${
                                checked
                                  ? "text-espresso-500 line-through"
                                  : "text-espresso-900"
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

                          <p className="mt-1 text-sm font-semibold text-terracotta-600">
                            {item.calibrated_quantity}
                          </p>
                          <p className="mt-0.5 text-xs italic text-espresso-500">
                            Spoken: “{item.spoken_estimate}”
                          </p>
                        </div>
                      </button>
                    </li>
                  );
                })}
              </ul>
            </section>
          </div>
        </aside>

        {/* Right Column: Step-by-Step Cards */}
        <section className="space-y-5 lg:col-span-7">
          <div className="flex items-center justify-between">
            <h2 className="font-display text-2xl font-semibold text-espresso-900">
              Step-by-Step Cooking Guide
            </h2>
            <span className="text-xs text-espresso-500">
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
                className={`cursor-pointer rounded-2xl border p-5 transition-all sm:p-6 ${
                  isActive
                    ? "border-terracotta-500 bg-cream-50 shadow-editorial ring-1 ring-terracotta-500/25"
                    : "border-cream-300 bg-cream-50/90 hover:border-terracotta-500/50"
                }`}
              >
                {/* Step Header */}
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2.5">
                    <span
                      className={`flex h-8 w-8 items-center justify-center rounded-xl font-mono text-sm font-bold ${
                        isActive
                          ? "bg-terracotta-500 text-cream-50"
                          : "bg-cream-200 text-espresso-900"
                      }`}
                    >
                      {step.step_number}
                    </span>
                    <span className="inline-flex items-center gap-1.5 rounded-lg bg-cream-200/80 px-2.5 py-1 font-mono text-xs font-medium text-espresso-700">
                      <Clock className="h-3.5 w-3.5 text-terracotta-500" />
                      {formatTimestamp(step.start_time)} –{" "}
                      {formatTimestamp(step.end_time)}
                    </span>
                  </div>

                  {/* Toggleable Hinglish Quote Badge */}
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      toggleQuote(step.step_number);
                    }}
                    className="inline-flex items-center gap-1.5 rounded-full border border-saffron-400/40 bg-saffron-100 px-3 py-1 text-xs font-semibold text-espresso-700 transition hover:bg-saffron-400/20"
                  >
                    <MessageSquareQuote className="h-3.5 w-3.5 text-saffron-500" />
                    Hinglish Audio
                    {quoteOpen ? (
                      <ChevronUp className="h-3.5 w-3.5" />
                    ) : (
                      <ChevronDown className="h-3.5 w-3.5" />
                    )}
                  </button>
                </div>

                {/* Expandable Hinglish Quote (clicking jumps to timestamp) */}
                {quoteOpen && (
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      jumpToStep(step);
                    }}
                    className="mt-3 flex w-full items-start gap-2 rounded-xl border border-saffron-400/30 bg-saffron-100/60 px-3.5 py-2.5 text-left text-xs italic text-espresso-700 transition hover:bg-saffron-100"
                  >
                    <Play className="mt-0.5 h-3.5 w-3.5 shrink-0 text-terracotta-500" />
                    <span>“{step.original_hinglish_quote}”</span>
                  </button>
                )}

                {/* Clear English Instruction */}
                <p className="mt-4 text-base font-medium leading-relaxed text-espresso-900">
                  {step.clear_english_instruction}
                </p>

                {/* Visual Check Callout + Keyframe Thumbnail */}
                <div className="mt-4 grid gap-4 sm:grid-cols-12">
                  <div
                    className={`rounded-xl border border-cardamom-600/25 bg-cardamom-100/55 p-3.5 ${
                      step.keyframe_url ? "sm:col-span-7" : "sm:col-span-12"
                    }`}
                  >
                    <div className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-cardamom-600">
                      <Eye className="h-3.5 w-3.5" />
                      Visual Check
                    </div>
                    <p className="mt-1.5 text-xs leading-relaxed text-espresso-900 sm:text-sm">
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
                      className="group relative overflow-hidden rounded-xl border border-cream-300 bg-espresso-900 sm:col-span-5"
                    >
                      <img
                        src={step.keyframe_url}
                        alt={`Step ${step.step_number} keyframe`}
                        className="h-32 w-full object-cover transition duration-300 group-hover:scale-105"
                      />
                      <span className="absolute bottom-1.5 right-1.5 rounded bg-black/70 px-2 py-0.5 font-mono text-[10px] text-cream-100">
                        Inspect frame
                      </span>
                    </button>
                  )}
                </div>

                {/* Pro Tip */}
                {step.pro_tip && (
                  <div className="mt-3.5 flex items-start gap-2 rounded-xl bg-cream-200/60 px-3.5 py-2.5 text-xs text-espresso-700">
                    <Lightbulb className="mt-0.5 h-4 w-4 shrink-0 text-saffron-500" />
                    <span>
                      <strong className="font-semibold text-espresso-900">
                        Tip:
                      </strong>{" "}
                      {step.pro_tip}
                    </span>
                  </div>
                )}
              </article>
            );
          })}
        </section>
      </div>

      {/* Keyframe Lightbox */}
      {lightboxImage && (
        <div
          role="dialog"
          aria-modal="true"
          onClick={() => setLightboxImage(null)}
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-4"
        >
          <div
            onClick={(e) => e.stopPropagation()}
            className="relative max-w-3xl overflow-hidden rounded-2xl bg-cream-50 shadow-2xl"
          >
            <button
              type="button"
              onClick={() => setLightboxImage(null)}
              className="absolute right-3 top-3 rounded-full bg-black/70 p-1.5 text-white hover:bg-black"
            >
              <X className="h-4 w-4" />
            </button>
            <img
              src={lightboxImage.url}
              alt={lightboxImage.caption}
              className="max-h-[70vh] w-full object-contain bg-espresso-900"
            />
            <p className="p-4 text-sm text-espresso-900">{lightboxImage.caption}</p>
          </div>
        </div>
      )}
    </div>
  );
}
