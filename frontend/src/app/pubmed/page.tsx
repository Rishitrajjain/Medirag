// app/pubmed/page.tsx
"use client";
import { useState } from "react";
import { Search, Loader2, BookMarked, ExternalLink, PlusCircle, CheckCircle } from "lucide-react";
import toast from "react-hot-toast";

import { searchPubMed } from "@/lib/api";
import type { PubMedArticle } from "@/types";
import Sidebar from "@/components/ui/Sidebar";

export default function PubMedPage() {
  const [query, setQuery] = useState("");
  const [maxResults, setMaxResults] = useState(10);
  const [articles, setArticles] = useState<PubMedArticle[]>([]);
  const [loading, setLoading] = useState(false);
  const [ingesting, setIngesting] = useState(false);
  const [ingested, setIngested] = useState(false);

  const search = async () => {
    if (!query.trim()) return;
    setLoading(true);
    setArticles([]);
    setIngested(false);
    try {
      const res = await searchPubMed(query, maxResults, false);
      setArticles(res.articles);
      if (res.articles.length === 0) toast("No articles found for that query", { icon: "🔍" });
    } catch (err: any) {
      toast.error(err.message);
    } finally {
      setLoading(false);
    }
  };

  const ingestAll = async () => {
    if (!query.trim()) return;
    setIngesting(true);
    try {
      await searchPubMed(query, maxResults, true);
      setIngested(true);
      toast.success(`${articles.length} abstracts ingested into Qdrant`);
    } catch (err: any) {
      toast.error(err.message);
    } finally {
      setIngesting(false);
    }
  };

  return (
    <div className="flex h-screen">
      <Sidebar />

      <div className="flex-1 overflow-y-auto">
        <div className="max-w-2xl mx-auto px-6 py-10 space-y-6 animate-fade-up">
          <div>
            <h1 className="font-display text-2xl text-white">PubMed Live Search</h1>
            <p className="text-slate-500 text-sm mt-1">
              Search 35M+ medical articles via the free PubMed E-utilities API.
              Ingest abstracts directly into Qdrant for RAG queries.
            </p>
          </div>

          {/* Search bar */}
          <div className="glass rounded-2xl p-4 space-y-3">
            <div className="flex gap-3">
              <div className="flex-1 flex items-center gap-2 bg-base-800 border border-base-600 rounded-xl px-3 py-2 focus-within:border-teal-500/40 transition-colors">
                <Search className="w-4 h-4 text-slate-600 flex-shrink-0" />
                <input
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && search()}
                  placeholder="e.g. metformin type 2 diabetes CKD"
                  className="flex-1 bg-transparent text-sm text-slate-300 placeholder-slate-700 outline-none"
                />
              </div>
              <input
                type="number" min={1} max={50}
                value={maxResults}
                onChange={(e) => setMaxResults(+e.target.value)}
                className="w-16 bg-base-800 border border-base-600 rounded-xl px-3 py-2 text-sm text-slate-300 outline-none text-center"
                title="Max results"
              />
              <button
                onClick={search}
                disabled={loading || !query.trim()}
                className="px-4 py-2 rounded-xl bg-teal-500/10 border border-teal-500/30 text-teal-400 text-sm hover:bg-teal-500/20 disabled:opacity-40 transition-all flex items-center gap-2"
              >
                {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Search className="w-4 h-4" />}
                Search
              </button>
            </div>
          </div>

          {/* Results header + ingest button */}
          {articles.length > 0 && (
            <div className="flex items-center justify-between">
              <p className="text-xs text-slate-500">{articles.length} articles found</p>
              <button
                onClick={ingestAll}
                disabled={ingesting || ingested}
                className="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg bg-teal-500/10 border border-teal-500/30 text-teal-400 hover:bg-teal-500/20 disabled:opacity-50 transition-all"
              >
                {ingested
                  ? <><CheckCircle className="w-3.5 h-3.5" /> Ingested</>
                  : ingesting
                  ? <><Loader2 className="w-3.5 h-3.5 animate-spin" /> Ingesting...</>
                  : <><PlusCircle className="w-3.5 h-3.5" /> Ingest all into Qdrant</>
                }
              </button>
            </div>
          )}

          {/* Article list */}
          <div className="space-y-3">
            {articles.map((article) => (
              <div key={article.pmid} className="glass rounded-2xl p-5 space-y-2 hover:border-teal-500/20 transition-colors">
                <div className="flex items-start justify-between gap-3">
                  <p className="text-sm text-slate-200 font-medium leading-snug flex-1">
                    {article.title}
                  </p>
                  <a
                    href={article.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-slate-600 hover:text-teal-400 transition-colors flex-shrink-0 mt-0.5"
                  >
                    <ExternalLink className="w-4 h-4" />
                  </a>
                </div>

                {article.authors.length > 0 && (
                  <p className="text-xs text-slate-500">
                    {article.authors.slice(0, 3).join(", ")}
                    {article.authors.length > 3 && ` +${article.authors.length - 3} more`}
                    {article.published_date && <span className="text-slate-600"> · {article.published_date}</span>}
                  </p>
                )}

                <p className="text-xs text-slate-500 leading-relaxed line-clamp-3">
                  {article.abstract}
                </p>

                <div className="flex items-center gap-3">
                  <span className="text-[10px] font-mono text-slate-700">PMID {article.pmid}</span>
                  <a
                    href={article.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-[10px] text-teal-500/60 hover:text-teal-400 transition-colors"
                  >
                    View on PubMed →
                  </a>
                </div>
              </div>
            ))}
          </div>

          {/* Empty state */}
          {!loading && articles.length === 0 && (
            <div className="text-center py-12">
              <BookMarked className="w-8 h-8 text-slate-700 mx-auto mb-3" />
              <p className="text-slate-600 text-sm">Search PubMed to find medical literature</p>
              <p className="text-slate-700 text-xs mt-1">
                Try: "metformin diabetes", "aspirin cardiovascular", "sepsis treatment"
              </p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
