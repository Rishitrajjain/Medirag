// app/interactions/page.tsx
"use client";
import { useState } from "react";
import {
  AlertTriangle, CheckCircle, HelpCircle, Zap,
  Loader2, ArrowLeftRight, Shield, BookOpen, RefreshCw
} from "lucide-react";
import toast from "react-hot-toast";
import clsx from "clsx";
import Sidebar from "@/components/ui/Sidebar";

const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

// ── Types ─────────────────────────────────────────────────────────────────────

interface InteractionReport {
  drug_a: string;
  drug_b: string;
  severity: "MAJOR" | "MODERATE" | "MINOR" | "UNKNOWN";
  interaction_exists: boolean;
  mechanism: string;
  clinical_effect: string;
  recommendation: string;
  sources: string[];
  confidence: "HIGH" | "MEDIUM" | "LOW";
  confidence_reason: string;
  drug_a_found: boolean;
  drug_b_found: boolean;
  chunks_used: number;
}

// ── Severity config ───────────────────────────────────────────────────────────

const SEVERITY_CONFIG = {
  MAJOR: {
    color: "text-red-400",
    bg: "bg-red-500/10 border-red-500/30",
    icon: AlertTriangle,
    label: "Major Interaction",
    desc: "Potentially life-threatening or contraindicated",
  },
  MODERATE: {
    color: "text-amber-400",
    bg: "bg-amber-500/10 border-amber-500/30",
    icon: Zap,
    label: "Moderate Interaction",
    desc: "May require monitoring or dose adjustment",
  },
  MINOR: {
    color: "text-green-400",
    bg: "bg-green-500/10 border-green-500/30",
    icon: CheckCircle,
    label: "Minor Interaction",
    desc: "Minimal clinical significance",
  },
  UNKNOWN: {
    color: "text-slate-400",
    bg: "bg-slate-500/10 border-slate-500/30",
    icon: HelpCircle,
    label: "Unknown / Insufficient Data",
    desc: "Not enough data in available documents",
  },
};

const CONFIDENCE_COLOR = {
  HIGH: "text-teal-400",
  MEDIUM: "text-amber-400",
  LOW: "text-slate-500",
};

// ── Common drug pairs for quick testing ───────────────────────────────────────
const QUICK_PAIRS = [
  { a: "warfarin", b: "aspirin" },
  { a: "metformin", b: "aspirin" },
  { a: "warfarin", b: "metformin" },
];

// ── Main Page ─────────────────────────────────────────────────────────────────

