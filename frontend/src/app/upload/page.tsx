// app/upload/page.tsx
"use client";
import { useState, useCallback } from "react";
import { useDropzone } from "react-dropzone";
import { Upload, FileText, CheckCircle, XCircle, Loader2, Tag } from "lucide-react";
import toast from "react-hot-toast";
import clsx from "clsx";

import { ingestPDF } from "@/lib/api";
import { useStore } from "@/lib/store";
import Sidebar from "@/components/ui/Sidebar";

type UploadStatus = "idle" | "uploading" | "success" | "error";

interface FileState {
  file: File;
  status: UploadStatus;
  message: string;
  doc_id?: string;
  num_chunks?: number;
}

export default function UploadPage() {
  const [files, setFiles] = useState<FileState[]>([]);
  const [docType, setDocType] = useState("upload");
  const [conditions, setConditions] = useState("");
  const [drugs, setDrugs] = useState("");
  const { addDocument } = useStore();

  const onDrop = useCallback((accepted: File[]) => {
    const newFiles = accepted.map((f) => ({
      file: f, status: "idle" as UploadStatus, message: "Ready to upload",
    }));
    setFiles((prev) => [...prev, ...newFiles]);
  }, []);

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    accept: { "application/pdf": [".pdf"] },
    maxSize: 50 * 1024 * 1024,
    onDropRejected: () => toast.error("Only PDFs under 50MB are accepted"),
  });

  const uploadAll = async () => {
    const pending = files.filter((f) => f.status === "idle");
    if (pending.length === 0) return;

    for (const fileState of pending) {
      // Set uploading
      setFiles((prev) =>
        prev.map((f) =>
          f.file === fileState.file
            ? { ...f, status: "uploading", message: "Uploading & indexing..." }
            : f
        )
      );

      try {
        const result = await ingestPDF(fileState.file, docType, conditions, drugs);

        setFiles((prev) =>
          prev.map((f) =>
            f.file === fileState.file
              ? {
                  ...f, status: "success",
                  message: `${result.num_chunks} chunks indexed`,
                  doc_id: result.doc_id,
                  num_chunks: result.num_chunks,
                }
              : f
          )
        );

        addDocument({
          doc_id: result.doc_id,
          filename: result.filename,
          num_chunks: result.num_chunks,
          uploaded_at: new Date().toISOString(),
        });

        toast.success(`${fileState.file.name} indexed successfully`);
      } catch (err: any) {
        setFiles((prev) =>
          prev.map((f) =>
            f.file === fileState.file
              ? { ...f, status: "error", message: err.message }
              : f
          )
        );
        toast.error(`Failed: ${fileState.file.name}`);
      }
    }
  };

  const removeFile = (file: File) =>
    setFiles((prev) => prev.filter((f) => f.file !== file));

  const pendingCount = files.filter((f) => f.status === "idle").length;

  return (
    <div className="flex h-screen">
      <Sidebar />

      <div className="flex-1 overflow-y-auto">
        <div className="max-w-2xl mx-auto px-6 py-10 space-y-8 animate-fade-up">
          <div>
            <h1 className="font-display text-2xl text-white">Upload Documents</h1>
            <p className="text-slate-500 text-sm mt-1">
              PDF files are parsed, chunked into 512-token segments, embedded, and stored in Qdrant.
            </p>
          </div>

          {/* Dropzone */}
          <div
            {...getRootProps()}
            className={clsx(
              "relative rounded-2xl border-2 border-dashed px-8 py-12 text-center cursor-pointer transition-all duration-200",
              isDragActive
                ? "border-teal-400/60 bg-teal-500/5"
                : "border-base-600 hover:border-teal-500/40 hover:bg-base-800/40"
            )}
          >
            <input {...getInputProps()} />
            <Upload className="w-8 h-8 text-teal-400/60 mx-auto mb-3" />
            <p className="text-slate-300 text-sm font-medium">
              {isDragActive ? "Drop PDFs here" : "Drag & drop PDFs, or click to browse"}
            </p>
            <p className="text-slate-600 text-xs mt-1">Maximum 50MB per file</p>
          </div>

          {/* Metadata */}
          <div className="glass rounded-2xl p-5 space-y-4">
            <p className="text-sm font-medium text-slate-300 flex items-center gap-2">
              <Tag className="w-4 h-4 text-teal-400" /> Document Metadata
              <span className="text-slate-600 font-normal text-xs">(optional — improves filtering)</span>
            </p>

            <div className="grid grid-cols-3 gap-3">
              <div>
                <label className="text-xs text-slate-500 mb-1.5 block">Document Type</label>
                <select
                  value={docType}
                  onChange={(e) => setDocType(e.target.value)}
                  className="w-full bg-base-800 border border-base-600 rounded-xl px-3 py-2 text-sm text-slate-300 outline-none focus:border-teal-500/40"
                >
                  <option value="upload">Upload</option>
                  <option value="guideline">Clinical Guideline</option>
                  <option value="fda_label">FDA Drug Label</option>
                  <option value="pubmed">PubMed Abstract</option>
                  <option value="textbook">Textbook</option>
                </select>
              </div>
              <div>
                <label className="text-xs text-slate-500 mb-1.5 block">Conditions</label>
                <input
                  value={conditions}
                  onChange={(e) => setConditions(e.target.value)}
                  placeholder="diabetes, hypertension"
                  className="w-full bg-base-800 border border-base-600 rounded-xl px-3 py-2 text-sm text-slate-300 placeholder-slate-700 outline-none focus:border-teal-500/40"
                />
              </div>
              <div>
                <label className="text-xs text-slate-500 mb-1.5 block">Drugs</label>
                <input
                  value={drugs}
                  onChange={(e) => setDrugs(e.target.value)}
                  placeholder="metformin, aspirin"
                  className="w-full bg-base-800 border border-base-600 rounded-xl px-3 py-2 text-sm text-slate-300 placeholder-slate-700 outline-none focus:border-teal-500/40"
                />
              </div>
            </div>
          </div>

          {/* File list */}
          {files.length > 0 && (
            <div className="space-y-2">
              {files.map((fs, i) => (
                <div key={i} className="glass rounded-xl flex items-center gap-3 px-4 py-3">
                  <FileText className="w-4 h-4 text-slate-500 flex-shrink-0" />
                  <div className="flex-1 min-w-0">
                    <p className="text-sm text-slate-300 truncate">{fs.file.name}</p>
                    <p className={clsx("text-xs mt-0.5",
                      fs.status === "success" ? "text-teal-400" :
                      fs.status === "error"   ? "text-red-400"  :
                      fs.status === "uploading" ? "text-amber-400" :
                      "text-slate-600"
                    )}>
                      {fs.message}
                    </p>
                  </div>
                  <span className="text-xs text-slate-600">
                    {(fs.file.size / 1024 / 1024).toFixed(1)}MB
                  </span>
                  {fs.status === "idle" && (
                    <button onClick={() => removeFile(fs.file)} className="text-slate-600 hover:text-red-400 transition-colors">
                      <XCircle className="w-4 h-4" />
                    </button>
                  )}
                  {fs.status === "uploading" && <Loader2 className="w-4 h-4 text-amber-400 animate-spin" />}
                  {fs.status === "success"   && <CheckCircle className="w-4 h-4 text-teal-400" />}
                  {fs.status === "error"     && <XCircle className="w-4 h-4 text-red-400" />}
                </div>
              ))}
            </div>
          )}

          {/* Upload button */}
          {pendingCount > 0 && (
            <button
              onClick={uploadAll}
              className="w-full py-3 rounded-2xl bg-teal-500/10 border border-teal-500/30 text-teal-400 text-sm font-medium hover:bg-teal-500/20 transition-all"
            >
              Index {pendingCount} file{pendingCount > 1 ? "s" : ""}
            </button>
          )}

          {/* How it works */}
          <div className="glass rounded-2xl p-5">
            <p className="text-xs font-medium text-slate-400 mb-3">What happens when you upload</p>
            <ol className="space-y-2 text-xs text-slate-500">
              {[
                "PyMuPDF extracts text page-by-page, preserving page numbers for citations",
                "SentenceSplitter cuts text into 512-token chunks with 50-token overlap",
                "OpenAI text-embedding-3-small converts each chunk to a 1536-dim vector",
                "Vectors + metadata (filename, page, tags) are stored in Qdrant",
                "Document appears in the sidebar — select it to scope chat queries to it",
              ].map((step, i) => (
                <li key={i} className="flex gap-2.5">
                  <span className="w-4 h-4 rounded-full bg-teal-500/10 border border-teal-500/20 text-teal-400 text-[10px] flex items-center justify-center flex-shrink-0 mt-0.5">
                    {i + 1}
                  </span>
                  {step}
                </li>
              ))}
            </ol>
          </div>
        </div>
      </div>
    </div>
  );
}
