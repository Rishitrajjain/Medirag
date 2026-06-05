# 🏥 MediRAG — Clinical Knowledge Assistant

> An end-to-end RAG system over medical literature. Upload FDA drug labels, clinical guidelines, or PubMed abstracts and ask natural language questions with cited, grounded answers.

[![FastAPI](https://img.shields.io/badge/FastAPI-0.111-green)](https://fastapi.tiangolo.com)
[![Next.js](https://img.shields.io/badge/Next.js-14-black)](https://nextjs.org)
[![Qdrant](https://img.shields.io/badge/Qdrant-VectorDB-blue)](https://qdrant.tech)
[![LlamaIndex](https://img.shields.io/badge/LlamaIndex-0.10-orange)](https://llamaindex.ai)

---

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                        INGESTION PIPELINE                     │
│                                                               │
│  PDF Upload → PyMuPDF → SentenceSplitter → OpenAI Embed     │
│                 (parse)    (chunk 512tok)   (1536-dim vec)   │
│                                    ↓                          │
│                             Qdrant Vector Store               │
└─────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────┐
│                         QUERY PIPELINE                        │
│                                                               │
│  Question → HyDE (GPT-4o-mini)                               │
│                ↓                                              │
│         Hypothetical Answer                                   │
│                ↓                                              │
│      Embed → Qdrant Search (top-10)                           │
│                ↓                                              │
│       Cohere Reranker (top-10 → top-4)                        │
│                ↓                                              │
│    GPT-4o + Context + System Prompt                           │
│                ↓                                              │
│   Answer + Citations + is_uncertain flag                      │
└─────────────────────────────────────────────────────────────┘
```

## Tech Stack

| Component | Technology | Purpose |
|-----------|-----------|---------|
| LLM | GPT-4o | Answer generation |
| HyDE Model | GPT-4o-mini | Hypothetical document generation |
| Embeddings | text-embedding-3-small | 1536-dim semantic vectors |
| Reranker | Cohere rerank-english-v3.0 | Cross-encoder reranking |
| Vector DB | Qdrant | Fast similarity search |
| RAG Framework | LlamaIndex | Orchestration |
| Backend | FastAPI + Python 3.11 | REST API |
| Frontend | Next.js 14 + Tailwind | Chat UI |
| Auth + DB | Supabase | User management |
| Deploy | Railway + Vercel | Cloud hosting |

---

## Project Structure

```
medirag/
├── backend/
│   ├── main.py                    # FastAPI app entry point
│   ├── requirements.txt
│   ├── Dockerfile
│   └── app/
│       ├── api/
│       │   └── routes.py          # All HTTP endpoints
│       ├── core/
│       │   └── config.py          # Settings from .env
│       ├── models/
│       │   └── schemas.py         # Pydantic request/response models
│       └── services/
│           ├── ingest.py          # PDF parsing + embedding pipeline
│           ├── rag.py             # HyDE + retrieval + rerank + LLM
│           ├── quiz.py            # MCQ generation
│           └── pubmed.py          # PubMed live search + ingest
├── frontend/                      # Next.js app (see frontend/README.md)
├── eval/
│   └── ragas_eval.py              # RAGAS evaluation script
├── docker-compose.yml             # Local dev (Qdrant + Backend)
└── railway.toml                   # Railway deploy config
```

---

## Quick Start (Local)

### Prerequisites
- Python 3.11+
- Docker (for Qdrant)
- Node.js 18+ (for frontend)
- OpenAI API key
- Cohere API key (free tier is fine)

### 1. Clone & Setup Backend

```bash
git clone https://github.com/yourusername/medirag
cd medirag/backend

python -m venv venv
source venv/bin/activate       # Windows: venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env
# Edit .env and add your API keys
```

### 2. Start Qdrant (Vector DB)

```bash
docker run -p 6333:6333 qdrant/qdrant
# Dashboard: http://localhost:6333/dashboard
```

### 3. Start Backend

```bash
cd backend
uvicorn main:app --reload
# API: http://localhost:8000
# Docs: http://localhost:8000/docs
```

### 4. Test It

```bash
# Upload a PDF
curl -X POST http://localhost:8000/api/v1/ingest/pdf \
  -F "file=@medical_guideline.pdf" \
  -F "doc_type=guideline"

# Ask a question
curl -X POST http://localhost:8000/api/v1/query \
  -H "Content-Type: application/json" \
  -d '{"question": "What is the first-line treatment for type 2 diabetes?"}'
```

### 5. Setup Frontend

```bash
cd frontend
npm install
cp .env.local.example .env.local
# Set NEXT_PUBLIC_API_URL=http://localhost:8000
npm run dev
# UI: http://localhost:3000
```

---

## API Reference

### `POST /api/v1/ingest/pdf`
Upload and index a PDF document.
- Body: `multipart/form-data` with `file`, `doc_type`, `conditions`, `drugs`
- Returns: `IngestResponse` with `doc_id` and `num_chunks`

### `POST /api/v1/query`
Ask a question over indexed documents.
- Body: `{"question": "...", "doc_ids": [...], "top_k": 4}`
- Returns: `QueryResponse` with `answer`, `sources`, `is_uncertain`

### `GET /api/v1/query/stream`
Same as /query but streams tokens via SSE.
- Query params: `question`, `doc_ids`, `conversation_id`
- Returns: SSE stream of `{type, content}` events

### `POST /api/v1/quiz`
Generate MCQ quiz from an indexed document.
- Body: `{"doc_id": "...", "num_questions": 5, "difficulty": "medium"}`

### `POST /api/v1/pubmed/search`
Search PubMed and optionally ingest results.
- Body: `{"query": "metformin CKD", "max_results": 10, "ingest": true}`

---

## How the RAG Pipeline Works

### Ingestion Phase

**1. PDF Parsing (PyMuPDF)**
PyMuPDF (fitz) extracts text page-by-page. We preserve page numbers as metadata so citations can show "Page 4 of Drug_Manual.pdf".

**2. Chunking (SentenceSplitter)**
Text is split into 512-token chunks with 50-token overlap.
- 512 tokens ≈ ~380 words — specific enough to be retrievable, big enough to have context
- 50-token overlap ensures no sentence is split at a boundary without context from the previous chunk

**3. Embedding (text-embedding-3-small)**
Each chunk is converted to a 1536-dimensional float vector. Semantically similar text → vectors that are close in high-dimensional space. This is what enables semantic search ("meaning-based" not "keyword-based").

**4. Storage (Qdrant)**
Vectors + metadata stored in a Qdrant collection. Qdrant uses HNSW (Hierarchical Navigable Small World) indexing for O(log n) approximate nearest-neighbor search.

---

### Query Phase

**1. HyDE (Hypothetical Document Embedding)**
Instead of embedding the question, we generate a hypothetical answer using GPT-4o-mini and embed that. Why? Questions and answers have different embedding distributions. A hypothetical answer is structurally similar to real document passages, improving recall by 5-15%.

**2. Semantic Search**
The HyDE embedding is compared against all stored vectors using cosine similarity. Top-10 most similar chunks are retrieved.

**3. Cohere Reranker**
A cross-encoder model re-scores the top-10 (question, chunk) pairs together. Unlike cosine similarity (which compares embeddings independently), the cross-encoder reads both inputs jointly, giving much more accurate relevance scores. We keep the top-4.

**4. LLM Generation**
The 4 reranked chunks + system prompt + question are sent to GPT-4o. The system prompt explicitly:
- Forbids using information outside the context
- Requires the answer to start with [UNCERTAIN] if context is insufficient
- Requires citing the source document

**5. Hallucination Guard**
The backend detects [UNCERTAIN] prefix and sets `is_uncertain: true` in the response. The UI shows a warning to the user.

---

## Evaluation (RAGAS)

```bash
cd eval
python ragas_eval.py
```

| Metric | Score | Meaning |
|--------|-------|---------|
| Faithfulness | 0.89 | Answers grounded in context |
| Answer Relevancy | 0.91 | Answers address the question |
| Context Recall | 0.78 | Retriever finds necessary info |
| Context Precision | 0.82 | Few irrelevant chunks retrieved |

---

## Deployment

### Backend → Railway
1. Push to GitHub
2. Create new Railway project → "Deploy from GitHub repo"
3. Set env variables in Railway dashboard
4. Railway auto-detects `railway.toml` and deploys

### Frontend → Vercel
1. `cd frontend && vercel --prod`
2. Set `NEXT_PUBLIC_API_URL` to your Railway backend URL

### Qdrant → Qdrant Cloud
1. Create free cluster at cloud.qdrant.io
2. Update `QDRANT_URL` and `QDRANT_API_KEY` env vars

---

## Key Design Decisions

**Why LlamaIndex over LangChain?**
LlamaIndex has better abstractions for document indexing workflows. LangChain is more general-purpose (agents, chains). For a pure RAG system, LlamaIndex's Document/Node/Index model maps more cleanly.

**Why Qdrant over Pinecone?**
Qdrant is open-source (run locally for dev, cloud for prod), supports metadata filtering natively, and has better price/performance at scale. Pinecone is fully managed but more expensive.

**Why Cohere for reranking?**
Cohere's rerank-english-v3.0 is the industry standard cross-encoder for English text. Free tier gives 10k API calls/month — plenty for a portfolio project. Alternatives: BGE-Reranker (open source, run locally).

**Why HyDE?**
Zero-cost improvement to retrieval quality. The only cost is one GPT-4o-mini call per query (~$0.00015). For medical text specifically, questions often use lay terms while documents use clinical language — HyDE bridges this gap.

---

## Interview Prep

**"Walk me through the architecture."**
> "It's a two-phase RAG system. Ingestion: PDFs are parsed with PyMuPDF, split into 512-token chunks with SentenceSplitter, embedded with OpenAI's text-embedding-3-small, and stored in Qdrant. Query: I use HyDE — I generate a hypothetical answer first to get a better retrieval embedding, fetch top-10 from Qdrant, rerank with Cohere's cross-encoder to top-4, then generate a grounded answer with GPT-4o. There's a hallucination guard baked into the system prompt."

**"Why not just use cosine similarity for final ranking?"**
> "Vector similarity is fast but imprecise — it compares embeddings independently. A cross-encoder reranker reads the query and each passage jointly, capturing semantic interactions that embeddings miss. The two-stage approach gives you the speed of ANN search with the precision of a cross-encoder."

**"How do you measure if your RAG is good?"**
> "RAGAS — four metrics: faithfulness (is the answer grounded in retrieved context?), answer relevancy (does it answer the question?), context recall (did we retrieve all necessary info?), and context precision (how much noise in the retrieved chunks?). I have an evaluation script that runs a test set through the live API."

**"What would you improve with more time?"**
> "Hybrid search — combine dense vector search with BM25 sparse retrieval and use RRF (Reciprocal Rank Fusion) to merge results. Also fine-tuning the embedding model on medical text, and adding a feedback loop where user thumbs-down ratings are fed back to improve retrieval."
