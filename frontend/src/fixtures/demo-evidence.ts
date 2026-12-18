import type {
  AskQuestionResponse,
  EvidenceSegment,
  RecipeOutput,
} from "../types/recipe";
import askFixtures from "./ask-response.json";

export function buildDemoEvidenceSegments(
  jobId: string,
  recipe: RecipeOutput
): EvidenceSegment[] {
  return recipe.steps.map((step) => ({
    segment_id: `seg-${String(step.step_number).padStart(2, "0")}`,
    job_id: jobId,
    start_time: step.start_time,
    end_time: step.end_time,
    transcript: step.original_hinglish_quote,
    normalized_text: step.clear_english_instruction,
    visual_description: step.visual_checkpoint_description,
    action: `step_${step.step_number}`,
    ingredient: null,
    frame_keys: [],
    frame_urls: step.keyframe_url ? [step.keyframe_url] : [],
    source_type: "fused",
    quantity_status:
      step.step_number === 1 || step.step_number === 4 ? "observed" : "confirmed",
    alignment_score: 0.92,
    evidence_version: 1,
  }));
}

export function resolveDemoAskFixture(
  question: string,
  currentTime?: number
): AskQuestionResponse {
  const lowered = question.trim().toLowerCase();

  if (
    lowered.includes("temperature") ||
    lowered.includes("calorie") ||
    lowered.includes("calories") ||
    lowered.includes("salt") ||
    lowered.includes("namak") ||
    lowered.includes("degree")
  ) {
    return askFixtures.demo_unknown_response as AskQuestionResponse;
  }

  for (const item of askFixtures.demo_qa_cases) {
    if (item.keywords.some((kw) => lowered.includes(kw))) {
      return item.response as AskQuestionResponse;
    }
  }

  if (typeof currentTime === "number") {
    return {
      ...(askFixtures.contract_example.response as AskQuestionResponse),
      answer: `[Sample Demo @ ${Math.floor(currentTime)}s] ${askFixtures.contract_example.response.answer}`,
    };
  }

  return askFixtures.demo_unknown_response as AskQuestionResponse;
}
