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
