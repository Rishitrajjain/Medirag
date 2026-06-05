// app/trials/page.tsx
"use client";
import { useState } from "react";
import {
  FlaskConical, Loader2, ExternalLink, Search,
  MapPin, Users, Calendar, Shield, ChevronDown, ChevronUp, Zap
} from "lucide-react";
import toast from "react-hot-toast";
import clsx from "clsx";
import Sidebar from "@/components/ui/Sidebar";

const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

interface Trial {
  nct_id: string;
  title: string;
  official_title: string;
  status: string;
  phase: string;
  study_type: string;
  brief_summary: string;
  eligibility: string;
  conditions: string[];
  interventions: string[];
  sponsor: string;
  locations: string[];
  enrollment: string | number;
  start_date: string;
  completion_date: string;
  url: string;
}

interface TrialsResult {
  query: string;
  search_params: any;
  total_found: number;
  trials: Trial[];
  summary: string;
  source: string;
  data_note: string;
}

const STATUS_COLOR: Record<string, string> = {
  RECRUITING: "text-green-400 bg-green-500/10 border-green-500/20",
  COMPLETED: "text-slate-400 bg-slate-500/10 border-slate-500/20",
  ACTIVE_NOT_RECRUITING: "text-amber-400 bg-amber-500/10 border-amber-500/20",
  NOT_YET_RECRUITING: "text-blue-400 bg-blue-500/10 border-blue-500/20",
  TERMINATED: "text-red-400 bg-red-500/10 border-red-500/20",
};

const EXAMPLE_QUERIES = [
  "metformin type 2 diabetes elderly patients",
  "immunotherapy lung cancer phase 3",
  "aspirin cardiovascular prevention",
  "warfarin atrial fibrillation stroke prevention",
];

function TrialCard({ trial }: { trial: Trial }) {
  const [expanded, setExpanded] = useState(false);
  const statusClass = STATUS_COLOR[trial.status.toUpperCase().replace(/ /g, "_")] ?? STATUS_COLOR.COMPLETED;

  return (
    <div className="glass rounded-2xl overflow-hidden hover:border-teal-500/20 transition-colors">
      {/* Header */}
      <div className="p-4 space-y-2">
        <div className="flex items-start justify-between gap-3">
          <div className="flex-1 min-w-0">
            <div className="flex items-center gap-2 flex-wrap mb-1.5">
              <span className="font-mono text-xs text-teal-400 bg-teal-500/10 border border-teal-500/20 px-2 py-0.5 rounded-md">
                {trial.nct_id}
              </span>
              <span className={clsx("text-xs px-2 py-0.5 rounded-full border", statusClass)}>
                {trial.status}
              </span>
              {trial.phase && trial.phase !== "Not specified" && (
                <span className="text-xs text-slate-500 bg-base-700 px-2 py-0.5 rounded-full">
                  {trial.phase}
                </span>
              )}
            </div>
            <p className="text-sm text-slate-200 font-medium leading-snug">{trial.title}</p>
          </div>
          <a
            href={trial.url}
            target="_blank"
            rel="noopener noreferrer"
            className="text-slate-600 hover:text-teal-400 transition-colors flex-shrink-0 mt-1"
          >
            <ExternalLink className="w-4 h-4" />
          </a>
        </div>

        {/* Meta row */}
        <div className="flex flex-wrap gap-3 text-xs text-slate-500">
          {trial.sponsor && (
            <span className="flex items-center gap-1">
              <Shield className="w-3 h-3" />{trial.sponsor}
            </span>
          )}
          {trial.enrollment && (
            <span className="flex items-center gap-1">
              <Users className="w-3 h-3" />{trial.enrollment} participants
            </span>
          )}
          {trial.start_date && (
            <span className="flex items-center gap-1">
              <Calendar className="w-3 h-3" />Started {trial.start_date}
            </span>
          )}
        </div>

        {/* Conditions + interventions */}
        <div className="flex flex-wrap gap-1.5">
          {trial.conditions.slice(0, 3).map((c) => (
            <span key={c} className="text-[11px] text-slate-500 bg-base-700 px-2 py-0.5 rounded-full">
              {c}
            </span>
          ))}
          {trial.interventions.slice(0, 2).map((i) => (
            <span key={i} className="text-[11px] text-teal-500/70 bg-teal-500/5 border border-teal-500/10 px-2 py-0.5 rounded-full">
              {i}
            </span>
          ))}
        </div>

        {/* Summary */}
        {trial.brief_summary && (
          <p className="text-xs text-slate-500 leading-relaxed line-clamp-2">
            {trial.brief_summary}
          </p>
        )}
      </div>

      {/* Expandable details */}
      <button
        onClick={() => setExpanded(!expanded)}
        className="w-full flex items-center justify-between px-4 py-2 border-t border-base-700/60 text-xs text-slate-600 hover:text-slate-400 transition-colors"
      >
        <span>
          {trial.locations.length > 0
            ? `${trial.locations.length} location${trial.locations.length > 1 ? "s" : ""}`
            : "No location data"
          }
          {trial.eligibility ? " · Eligibility criteria" : ""}
        </span>
        {expanded ? <ChevronUp className="w-3 h-3" /> : <ChevronDown className="w-3 h-3" />}
      </button>

      {expanded && (
        <div className="px-4 pb-4 space-y-3 border-t border-base-700/60 pt-3">
          {trial.locations.length > 0 && (
            <div>
              <p className="text-xs text-slate-500 flex items-center gap-1 mb-1.5">
                <MapPin className="w-3 h-3" /> Locations
              </p>
              {trial.locations.map((loc, i) => (
                <p key={i} className="text-xs text-slate-400">{loc}</p>
              ))}
            </div>
          )}
          {trial.eligibility && (
            <div>
              <p className="text-xs text-slate-500 mb-1.5">Eligibility Criteria</p>
              <p className="text-xs text-slate-400 leading-relaxed whitespace-pre-line">
                {trial.eligibility.slice(0, 400)}
                {trial.eligibility.length > 400 && "..."}
              </p>
            </div>
          )}
          <a
            href={trial.url}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1.5 text-xs text-teal-400 hover:text-teal-300 transition-colors"
          >
            View full trial on ClinicalTrials.gov <ExternalLink className="w-3 h-3" />
          </a>
        </div>
      )}
    </div>
  );
}

