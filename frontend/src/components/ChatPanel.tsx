import { useState } from "react";
import {
  AlertCircle,
  Bot,
  Clock,
  HelpCircle,
  Loader2,
  RefreshCw,
  Send,
  ShieldAlert,
  Sparkles,
  User,
} from "lucide-react";
import { askJobQuestion } from "../api/client";
import { resolveDemoAskFixture } from "../fixtures/demo-evidence";
import type {
  AnswerStatus,
  AskQuestionResponse,
  EvidenceSegment,
} from "../types/recipe";
import { EvidenceCard, formatTimestamp } from "./EvidenceCard";

interface ChatPanelProps {
  jobId: string;
  isDemo: boolean;
  currentTime: number;
  evidenceSegments: EvidenceSegment[];
  onSeek: (timestamp: number) => void;
  onInspectFrame?: (url: string, caption: string) => void;
}

interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  text: string;
  currentTimeUsed?: number;
  response?: AskQuestionResponse;
  isSampleFixture?: boolean;
  error?: string;
  retryQuestion?: string;
  retryTime?: number;
}

const SUGGESTED_QUESTIONS = [
  "How much ghee was added?",
  "What ingredient was added at this moment?",
  "What color should the mixture become?",
  "What did the creator say?",
  "Why is the mixture being stirred?",
  "Was the exact quantity mentioned?",
];

const ANSWER_STATUS_BADGE: Record<
  AnswerStatus,
  { label: string; className: string }
> = {
  answered: {
    label: "Evidence Supported",
    className: "bg-pine/15 text-pine border-pine/30",
  },
  partial: {
    label: "Partial / Estimated",
    className: "bg-amber/20 text-navy border-amber/50",
  },
  unknown: {
    label: "Unknown in Video",
    className: "bg-mist text-slate border-slate/25",
  },
};

function validateQuestionInput(raw: string): string | null {
  const trimmed = raw.trim();
  if (!trimmed) {
    return "Enter a cooking question in Hindi, English, or Hinglish.";
  }
  if (trimmed.length < 2) {
    return "Question is too short. Please ask a complete question.";
  }
  if (trimmed.length > 500) {
    return "Question exceeds the 500-character limit.";
  }
  return null;
}

