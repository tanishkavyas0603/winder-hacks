export type JobStatus =
  | "UPLOADING"
  | "TRANSCRIBING"
  | "EXTRACTING_FRAMES"
  | "ANALYZING_VISUALS"
  | "ALIGNING_EVIDENCE"
  | "INDEXING"
  | "AGENT_SYNTHESIS"
  | "COMPLETED"
  | "READY"
  | "FAILED";

export type UploadLanguageOption = "auto" | "hi-IN" | "en-IN";
export type SourceType = "audio" | "visual" | "fused";
export type QuantityStatus = "confirmed" | "observed" | "unknown";
export type AnswerStatus = "answered" | "partial" | "unknown";

export interface IngredientItem {
  name: string;
  spoken_estimate: string;
  calibrated_quantity: string;
  confidence: "high" | "medium" | "low";
}

export interface RecipeStep {
  step_number: number;
  start_time: number;
  end_time: number;
  original_hinglish_quote: string;
  clear_english_instruction: string;
  visual_checkpoint_description: string;
  keyframe_url: string;
  pro_tip: string;
}

export interface RecipeOutput {
  title: string;
  prep_summary: string;
  ingredients: IngredientItem[];
  steps: RecipeStep[];
}

export interface JobStatusResponse {
  job_id: string;
  filename: string;
  s3_key: string;
  status: JobStatus;
  progress: number;
  stage_message: string;
  error_message?: string | null;
  video_url?: string | null;
  recipe?: RecipeOutput | null;
  is_demo: boolean;
  created_at: string;
  updated_at: string;
}

export interface UploadUrlResponse {
  job_id: string;
  upload_url: string;
  s3_key: string;
  expires_in: number;
}

export interface EvidenceSegment {
  segment_id: string;
  job_id: string;
  start_time: number;
  end_time: number;
  transcript?: string | null;
  normalized_text?: string | null;
  visual_description?: string | null;
  action?: string | null;
  ingredient?: string | null;
  frame_keys: string[];
  frame_urls?: string[];
  source_type: SourceType;
  quantity_status: QuantityStatus;
  alignment_score?: number | null;
  evidence_version?: number;
  language_code?: string | null;
}

export interface JobEvidenceResponse {
  job_id: string;
  segments: EvidenceSegment[];
}

export interface AskQuestionRequest {
  question: string;
  current_time?: number;
}

export interface CitationItem {
  segment_id: string;
  start_time: number;
  end_time: number;
  frame_url?: string | null;
  transcript?: string | null;
  visual_description?: string | null;
  source_type?: SourceType | null;
  quantity_status?: QuantityStatus | null;
}

export interface AskQuestionResponse {
  answer: string;
  status: AnswerStatus;
  needs_clarification: boolean;
  citations: CitationItem[];
}
