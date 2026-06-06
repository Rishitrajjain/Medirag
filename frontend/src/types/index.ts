// types/index.ts
// Mirrors the Pydantic schemas from backend/app/models/schemas.py
// Keep these in sync whenever you change the backend models.

export interface IngestResponse {
  doc_id: string;
  filename: string;
  num_chunks: number;
  message: string;
}

export interface SourceChunk {
  text: string;
  doc_id: string;
  filename: string;
  page: number | null;
  score: number;
  doc_type: string;
}

export interface QueryRequest {
  question: string;
  doc_ids?: string[] | null;
  conversation_id?: string | null;
  top_k?: number;
}

export interface QueryResponse {
  answer: string;
  sources: SourceChunk[];
  conversation_id: string;
  is_uncertain: boolean;
  latency_ms: number;
}

export interface QuizRequest {
  doc_id: string;
  num_questions: number;
  difficulty: string;
}

export interface QuizOption {
  label: string;
  text: string;
}

export interface QuizQuestion {
  question: string;
  options: QuizOption[];
  correct_label: string;
  explanation: string;
}

export interface QuizResponse {
  doc_id: string;
  questions: QuizQuestion[];
}

export interface PubMedArticle {
  pmid: string;
  title: string;
  abstract: string;
  authors: string[];
  published_date: string | null;
  url: string;
}

export interface PubMedSearchResponse {
  query: string;
  articles: PubMedArticle[];
  ingested: boolean;
}

// Frontend-only types
export interface UploadedDoc {
  doc_id: string;
  filename: string;
  num_chunks: number;
  uploaded_at: string;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  sources?: SourceChunk[];
  is_uncertain?: boolean;
  latency_ms?: number;
  timestamp: Date;
}

// SSE stream event types from /query/stream
export type StreamEvent =
  | { type: "sources"; content: Omit<SourceChunk, "doc_id" | "doc_type">[] }
  | { type: "token"; content: string }
  | { type: "done" }
  | { type: "error"; content: string };
