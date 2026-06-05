// app/chat/page.tsx
"use client";
import { useState, useRef, useEffect, useCallback } from "react";
import { Send, StopCircle, Trash2, AlertTriangle, Clock, ChevronDown, ChevronUp, FileText } from "lucide-react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import toast from "react-hot-toast";
import clsx from "clsx";

import { streamQuery } from "@/lib/api";
import { useStore } from "@/lib/store";
import type { ChatMessage, SourceChunk } from "@/types";
import Sidebar from "@/components/ui/Sidebar";

// ── Source citation card ──────────────────────────────────────────────────

function SourceCard({ source, index }: { source: SourceChunk; index: number }) {
  const [open, setOpen] = useState(false);
  const score = source.score;
  const scoreClass = score > 0.7 ? "score-high" : score > 0.4 ? "score-mid" : "score-low";

  return (
    <div className="glass rounded-xl overflow-hidden text-xs">
      <button
        onClick={() => setOpen(!open)}
        className="w-full flex items-center gap-3 px-3 py-2.5 hover:bg-base-700/40 transition-colors text-left"
      >
        <span className="w-5 h-5 rounded-full bg-teal-500/10 border border-teal-500/20 text-teal-400 flex items-center justify-center font-mono text-[10px] flex-shrink-0">
          {index + 1}
        </span>
        <span className="flex-1 text-slate-400 truncate">{source.filename}</span>
        {source.page && <span className="text-slate-600 flex-shrink-0">p.{source.page}</span>}
        <span className={clsx("font-mono flex-shrink-0", scoreClass)}>
          {(score * 100).toFixed(0)}%
        </span>
        {open ? <ChevronUp className="w-3 h-3 text-slate-600" /> : <ChevronDown className="w-3 h-3 text-slate-600" />}
      </button>
      {open && (
        <div className="px-3 pb-3 text-slate-500 leading-relaxed border-t border-base-700/60 pt-2">
          {source.text}
        </div>
      )}
    </div>
  );
}

// ── Message bubble ────────────────────────────────────────────────────────

function MessageBubble({ msg, isStreaming }: { msg: ChatMessage; isStreaming: boolean }) {
  const isUser = msg.role === "user";
  const [showSources, setShowSources] = useState(false);

  return (
    <div className={clsx("animate-fade-up flex gap-3", isUser && "flex-row-reverse")}>
      {/* Avatar */}
      <div className={clsx(
        "w-7 h-7 rounded-full flex-shrink-0 flex items-center justify-center text-xs font-medium mt-0.5",
        isUser
          ? "bg-teal-500/20 border border-teal-500/30 text-teal-400"
          : "bg-base-700 border border-base-600 text-slate-400"
      )}>
        {isUser ? "Y" : "M"}
      </div>

      {/* Content */}
      <div className={clsx("max-w-[80%] space-y-2", isUser && "items-end flex flex-col")}>
        {/* Bubble */}
        <div className={clsx(
          "rounded-2xl px-4 py-3",
          isUser
            ? "bg-teal-500/10 border border-teal-500/20 text-teal-100"
            : "glass text-slate-200"
        )}>
          {isUser ? (
            <p className="text-sm">{msg.content}</p>
          ) : (
            <div className={clsx("prose-medical", isStreaming && msg.content === "" && "cursor-blink")}>
              {msg.content ? (
                <ReactMarkdown remarkPlugins={[remarkGfm]}
                  className={clsx(isStreaming && "cursor-blink")}
                >
                  {msg.content}
                </ReactMarkdown>
              ) : (
                <span className="text-slate-500 text-sm cursor-blink">Thinking</span>
              )}
            </div>
          )}
        </div>

        {/* Uncertain warning */}
        {msg.is_uncertain && (
          <div className="flex items-center gap-2 text-amber-400 text-xs bg-amber-400/5 border border-amber-400/20 rounded-lg px-3 py-1.5">
            <AlertTriangle className="w-3.5 h-3.5" />
            Insufficient context — answer may be incomplete
          </div>
        )}

        {/* Sources toggle */}
        {msg.sources && msg.sources.length > 0 && (
          <div className="w-full space-y-1.5">
            <button
              onClick={() => setShowSources(!showSources)}
              className="flex items-center gap-1.5 text-xs text-slate-500 hover:text-teal-400 transition-colors"
            >
              <FileText className="w-3 h-3" />
              {msg.sources.length} source{msg.sources.length > 1 ? "s" : ""}
              {showSources ? <ChevronUp className="w-3 h-3" /> : <ChevronDown className="w-3 h-3" />}
            </button>
            {showSources && (
              <div className="space-y-1.5">
                {msg.sources.map((src, i) => (
                  <SourceCard key={i} source={src} index={i} />
                ))}
              </div>
            )}
          </div>
        )}

        {/* Latency */}
        {msg.latency_ms && (
          <div className="flex items-center gap-1 text-[11px] text-slate-700">
            <Clock className="w-2.5 h-2.5" />
            {msg.latency_ms}ms
          </div>
        )}
      </div>
    </div>
  );
}

// ── Main Chat Page ────────────────────────────────────────────────────────

