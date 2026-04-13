export interface TemplateMeta {
  name: string;
  template_id: string;
  slides: number;
  analyzed_at: string;
}

export interface SlideTypeInfo {
  slide_id: string;
  slide_index: number;
  slide_type: string;
  display_name: string;
  purpose: string;
  best_for: string;
  thumbnail_url: string;
}

export interface TemplateDetail {
  template_name: string;
  total_slides: number;
  slide_types: SlideTypeInfo[];
  user_instructions?: string;
}

export interface SlideInfo {
  index: number;
  slide_type: string;
  display_name: string;
  content_preview: string;
  preview_url: string;
}

export interface DeckMeta {
  deck_id: string;
  template_id: string;
  template_name: string;
  total_slides: number;
  slides: SlideInfo[];
  download_url: string;
}

export interface PreviewStep {
  step_index: number;
  label: string;
  detail: string;
  operation_type: string;
  affected_positions: number[];
}

export interface PresentationMessage {
  id: string;
  role: "user" | "assistant" | "system";
  content: string;
  type?: "text" | "template_picker" | "generation_progress" | "modification_progress" | "preview" | "slide_summary";
  data?: any;
  steps?: PreviewStep[];
  timestamp: number;
}
