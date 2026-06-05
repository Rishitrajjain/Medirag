// app/quiz/page.tsx
"use client";
import { useState } from "react";
import { BookOpen, Loader2, CheckCircle, XCircle, ChevronDown, ChevronUp } from "lucide-react";
import toast from "react-hot-toast";
import clsx from "clsx";

import { generateQuiz } from "@/lib/api";
import { useStore } from "@/lib/store";
import type { QuizQuestion } from "@/types";
import Sidebar from "@/components/ui/Sidebar";

export default function QuizPage() {
  const { documents } = useStore();
  const [selectedDocId, setSelectedDocId] = useState("");
  const [numQuestions, setNumQuestions] = useState(5);
  const [difficulty, setDifficulty] = useState("medium");
  const [questions, setQuestions] = useState<QuizQuestion[]>([]);
  const [answers, setAnswers] = useState<Record<number, string>>({});
  const [submitted, setSubmitted] = useState(false);
  const [loading, setLoading] = useState(false);
  const [expandedExp, setExpandedExp] = useState<Record<number, boolean>>({});

  const generateQuizHandler = async () => {
    if (!selectedDocId) { toast.error("Select a document first"); return; }
    setLoading(true);
    setQuestions([]);
    setAnswers({});
    setSubmitted(false);
    try {
      const result = await generateQuiz({ doc_id: selectedDocId, num_questions: numQuestions, difficulty });
      setQuestions(result.questions);
    } catch (err: any) {
      toast.error(err.message);
    } finally {
      setLoading(false);
    }
  };

  const score = submitted
    ? questions.filter((q, i) => answers[i] === q.correct_label).length
    : 0;

  return (
    <div className="flex h-screen">
      <Sidebar />

      <div className="flex-1 overflow-y-auto">
        <div className="max-w-2xl mx-auto px-6 py-10 space-y-6 animate-fade-up">
          <div>
            <h1 className="font-display text-2xl text-white">Quiz Generator</h1>
            <p className="text-slate-500 text-sm mt-1">
              Generate MCQ quizzes from your indexed documents. Questions are grounded in the source text.
            </p>
          </div>

          {/* Config */}
          <div className="glass rounded-2xl p-5 space-y-4">
            <div className="grid grid-cols-3 gap-3">
              <div className="col-span-3">
                <label className="text-xs text-slate-500 mb-1.5 block">Document</label>
                <select
                  value={selectedDocId}
                  onChange={(e) => setSelectedDocId(e.target.value)}
                  className="w-full bg-base-800 border border-base-600 rounded-xl px-3 py-2 text-sm text-slate-300 outline-none focus:border-teal-500/40"
                >
                  <option value="">Select a document...</option>
                  {documents.map((d) => (
                    <option key={d.doc_id} value={d.doc_id}>{d.filename}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="text-xs text-slate-500 mb-1.5 block">Questions</label>
                <input
                  type="number" min={1} max={20}
                  value={numQuestions}
                  onChange={(e) => setNumQuestions(+e.target.value)}
                  className="w-full bg-base-800 border border-base-600 rounded-xl px-3 py-2 text-sm text-slate-300 outline-none focus:border-teal-500/40"
                />
              </div>
              <div className="col-span-2">
                <label className="text-xs text-slate-500 mb-1.5 block">Difficulty</label>
                <div className="flex gap-2">
                  {["easy", "medium", "hard"].map((d) => (
                    <button
                      key={d}
                      onClick={() => setDifficulty(d)}
                      className={clsx(
                        "flex-1 py-2 rounded-xl text-xs font-medium transition-all capitalize border",
                        difficulty === d
                          ? "bg-teal-500/10 border-teal-500/30 text-teal-400"
                          : "border-base-600 text-slate-500 hover:text-slate-300"
                      )}
                    >
                      {d}
                    </button>
                  ))}
                </div>
              </div>
            </div>

            <button
              onClick={generateQuizHandler}
              disabled={loading || !selectedDocId}
              className="w-full py-2.5 rounded-xl bg-teal-500/10 border border-teal-500/30 text-teal-400 text-sm font-medium hover:bg-teal-500/20 disabled:opacity-40 disabled:cursor-not-allowed transition-all flex items-center justify-center gap-2"
            >
              {loading ? <><Loader2 className="w-4 h-4 animate-spin" /> Generating...</> : <><BookOpen className="w-4 h-4" /> Generate Quiz</>}
            </button>
          </div>

          {/* Score banner */}
          {submitted && (
            <div className={clsx(
              "rounded-2xl px-5 py-4 flex items-center justify-between animate-fade-up",
              score === questions.length ? "bg-teal-500/10 border border-teal-500/30" : "bg-amber-500/5 border border-amber-500/20"
            )}>
              <span className="text-sm font-medium text-slate-300">Your Score</span>
              <span className={clsx("font-display text-3xl", score === questions.length ? "text-teal-400" : "text-amber-400")}>
                {score}/{questions.length}
              </span>
            </div>
          )}

          {/* Questions */}
          {questions.map((q, qi) => {
            const chosen = answers[qi];
            const isCorrect = chosen === q.correct_label;
            return (
              <div key={qi} className="glass rounded-2xl p-5 space-y-3 animate-fade-up">
                <p className="text-sm text-slate-200 font-medium leading-relaxed">
                  <span className="text-teal-400 font-mono text-xs mr-2">Q{qi + 1}</span>
                  {q.question}
                </p>

                <div className="space-y-2">
                  {q.options.map((opt) => {
                    const picked = chosen === opt.label;
                    const correct = opt.label === q.correct_label;
                    return (
                      <button
                        key={opt.label}
                        onClick={() => !submitted && setAnswers((a) => ({ ...a, [qi]: opt.label }))}
                        disabled={submitted}
                        className={clsx(
                          "w-full flex items-center gap-3 px-4 py-2.5 rounded-xl text-sm text-left transition-all border",
                          submitted && correct   ? "bg-teal-500/10 border-teal-500/30 text-teal-300" :
                          submitted && picked    ? "bg-red-500/10 border-red-500/30 text-red-300"   :
                          !submitted && picked   ? "bg-teal-500/10 border-teal-500/30 text-teal-300" :
                          "border-base-600 text-slate-400 hover:border-base-500 hover:text-slate-300"
                        )}
                      >
                        <span className="w-5 h-5 rounded-full border border-current flex items-center justify-center text-[10px] font-mono flex-shrink-0">
                          {opt.label}
                        </span>
                        {opt.text}
                        {submitted && correct && <CheckCircle className="w-3.5 h-3.5 text-teal-400 ml-auto" />}
                        {submitted && picked && !correct && <XCircle className="w-3.5 h-3.5 text-red-400 ml-auto" />}
                      </button>
                    );
                  })}
                </div>

                {/* Explanation toggle */}
                {submitted && (
                  <div>
                    <button
                      onClick={() => setExpandedExp((e) => ({ ...e, [qi]: !e[qi] }))}
                      className="flex items-center gap-1.5 text-xs text-slate-500 hover:text-teal-400 transition-colors"
                    >
                      {expandedExp[qi] ? <ChevronUp className="w-3 h-3" /> : <ChevronDown className="w-3 h-3" />}
                      Explanation
                    </button>
                    {expandedExp[qi] && (
                      <p className="text-xs text-slate-500 mt-1.5 leading-relaxed border-l-2 border-teal-500/30 pl-3">
                        {q.explanation}
                      </p>
                    )}
                  </div>
                )}
              </div>
            );
          })}

          {/* Submit */}
          {questions.length > 0 && !submitted && (
            <button
              onClick={() => setSubmitted(true)}
              disabled={Object.keys(answers).length < questions.length}
              className="w-full py-3 rounded-2xl bg-teal-500/10 border border-teal-500/30 text-teal-400 text-sm font-medium hover:bg-teal-500/20 disabled:opacity-40 disabled:cursor-not-allowed transition-all"
            >
              Submit ({Object.keys(answers).length}/{questions.length} answered)
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
