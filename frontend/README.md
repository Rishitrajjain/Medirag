# MediRAG Frontend

Next.js 14 frontend for MediRAG. Chat UI with streaming, document upload, quiz generator, and PubMed search.

## Stack

- **Next.js 14** (App Router)
- **Tailwind CSS** — utility-first styling
- **Zustand** — global state (documents, chat messages)
- **react-dropzone** — drag-and-drop file upload
- **react-markdown** — render LLM answers as formatted markdown
- **react-hot-toast** — notifications

## Project Structure

```
src/
├── app/
│   ├── layout.tsx        # Root layout — fonts, Toaster
│   ├── globals.css       # Design tokens, base styles
│   ├── page.tsx          # Home / nav landing
│   ├── chat/page.tsx     # Main RAG chat with SSE streaming
│   ├── upload/page.tsx   # Drag-and-drop PDF ingestion
│   ├── quiz/page.tsx     # MCQ quiz generator
│   └── pubmed/page.tsx   # PubMed live search + ingest
├── components/
│   └── ui/
│       └── Sidebar.tsx   # Navigation + document list
├── lib/
│   ├── api.ts            # All backend API calls
│   └── store.ts          # Zustand global state
└── types/
    └── index.ts          # TypeScript types (mirrors backend schemas)
```

## Setup

```bash
npm install
cp .env.local.example .env.local
# Set NEXT_PUBLIC_API_URL to your backend URL (default: http://localhost:8000)
npm run dev
```

## Key Concepts

### SSE Streaming (chat/page.tsx)
The chat uses Server-Sent Events to stream tokens from the backend.
`api.ts::streamQuery` opens a fetch connection and reads the ReadableStream
line by line, parsing `data: <json>` events. Each token is appended to the
Zustand message store, causing React to re-render only the affected message.

### Zustand Store (lib/store.ts)
Global state for documents and chat. `persist` middleware saves the documents
list to localStorage so they survive page refresh. Chat is not persisted
(it's session-based). `appendToken` is the key function — it updates a
single message by ID without replacing the whole messages array.

### Document Filtering (Sidebar.tsx)
Clicking a document in the sidebar calls `toggleDocSelection`. Selected
doc_ids are passed as `?doc_ids=...` to the stream endpoint, which filters
Qdrant search to only those documents.

## Deploy to Vercel

```bash
vercel --prod
# Set NEXT_PUBLIC_API_URL in Vercel environment variables
```
