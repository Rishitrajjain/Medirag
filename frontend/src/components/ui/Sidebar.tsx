// components/ui/Sidebar.tsx
"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { MessageSquare, Upload, BookOpen, Search, Activity, FileText, X, ArrowLeftRight, FlaskConical } from "lucide-react";
import { useStore } from "@/lib/store";
import clsx from "clsx";

const NAV = [
  { href: "/chat",         icon: MessageSquare,   label: "Chat" },
  { href: "/upload",       icon: Upload,          label: "Upload" },
  { href: "/interactions", icon: ArrowLeftRight,  label: "Interactions" },
  { href: "/trials",       icon: FlaskConical,    label: "Trials" },
  { href: "/quiz",         icon: BookOpen,        label: "Quiz" },
  { href: "/pubmed",       icon: Search,          label: "PubMed" },
];

export default function Sidebar() {
  const pathname = usePathname();
  const { documents, removeDocument, selectedDocIds, toggleDocSelection } = useStore();

  return (
    <aside className="w-56 flex-shrink-0 flex flex-col h-screen border-r border-base-700/60 bg-base-900">
      {/* Logo */}
      <div className="px-4 py-5 border-b border-base-700/60">
        <div className="flex items-center gap-2.5">
          <div className="w-7 h-7 rounded-lg bg-teal-500/10 border border-teal-500/30 flex items-center justify-center">
            <Activity className="w-3.5 h-3.5 text-teal-400" />
          </div>
          <span className="font-display text-lg text-white">MediRAG</span>
        </div>
      </div>

      {/* Nav links */}
      <nav className="px-3 py-4 space-y-0.5">
        {NAV.map(({ href, icon: Icon, label }) => {
          const active = pathname.startsWith(href);
          return (
            <Link
              key={href}
              href={href}
              className={clsx(
                "flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm transition-all duration-150",
                active
                  ? "bg-teal-500/10 text-teal-400 border border-teal-500/20"
                  : "text-slate-400 hover:text-slate-200 hover:bg-base-700/60"
              )}
            >
              <Icon className="w-4 h-4 flex-shrink-0" />
              {label}
            </Link>
          );
        })}
      </nav>

      {/* Document list */}
      <div className="flex-1 overflow-y-auto px-3 py-2 border-t border-base-700/60">
        <p className="text-xs text-slate-600 uppercase tracking-wider px-2 py-2 font-medium">
          Documents ({documents.length})
        </p>
        {documents.length === 0 && (
          <p className="text-xs text-slate-600 px-2 py-1">
            No documents yet. Upload a PDF to get started.
          </p>
        )}
        <div className="space-y-1">
          {documents.map((doc) => {
            const selected = selectedDocIds.includes(doc.doc_id);
            return (
              <div
                key={doc.doc_id}
                className={clsx(
                  "group flex items-center gap-2 px-2 py-2 rounded-lg cursor-pointer transition-all text-xs",
                  selected
                    ? "bg-teal-500/10 border border-teal-500/20 text-teal-300"
                    : "text-slate-500 hover:text-slate-300 hover:bg-base-700/50"
                )}
                onClick={() => toggleDocSelection(doc.doc_id)}
              >
                <FileText className="w-3.5 h-3.5 flex-shrink-0" />
                <span className="flex-1 truncate">{doc.filename}</span>
                <button
                  onClick={(e) => { e.stopPropagation(); removeDocument(doc.doc_id); }}
                  className="opacity-0 group-hover:opacity-100 text-slate-600 hover:text-red-400 transition-all"
                >
                  <X className="w-3 h-3" />
                </button>
              </div>
            );
          })}
        </div>
        {documents.length > 0 && (
          <p className="text-xs text-slate-700 px-2 mt-3">
            Click to filter chat by document
          </p>
        )}
      </div>
    </aside>
  );
}