export function ChatPanel({
  jobId,
  isDemo,
  currentTime,
  evidenceSegments,
  onSeek,
  onInspectFrame,
}: ChatPanelProps) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [includeTimestamp, setIncludeTimestamp] = useState(true);
  const [isSending, setIsSending] = useState(false);
  const [validationError, setValidationError] = useState<string | null>(null);

  const segmentById = new Map<string, EvidenceSegment>();
  for (const seg of evidenceSegments) {
    segmentById.set(seg.segment_id, seg);
  }

  const sendQuestion = async (
    rawQuestion: string,
    explicitTime?: number
  ) => {
    const err = validateQuestionInput(rawQuestion);
    if (err) {
      setValidationError(err);
      return;
    }
    if (isSending) return;

    const cleanQuestion = rawQuestion.trim();
    const timeToSend =
      explicitTime !== undefined
        ? explicitTime
        : includeTimestamp
        ? Number(currentTime.toFixed(1))
        : undefined;

    setValidationError(null);
    setInput("");

    const userMsg: ChatMessage = {
      id: `u-${Date.now()}`,
      role: "user",
      text: cleanQuestion,
      currentTimeUsed: timeToSend,
    };

    setMessages((prev) => [...prev, userMsg]);
    setIsSending(true);

    try {
      if (isDemo) {
        const fixtureResp = resolveDemoAskFixture(cleanQuestion, timeToSend);
        setMessages((prev) => [
          ...prev,
          {
            id: `a-${Date.now()}`,
            role: "assistant",
            text: fixtureResp.answer,
            response: fixtureResp,
            isSampleFixture: true,
          },
        ]);
        return;
      }

      const apiResp = await askJobQuestion(jobId, {
        question: cleanQuestion,
        ...(timeToSend !== undefined ? { current_time: timeToSend } : {}),
      });

      setMessages((prev) => [
        ...prev,
        {
          id: `a-${Date.now()}`,
          role: "assistant",
          text: apiResp.answer,
          response: apiResp,
          isSampleFixture: false,
        },
      ]);
    } catch (apiErr) {
      const msg =
        apiErr instanceof Error
          ? apiErr.message
          : "Unable to get an evidence-grounded answer right now.";
      setMessages((prev) => [
        ...prev,
        {
          id: `err-${Date.now()}`,
          role: "assistant",
          text: msg,
          error: msg,
          retryQuestion: cleanQuestion,
          retryTime: timeToSend,
        },
      ]);
    } finally {
      setIsSending(false);
    }
  };

  return (
    <section
      aria-label="Evidence-grounded AI chat"
      className="flex flex-col rounded-2xl border border-mist bg-white p-5 shadow-frosted"
    >
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-mist pb-3.5">
        <div className="flex items-center gap-2">
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-glacier text-white">
            <Bot className="h-4 w-4" />
          </span>
          <div>
            <h2 className="font-display text-lg font-semibold text-navy">
              Ask Snow Sage
            </h2>
            <p className="text-xs text-slate">
              Answers are grounded in spoken audio &amp; keyframes; unknowns stay marked
            </p>
          </div>
        </div>

        {isDemo && (
          <span className="inline-flex items-center gap-1 rounded-full border border-amber/60 bg-amber/20 px-2.5 py-1 text-[11px] font-semibold text-navy">
            <Sparkles className="h-3 w-3 text-glacier" />
            Sample Demo Fixture
          </span>
        )}
      </div>

      {/* Suggested Questions */}
      <div className="mt-3.5">
        <p className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-slate">
          Try asking (English, Hindi, or Hinglish)
        </p>
        <div className="flex flex-wrap gap-1.5">
          {SUGGESTED_QUESTIONS.map((q) => (
            <button
              key={q}
              type="button"
              disabled={isSending}
              onClick={() => sendQuestion(q)}
              className="rounded-full border border-mist bg-ice px-3 py-1 text-xs font-medium text-navy transition hover:border-glacier hover:bg-frost/25 disabled:opacity-50"
            >
              {q}
            </button>
          ))}
        </div>
      </div>

      {/* Message Thread */}
      <div className="mt-4 max-h-[460px] min-h-[220px] flex-1 space-y-3.5 overflow-y-auto rounded-xl border border-mist bg-ice/50 p-3.5">
        {messages.length === 0 ? (
          <div className="flex h-full min-h-[180px] flex-col items-center justify-center text-center text-xs text-slate">
            <HelpCircle className="mb-2 h-6 w-6 text-glacier/70" />
            <p className="font-semibold text-navy">
              Ask about any step, quantity, or pan color
            </p>
            <p className="mt-1 max-w-md">
              Click any returned citation timestamp to jump directly to the
              supporting video frame.
            </p>
          </div>
        ) : (
          messages.map((m) => {
            if (m.role === "user") {
              return (
                <div key={m.id} className="flex justify-end">
                  <div className="max-w-[85%] rounded-2xl rounded-br-sm bg-glacier px-4 py-2.5 text-sm text-white shadow-sm">
                    <div className="mb-1 flex items-center gap-1.5 text-[10px] text-frost">
                      <User className="h-3 w-3" />
                      <span>You</span>
                      {typeof m.currentTimeUsed === "number" && (
                        <span className="font-mono">
                          · @ {formatTimestamp(m.currentTimeUsed)}
                        </span>
                      )}
                    </div>
                    <p>{m.text}</p>
                  </div>
                </div>
              );
            }

            if (m.error) {
              return (
                <div key={m.id} className="flex justify-start">
                  <div
                    role="alert"
                    className="max-w-[92%] rounded-2xl rounded-bl-sm border border-amber bg-amber/15 p-3.5 text-xs text-navy"
                  >
                    <div className="flex items-start gap-2">
                      <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-navy" />
                      <div>
                        <p className="font-semibold">
                          Could not answer from live API
                        </p>
                        <p className="mt-1 text-slate">{m.error}</p>
                      </div>
                    </div>
                    {m.retryQuestion && (
                      <button
                        type="button"
                        disabled={isSending}
                        onClick={() =>
                          sendQuestion(m.retryQuestion!, m.retryTime)
                        }
                        className="mt-2.5 inline-flex items-center gap-1.5 rounded-lg bg-navy px-3 py-1.5 text-xs font-semibold text-white hover:bg-glacier disabled:opacity-50"
                      >
                        <RefreshCw className="h-3 w-3" />
                        Retry Question
                      </button>
                    )}
                  </div>
                </div>
              );
            }

            const resp = m.response;
            const statusMeta = resp
              ? ANSWER_STATUS_BADGE[resp.status]
              : ANSWER_STATUS_BADGE.answered;

            return (
              <div key={m.id} className="flex justify-start">
                <div className="w-full max-w-[95%] rounded-2xl rounded-bl-sm border border-mist bg-white p-4 shadow-sm">
                  <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-1.5 text-xs font-semibold text-navy">
                      <Bot className="h-3.5 w-3.5 text-glacier" />
                      Snow Sage
                      {m.isSampleFixture && (
                        <span className="rounded bg-amber/20 px-1.5 py-0.5 text-[10px] font-semibold text-navy">
                          Demo Fixture
                        </span>
                      )}
                    </div>

                    <span
                      className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold ${statusMeta.className}`}
                    >
                      {statusMeta.label}
                    </span>
                  </div>

                  <p className="text-sm leading-relaxed text-navy">{m.text}</p>

                  {resp?.needs_clarification && (
                    <div className="mt-2.5 flex items-center gap-2 rounded-lg border border-amber/40 bg-amber/10 px-3 py-2 text-xs text-navy">
                      <ShieldAlert className="h-4 w-4 shrink-0 text-navy" />
                      <span>
                        Exact measurement or detail is unconfirmed in the video
                        evidence.
                      </span>
                    </div>
                  )}

                  {resp && resp.citations.length > 0 && (
                    <div className="mt-3 space-y-2 border-t border-mist pt-3">
                      <p className="text-[11px] font-semibold uppercase tracking-wider text-slate">
                        Supporting Evidence ({resp.citations.length})
                      </p>
                      {resp.citations.map((cit) => (
                        <EvidenceCard
                          key={`${cit.segment_id}-${cit.start_time}`}
                          citation={cit}
                          matchedSegment={segmentById.get(cit.segment_id)}
                          onSeek={onSeek}
                          onInspectFrame={onInspectFrame}
                        />
                      ))}
                    </div>
                  )}
                </div>
              </div>
            );
          })
        )}

        {isSending && (
          <div className="flex items-center gap-2 rounded-xl border border-mist bg-white px-3.5 py-2.5 text-xs text-slate">
            <Loader2 className="h-4 w-4 animate-spin text-glacier" />
            Checking timestamped speech &amp; visual evidence…
          </div>
        )}
      </div>

      {/* Question Input Form */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          sendQuestion(input);
        }}
        className="mt-3.5 space-y-2"
      >
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
          <label className="inline-flex cursor-pointer items-center gap-1.5 text-slate">
            <input
              type="checkbox"
              checked={includeTimestamp}
              onChange={(e) => setIncludeTimestamp(e.target.checked)}
              className="h-3.5 w-3.5 rounded accent-glacier"
            />
            <Clock className="h-3.5 w-3.5 text-glacier" />
            <span>
              Include current video moment (@ {formatTimestamp(currentTime)})
            </span>
          </label>
          <span className="font-mono text-[11px] text-slate">
            {input.trim().length}/500
          </span>
        </div>

        {validationError && (
          <p role="alert" className="text-xs font-medium text-navy">
            {validationError}
          </p>
        )}

        <div className="flex gap-2">
          <input
            type="text"
            value={input}
            disabled={isSending}
            onChange={(e) => {
              setInput(e.target.value);
              if (validationError) setValidationError(null);
            }}
            placeholder="Ask e.g. 'How much ghee?' or 'इसमें घी कितना डाला?'"
            className="min-w-0 flex-1 rounded-xl border border-mist bg-ice px-3.5 py-2.5 text-sm text-navy placeholder:text-slate/70 focus:border-glacier disabled:opacity-60"
          />
          <button
            type="submit"
            disabled={isSending}
            className="inline-flex shrink-0 items-center gap-1.5 rounded-xl bg-glacier px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-navy disabled:opacity-50"
          >
            <Send className="h-4 w-4" />
            Ask
          </button>
        </div>
      </form>
    </section>
  );
}