export default function ChatPage() {
  const [input, setInput] = useState("");
  const bottomRef = useRef<HTMLDivElement>(null);
  const abortRef = useRef<AbortController | null>(null);
  const streamingMsgId = useRef<string | null>(null);

  const {
    messages, addMessage, appendToken, setStreaming, setConversationId,
    clearChat, isStreaming, conversationId, selectedDocIds, documents
  } = useStore();

  // Auto-scroll to bottom whenever messages change
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const sendMessage = useCallback(async () => {
    const q = input.trim();
    if (!q || isStreaming) return;
    setInput("");

    // Add user message
    const userId = crypto.randomUUID();
    addMessage({ id: userId, role: "user", content: q, timestamp: new Date() });

    // Add empty assistant message (will be filled by stream)
    const assistantId = crypto.randomUUID();
    streamingMsgId.current = assistantId;
    addMessage({ id: assistantId, role: "assistant", content: "", timestamp: new Date() });
    setStreaming(true);

    const docIds = selectedDocIds.length > 0 ? selectedDocIds : null;

    const ctrl = streamQuery(q, docIds, conversationId, {
      onSources: (sources) => {
        // Update the assistant message with sources when they arrive
        useStore.setState((s) => ({
          messages: s.messages.map((m) =>
            m.id === assistantId ? { ...m, sources: sources as SourceChunk[] } : m
          ),
        }));
      },
      onToken: (token) => appendToken(assistantId, token),
      onDone: (serverConversationId?: string) => {
        // Capture the conversation_id assigned by the backend.
        // On follow-up questions, this ID is sent back so the backend
        // can load the conversation history from its memory store.
        if (serverConversationId) setConversationId(serverConversationId);
        setStreaming(false);
        streamingMsgId.current = null;
      },
      onError: (err) => {
        toast.error(err);
        setStreaming(false);
        useStore.setState((s) => ({
          messages: s.messages.map((m) =>
            m.id === assistantId
              ? { ...m, content: "Something went wrong. Please try again." }
              : m
          ),
        }));
      },
    });

    abortRef.current = ctrl;
  }, [input, isStreaming, selectedDocIds, conversationId, addMessage, appendToken, setStreaming]);

  const stopStream = () => {
    abortRef.current?.abort();
    setStreaming(false);
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendMessage(); }
  };

  return (
    <div className="flex h-screen">
      <Sidebar />

      <div className="flex-1 flex flex-col min-w-0">
        {/* Header */}
        <header className="flex items-center justify-between px-6 py-4 border-b border-base-700/60">
          <div>
            <h1 className="font-display text-lg text-white">Clinical Assistant</h1>
            <p className="text-xs text-slate-500 mt-0.5">
              {selectedDocIds.length > 0
                ? `Searching ${selectedDocIds.length} selected document${selectedDocIds.length > 1 ? "s" : ""}`
                : documents.length > 0
                  ? `Searching all ${documents.length} documents`
                  : "No documents — upload a PDF first"
              }
            </p>
          </div>
          {messages.length > 0 && (
            <button
              onClick={clearChat}
              className="flex items-center gap-1.5 text-xs text-slate-600 hover:text-red-400 transition-colors"
            >
              <Trash2 className="w-3.5 h-3.5" /> Clear
            </button>
          )}
        </header>

        {/* Messages */}
        <div className="flex-1 overflow-y-auto px-6 py-6 space-y-6">
          {messages.length === 0 && (
            <div className="flex flex-col items-center justify-center h-full text-center animate-fade-up">
              <div className="w-12 h-12 rounded-2xl bg-teal-500/10 border border-teal-500/20 flex items-center justify-center mb-4">
                <Send className="w-5 h-5 text-teal-400" />
              </div>
              <p className="text-slate-400 font-medium text-sm">Ask a clinical question</p>
              <p className="text-slate-600 text-xs mt-1 max-w-xs">
                Questions are answered using only your uploaded documents — every answer is cited.
              </p>
              <div className="mt-6 flex flex-wrap gap-2 justify-center">
                {[
                  "What is the mechanism of action of metformin?",
                  "What are the contraindications for aspirin?",
                  "Diagnostic criteria for Type 2 diabetes?",
                ].map((q) => (
                  <button
                    key={q}
                    onClick={() => { setInput(q); }}
                    className="text-xs glass rounded-full px-3 py-1.5 text-slate-400 hover:text-teal-400 hover:border-teal-500/30 transition-all"
                  >
                    {q}
                  </button>
                ))}
              </div>
            </div>
          )}

          {messages.map((msg) => (
            <MessageBubble
              key={msg.id}
              msg={msg}
              isStreaming={isStreaming && msg.id === streamingMsgId.current}
            />
          ))}
          <div ref={bottomRef} />
        </div>

        {/* Input area */}
        <div className="px-6 py-4 border-t border-base-700/60">
          <div className="glass rounded-2xl glow-ring flex items-end gap-3 px-4 py-3">
            <textarea
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="Ask a clinical question..."
              rows={1}
              disabled={isStreaming}
              className="flex-1 bg-transparent text-sm text-slate-200 placeholder-slate-600 resize-none outline-none leading-relaxed max-h-32 disabled:opacity-50"
              style={{ fontFamily: "var(--font-body)" }}
            />
            {isStreaming ? (
              <button
                onClick={stopStream}
                className="w-8 h-8 rounded-xl bg-red-500/10 border border-red-500/30 flex items-center justify-center text-red-400 hover:bg-red-500/20 transition-all flex-shrink-0"
              >
                <StopCircle className="w-4 h-4" />
              </button>
            ) : (
              <button
                onClick={sendMessage}
                disabled={!input.trim()}
                className="w-8 h-8 rounded-xl bg-teal-500/10 border border-teal-500/30 flex items-center justify-center text-teal-400 hover:bg-teal-500/20 disabled:opacity-30 disabled:cursor-not-allowed transition-all flex-shrink-0"
              >
                <Send className="w-4 h-4" />
              </button>
            )}
          </div>
          <p className="text-xs text-slate-700 text-center mt-2">
            Answers grounded in uploaded documents only · Not medical advice
          </p>
        </div>
      </div>
    </div>
  );
}
