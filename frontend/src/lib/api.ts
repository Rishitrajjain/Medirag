// lib/api.ts
// Central API client. All backend calls go through here.
// This means if the base URL changes, you only change it once.

import type {
  IngestResponse,
  QueryRequest,
  QueryResponse,
  QuizRequest,
  QuizResponse,
  PubMedSearchResponse,
} from "@/types";

const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

// ── Helper ─────────────────────────────────────────────────────────────────

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}/api/v1${path}`, {
    headers: { "Content-Type": "application/json", ...init?.headers },
    ...init,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail ?? "API error");
  }
  return res.json();
}

// ── Ingestion ──────────────────────────────────────────────────────────────

export async function ingestPDF(
  file: File,
  docType: string = "upload",
  conditions: string = "",
  drugs: string = ""
): Promise<IngestResponse> {
  const form = new FormData();
  form.append("file", file);
  form.append("doc_type", docType);
  form.append("conditions", conditions);
  form.append("drugs", drugs);

  const res = await fetch(`${BASE}/api/v1/ingest/pdf`, {
    method: "POST",
    body: form,
    // Don't set Content-Type header — browser sets it with boundary for multipart
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail ?? "Upload failed");
  }
  return res.json();
}

// ── Query (non-streaming) ──────────────────────────────────────────────────

export async function queryRAG(req: QueryRequest): Promise<QueryResponse> {
  return apiFetch<QueryResponse>("/query", {
    method: "POST",
    body: JSON.stringify(req),
  });
}

// ── Query (streaming SSE) ──────────────────────────────────────────────────

/**
 * Streams the answer token-by-token via Server-Sent Events.
 *
 * HOW SSE WORKS:
 * The browser opens a long-lived HTTP GET connection.
 * The server pushes text in "data: <json>\n\n" format.
 * We parse each event and call the appropriate callback.
 *
 * onSources  — called once when the retrieved chunks arrive (before any tokens)
 * onToken    — called for each streamed word/token
 * onDone     — called when streaming is complete
 * onError    — called if something goes wrong
 */
export function streamQuery(
  question: string,
  docIds: string[] | null,
  conversationId: string | null,
  callbacks: {
    onSources?: (sources: any[]) => void;
    onToken: (token: string) => void;
    onDone: (conversationId?: string) => void;
    onError: (err: string) => void;
  }
): AbortController {
  const ctrl = new AbortController();

  const params = new URLSearchParams({ question });
  if (docIds?.length) params.set("doc_ids", docIds.join(","));
  if (conversationId) params.set("conversation_id", conversationId);

  // We use fetch + ReadableStream instead of EventSource because
  // EventSource doesn't support POST and has limited browser control.
  fetch(`${BASE}/api/v1/query/stream?${params}`, {
    signal: ctrl.signal,
  })
    .then(async (res) => {
      if (!res.ok || !res.body) {
        callbacks.onError("Stream connection failed");
        return;
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop() ?? ""; // keep incomplete last line

        for (const line of lines) {
          if (!line.startsWith("data: ")) continue;
          try {
            const event = JSON.parse(line.slice(6)); // remove "data: "
            if (event.type === "sources") callbacks.onSources?.(event.content);
            else if (event.type === "token") callbacks.onToken(event.content);
            else if (event.type === "done") callbacks.onDone(event.conversation_id);
            else if (event.type === "error") callbacks.onError(event.content);
          } catch {
            // malformed JSON line — skip
          }
        }
      }
    })
    .catch((err) => {
      if (err.name !== "AbortError") callbacks.onError(err.message);
    });

  return ctrl; // caller can call ctrl.abort() to cancel
}

// ── Quiz ───────────────────────────────────────────────────────────────────

export async function generateQuiz(req: QuizRequest): Promise<QuizResponse> {
  return apiFetch<QuizResponse>("/quiz", {
    method: "POST",
    body: JSON.stringify(req),
  });
}

// ── PubMed ────────────────────────────────────────────────────────────────

export async function searchPubMed(
  query: string,
  maxResults: number = 10,
  ingest: boolean = false
): Promise<PubMedSearchResponse> {
  return apiFetch<PubMedSearchResponse>("/pubmed/search", {
    method: "POST",
    body: JSON.stringify({ query, max_results: maxResults, ingest }),
  });
}

// ── Health ────────────────────────────────────────────────────────────────

export async function checkHealth(): Promise<boolean> {
  try {
    await apiFetch("/health");
    return true;
  } catch {
    return false;
  }
}
