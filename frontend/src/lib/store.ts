// lib/store.ts
// Global state management using Zustand.
//
// WHY ZUSTAND OVER REDUX/CONTEXT:
// Zustand is minimal (~1kb), no boilerplate, no providers needed.
// Perfect for a project this size. State is accessible from any component
// via the useStore hook — no prop drilling.

import { create } from "zustand";
import { persist } from "zustand/middleware";
import type { UploadedDoc, ChatMessage } from "@/types";

interface AppState {
  // ── Documents ────────────────────────────────────────────────────────────
  documents: UploadedDoc[];
  selectedDocIds: string[]; // which docs to search (empty = all)

  addDocument: (doc: UploadedDoc) => void;
  removeDocument: (doc_id: string) => void;
  toggleDocSelection: (doc_id: string) => void;
  selectAllDocs: () => void;
  clearDocSelection: () => void;

  // ── Chat ─────────────────────────────────────────────────────────────────
  messages: ChatMessage[];
  conversationId: string | null;
  isStreaming: boolean;

  addMessage: (msg: ChatMessage) => void;
  appendToken: (messageId: string, token: string) => void;
  setStreaming: (val: boolean) => void;
  setConversationId: (id: string) => void;
  clearChat: () => void;
}

export const useStore = create<AppState>()(
  persist(
    (set, get) => ({
      // ── Documents ──────────────────────────────────────────────────────
      documents: [],
      selectedDocIds: [],

      addDocument: (doc) =>
        set((s) => ({ documents: [doc, ...s.documents] })),

      removeDocument: (doc_id) =>
        set((s) => ({
          documents: s.documents.filter((d) => d.doc_id !== doc_id),
          selectedDocIds: s.selectedDocIds.filter((id) => id !== doc_id),
        })),

      toggleDocSelection: (doc_id) =>
        set((s) => ({
          selectedDocIds: s.selectedDocIds.includes(doc_id)
            ? s.selectedDocIds.filter((id) => id !== doc_id)
            : [...s.selectedDocIds, doc_id],
        })),

      selectAllDocs: () =>
        set((s) => ({ selectedDocIds: s.documents.map((d) => d.doc_id) })),

      clearDocSelection: () => set({ selectedDocIds: [] }),

      // ── Chat ──────────────────────────────────────────────────────────
      messages: [],
      conversationId: null,
      isStreaming: false,

      addMessage: (msg) =>
        set((s) => ({ messages: [...s.messages, msg] })),

      // Called for each SSE token — appends to the last assistant message
      appendToken: (messageId, token) =>
        set((s) => ({
          messages: s.messages.map((m) =>
            m.id === messageId ? { ...m, content: m.content + token } : m
          ),
        })),

      setStreaming: (val) => set({ isStreaming: val }),
      setConversationId: (id) => set({ conversationId: id }),

      clearChat: () =>
        set({ messages: [], conversationId: null, isStreaming: false }),
    }),
    {
      name: "medirag-storage", // localStorage key
      // Only persist documents list — don't persist chat (gets stale)
      partialize: (s) => ({ documents: s.documents }),
    }
  )
);
