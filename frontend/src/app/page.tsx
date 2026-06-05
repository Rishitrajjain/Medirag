// app/page.tsx
// Root page — the main app shell with sidebar nav + content area.

"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  MessageSquare, Upload, BookOpen,
  Search, Activity, ChevronRight, ArrowLeftRight, FlaskConical
} from "lucide-react";
import { useStore } from "@/lib/store";

const NAV = [
  { href: "/chat",         icon: MessageSquare,  label: "Chat",         desc: "Ask questions" },
  { href: "/upload",       icon: Upload,         label: "Upload",       desc: "Ingest documents" },
  { href: "/interactions", icon: ArrowLeftRight, label: "Interactions", desc: "Drug-drug checker" },
  { href: "/trials",       icon: FlaskConical,   label: "Trials",       desc: "Live clinical trials" },
  { href: "/quiz",         icon: BookOpen,       label: "Quiz",         desc: "Test knowledge" },
  { href: "/pubmed",       icon: Search,         label: "PubMed",       desc: "Live literature" },
];

export default function Home() {
  return (
    <div className="flex min-h-screen items-center justify-center p-8">
      <div className="max-w-2xl w-full animate-fade-up">
        {/* Logo */}
        <div className="mb-12">
          <div className="flex items-center gap-3 mb-4">
            <div className="w-10 h-10 rounded-xl bg-teal-500/10 border border-teal-500/30 flex items-center justify-center">
              <Activity className="w-5 h-5 text-teal-400" />
            </div>
            <span className="font-display text-2xl text-white tracking-tight">MediRAG</span>
          </div>
          <p className="text-slate-400 text-lg leading-relaxed">
            Clinical knowledge assistant powered by RAG over medical literature.
            Upload guidelines, drug labels, or search PubMed — then ask anything.
          </p>
        </div>

        {/* Nav cards */}
        <div className="grid grid-cols-2 gap-3">
          {NAV.map(({ href, icon: Icon, label, desc }) => (
            <Link
              key={href}
              href={href}
              className="group glass rounded-2xl p-5 hover:border-teal-500/30 transition-all duration-200 hover:bg-base-700/50"
            >
              <div className="flex items-start justify-between">
                <Icon className="w-5 h-5 text-teal-400 mb-3" />
                <ChevronRight className="w-4 h-4 text-slate-600 group-hover:text-teal-400 group-hover:translate-x-0.5 transition-all" />
              </div>
              <p className="text-white font-medium text-sm">{label}</p>
              <p className="text-slate-500 text-xs mt-0.5">{desc}</p>
            </Link>
          ))}
        </div>

        <p className="text-slate-600 text-xs text-center mt-8">
          Start by uploading a medical document, then head to Chat
        </p>
      </div>
    </div>
  );
}