export default function TrialsPage() {
  const [query, setQuery] = useState("");
  const [maxResults, setMaxResults] = useState(8);
  const [result, setResult] = useState<TrialsResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [loadingMsg, setLoadingMsg] = useState("");

  const search = async (q?: string) => {
    const searchQuery = (q ?? query).trim();
    if (!searchQuery) { toast.error("Enter a search query"); return; }

    setLoading(true);
    setResult(null);
    if (q) setQuery(q);

    const msgs = [
      "Connecting to ClinicalTrials.gov...",
      "Searching 400,000+ trials...",
      "Parsing trial data...",
      "Generating AI summary...",
    ];
    let i = 0;
    setLoadingMsg(msgs[0]);
    const interval = setInterval(() => {
      i = (i + 1) % msgs.length;
      setLoadingMsg(msgs[i]);
    }, 1800);

    try {
      const res = await fetch(`${BASE}/api/v1/trials/search`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query: searchQuery, max_results: maxResults }),
      });
      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail ?? "Search failed");
      }
      const data: TrialsResult = await res.json();
      setResult(data);
      if (data.total_found === 0) toast("No trials found — try different terms", { icon: "🔍" });
    } catch (err: any) {
      toast.error(err.message);
    } finally {
      clearInterval(interval);
      setLoading(false);
    }
  };

  return (
    <div className="flex h-screen">
      <Sidebar />

      <div className="flex-1 overflow-y-auto">
        <div className="max-w-2xl mx-auto px-6 py-10 space-y-6 animate-fade-up">

          {/* Header */}
          <div>
            <div className="flex items-center gap-2.5 mb-2">
              <div className="w-8 h-8 rounded-xl bg-teal-500/10 border border-teal-500/20 flex items-center justify-center">
                <FlaskConical className="w-4 h-4 text-teal-400" />
              </div>
              <h1 className="font-display text-2xl text-white">Clinical Trial Finder</h1>
            </div>
            <p className="text-slate-500 text-sm leading-relaxed">
              Search 400,000+ active clinical trials from NIH ClinicalTrials.gov in real-time.
              Every result is live data — not AI training data with a knowledge cutoff.
            </p>
          </div>

          {/* vs ChatGPT banner */}
          <div className="glass rounded-xl px-4 py-3 flex items-center gap-3 border-teal-500/20">
            <Zap className="w-4 h-4 text-teal-400 flex-shrink-0" />
            <p className="text-xs text-slate-400">
              <span className="text-teal-400 font-medium">Live data advantage:</span>
              {" "}ChatGPT's trial knowledge is frozen at its training cutoff.
              This hits the NIH database right now — recruiting status, real NCT IDs, actual eligibility criteria.
            </p>
          </div>

          {/* Search */}
          <div className="glass rounded-2xl p-5 space-y-3">
            <div className="flex gap-3">
              <div className="flex-1 flex items-center gap-2 bg-base-800 border border-base-600 rounded-xl px-3 py-2.5 focus-within:border-teal-500/40 transition-colors">
                <Search className="w-4 h-4 text-slate-600 flex-shrink-0" />
                <input
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && search()}
                  placeholder="e.g. metformin type 2 diabetes elderly patients"
                  className="flex-1 bg-transparent text-sm text-slate-200 placeholder-slate-700 outline-none"
                />
              </div>
              <input
                type="number" min={1} max={20}
                value={maxResults}
                onChange={(e) => setMaxResults(+e.target.value)}
                className="w-14 bg-base-800 border border-base-600 rounded-xl px-2 py-2 text-sm text-slate-300 outline-none text-center"
                title="Max results"
              />
            </div>

            <button
              onClick={() => search()}
              disabled={loading || !query.trim()}
              className="w-full py-2.5 rounded-xl bg-teal-500/10 border border-teal-500/30 text-teal-400 text-sm font-medium hover:bg-teal-500/20 disabled:opacity-40 disabled:cursor-not-allowed transition-all flex items-center justify-center gap-2"
            >
              {loading
                ? <><Loader2 className="w-4 h-4 animate-spin" />{loadingMsg}</>
                : <><FlaskConical className="w-4 h-4" />Search ClinicalTrials.gov</>
              }
            </button>
          </div>

          {/* Example queries */}
          <div>
            <p className="text-xs text-slate-600 mb-2">Try these:</p>
            <div className="flex flex-wrap gap-2">
              {EXAMPLE_QUERIES.map((q) => (
                <button
                  key={q}
                  onClick={() => search(q)}
                  disabled={loading}
                  className="text-xs glass rounded-full px-3 py-1.5 text-slate-500 hover:text-teal-400 hover:border-teal-500/30 transition-all disabled:opacity-40"
                >
                  {q}
                </button>
              ))}
            </div>
          </div>

          {/* Results */}
          {result && (
            <div className="space-y-4 animate-fade-up">

              {/* Summary */}
              <div className="glass rounded-2xl p-5 space-y-3">
                <div className="flex items-center justify-between">
                  <p className="text-xs font-medium text-slate-400 uppercase tracking-wider">
                    AI Summary — {result.total_found} trials found
                  </p>
                  <span className="text-xs text-teal-500/60 font-mono">{result.source}</span>
                </div>
                <p className="text-sm text-slate-200 leading-relaxed">{result.summary}</p>

                {/* Search params used */}
                <div className="flex flex-wrap gap-2 pt-1">
                  {result.search_params.condition && (
                    <span className="text-xs text-slate-600 bg-base-700 px-2 py-0.5 rounded-full">
                      condition: {result.search_params.condition}
                    </span>
                  )}
                  {result.search_params.intervention && (
                    <span className="text-xs text-slate-600 bg-base-700 px-2 py-0.5 rounded-full">
                      intervention: {result.search_params.intervention}
                    </span>
                  )}
                </div>
              </div>

              {/* Live data note */}
              <p className="text-xs text-slate-700 text-center">{result.data_note}</p>

              {/* Trial cards */}
              {result.trials.map((trial) => (
                <TrialCard key={trial.nct_id} trial={trial} />
              ))}

              {result.trials.length === 0 && (
                <div className="text-center py-8">
                  <FlaskConical className="w-8 h-8 text-slate-700 mx-auto mb-3" />
                  <p className="text-slate-600 text-sm">No trials found for this query</p>
                  <p className="text-slate-700 text-xs mt-1">Try broader terms or different conditions</p>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