export default function InteractionsPage() {
  const [drugA, setDrugA] = useState("");
  const [drugB, setDrugB] = useState("");
  const [report, setReport] = useState<InteractionReport | null>(null);
  const [loading, setLoading] = useState(false);
  const [loadingMsg, setLoadingMsg] = useState("");

  const checkInteraction = async (a?: string, b?: string) => {
    const da = (a ?? drugA).trim();
    const db = (b ?? drugB).trim();
    if (!da || !db) { toast.error("Enter both drug names"); return; }

    setLoading(true);
    setReport(null);
    setLoadingMsg("Checking FDA database...");

    // Show progressive loading messages
    const msgs = [
      "Fetching FDA drug labels...",
      "Retrieving interaction sections...",
      "Analyzing with clinical AI...",
      "Generating grounded report...",
    ];
    let i = 0;
    const interval = setInterval(() => {
      i = (i + 1) % msgs.length;
      setLoadingMsg(msgs[i]);
    }, 2000);

    try {
      const res = await fetch(`${BASE}/api/v1/interactions/check`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ drug_a: da, drug_b: db }),
      });
      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail ?? "Request failed");
      }
      const data: InteractionReport = await res.json();
      setReport(data);
      if (a) { setDrugA(a); setDrugB(b ?? ""); }
    } catch (err: any) {
      toast.error(err.message);
    } finally {
      clearInterval(interval);
      setLoading(false);
    }
  };

  const severityConf = report ? SEVERITY_CONFIG[report.severity] : null;

  return (
    <div className="flex h-screen">
      <Sidebar />

      <div className="flex-1 overflow-y-auto">
        <div className="max-w-2xl mx-auto px-6 py-10 space-y-6 animate-fade-up">

          {/* Header */}
          <div>
            <div className="flex items-center gap-2.5 mb-2">
              <div className="w-8 h-8 rounded-xl bg-teal-500/10 border border-teal-500/20 flex items-center justify-center">
                <ArrowLeftRight className="w-4 h-4 text-teal-400" />
              </div>
              <h1 className="font-display text-2xl text-white">Drug Interaction Checker</h1>
            </div>
            <p className="text-slate-500 text-sm leading-relaxed">
              Every result is grounded in FDA drug labels — not AI guesswork.
              Unlike ChatGPT, MediRAG cites the exact document section behind each finding.
            </p>
          </div>

          {/* vs ChatGPT banner */}
          <div className="glass rounded-xl px-4 py-3 flex items-center gap-3 border-teal-500/20">
            <Shield className="w-4 h-4 text-teal-400 flex-shrink-0" />
            <p className="text-xs text-slate-400">
              <span className="text-teal-400 font-medium">Why use this instead of ChatGPT?</span>
              {" "}ChatGPT can hallucinate drug interactions. Every answer here is cited directly
              from official FDA labels — with the exact source shown.
            </p>
          </div>

          {/* Input */}
          <div className="glass rounded-2xl p-5 space-y-4">
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="text-xs text-slate-500 mb-1.5 block">Drug A</label>
                <input
                  value={drugA}
                  onChange={(e) => setDrugA(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && checkInteraction()}
                  placeholder="e.g. warfarin"
                  className="w-full bg-base-800 border border-base-600 rounded-xl px-3 py-2.5 text-sm text-slate-200 placeholder-slate-700 outline-none focus:border-teal-500/40 transition-colors"
                />
              </div>
              <div>
                <label className="text-xs text-slate-500 mb-1.5 block">Drug B</label>
                <input
                  value={drugB}
                  onChange={(e) => setDrugB(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && checkInteraction()}
                  placeholder="e.g. aspirin"
                  className="w-full bg-base-800 border border-base-600 rounded-xl px-3 py-2.5 text-sm text-slate-200 placeholder-slate-700 outline-none focus:border-teal-500/40 transition-colors"
                />
              </div>
            </div>

            <button
              onClick={() => checkInteraction()}
              disabled={loading || !drugA.trim() || !drugB.trim()}
              className="w-full py-2.5 rounded-xl bg-teal-500/10 border border-teal-500/30 text-teal-400 text-sm font-medium hover:bg-teal-500/20 disabled:opacity-40 disabled:cursor-not-allowed transition-all flex items-center justify-center gap-2"
            >
              {loading
                ? <><Loader2 className="w-4 h-4 animate-spin" />{loadingMsg}</>
                : <><ArrowLeftRight className="w-4 h-4" />Check Interaction</>
              }
            </button>
          </div>

          {/* Quick pairs */}
          <div>
            <p className="text-xs text-slate-600 mb-2">Quick check:</p>
            <div className="flex gap-2 flex-wrap">
              {QUICK_PAIRS.map((pair) => (
                <button
                  key={`${pair.a}-${pair.b}`}
                  onClick={() => checkInteraction(pair.a, pair.b)}
                  disabled={loading}
                  className="text-xs glass rounded-full px-3 py-1.5 text-slate-500 hover:text-teal-400 hover:border-teal-500/30 transition-all disabled:opacity-40"
                >
                  {pair.a} + {pair.b}
                </button>
              ))}
            </div>
          </div>

          {/* Report */}
          {report && severityConf && (
            <div className="space-y-4 animate-fade-up">

              {/* Severity banner */}
              <div className={clsx("rounded-2xl border px-5 py-4", severityConf.bg)}>
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-3">
                    <severityConf.icon className={clsx("w-5 h-5", severityConf.color)} />
                    <div>
                      <p className={clsx("font-medium text-sm", severityConf.color)}>
                        {severityConf.label}
                      </p>
                      <p className="text-xs text-slate-500 mt-0.5">{severityConf.desc}</p>
                    </div>
                  </div>
                  <div className="text-right">
                    <p className="text-xs text-slate-600">Confidence</p>
                    <p className={clsx("text-sm font-mono font-medium", CONFIDENCE_COLOR[report.confidence])}>
                      {report.confidence}
                    </p>
                  </div>
                </div>
              </div>

              {/* Drug availability */}
              <div className="flex gap-2">
                {[{ name: report.drug_a, found: report.drug_a_found },
                  { name: report.drug_b, found: report.drug_b_found }].map((d) => (
                  <div key={d.name} className={clsx(
                    "flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-full border",
                    d.found
                      ? "bg-teal-500/10 border-teal-500/20 text-teal-400"
                      : "bg-red-500/10 border-red-500/20 text-red-400"
                  )}>
                    {d.found
                      ? <CheckCircle className="w-3 h-3" />
                      : <AlertTriangle className="w-3 h-3" />
                    }
                    {d.name} {d.found ? "— FDA data found" : "— FDA data not found"}
                  </div>
                ))}
              </div>

              {/* Report cards */}
              {[
                { label: "Mechanism", icon: Zap, content: report.mechanism },
                { label: "Clinical Effect", icon: AlertTriangle, content: report.clinical_effect },
                { label: "Recommendation", icon: Shield, content: report.recommendation },
              ].map(({ label, icon: Icon, content }) => (
                <div key={label} className="glass rounded-2xl p-4 space-y-1.5">
                  <div className="flex items-center gap-2">
                    <Icon className="w-3.5 h-3.5 text-teal-400" />
                    <p className="text-xs font-medium text-slate-400 uppercase tracking-wider">{label}</p>
                  </div>
                  <p className="text-sm text-slate-200 leading-relaxed">{content}</p>
                </div>
              ))}

              {/* Sources */}
              {report.sources.length > 0 && (
                <div className="glass rounded-2xl p-4 space-y-2">
                  <div className="flex items-center gap-2">
                    <BookOpen className="w-3.5 h-3.5 text-teal-400" />
                    <p className="text-xs font-medium text-slate-400 uppercase tracking-wider">
                      Sources ({report.chunks_used} chunks analyzed)
                    </p>
                  </div>
                  {report.sources.map((src, i) => (
                    <p key={i} className="text-xs text-slate-500 font-mono">{src}</p>
                  ))}
                </div>
              )}

              {/* Confidence reason */}
              <div className="glass rounded-xl px-4 py-3">
                <p className="text-xs text-slate-600">
                  <span className="text-slate-500">Confidence reasoning: </span>
                  {report.confidence_reason}
                </p>
              </div>

              {/* Disclaimer */}
              <p className="text-xs text-slate-700 text-center">
                For clinical decisions, always verify with current prescribing information and consult a clinical pharmacist.
              </p>

              {/* Check another */}
              <button
                onClick={() => { setReport(null); setDrugA(""); setDrugB(""); }}
                className="w-full py-2.5 rounded-xl border border-base-600 text-slate-500 text-sm hover:text-slate-300 hover:border-base-500 transition-all flex items-center justify-center gap-2"
              >
                <RefreshCw className="w-3.5 h-3.5" /> Check another pair
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
