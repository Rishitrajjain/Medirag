"""
models/schemas.py
-----------------
All Pydantic models (request bodies + response shapes).
FastAPI uses these for automatic validation AND for OpenAPI docs generation.
"""
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field


# ── Document Ingestion ────────────────────────────────────────────────────────

class IngestResponse(BaseModel):
    """Returned after a document is uploaded and indexed."""
    doc_id: str
    filename: str
    num_chunks: int
    message: str


class DocumentMeta(BaseModel):
    """Metadata stored alongside each chunk in Qdrant."""
    doc_id: str
    filename: str
    doc_type: str          # "fda_label" | "pubmed" | "guideline" | "upload"
    conditions: list[str] = []
    drugs: list[str] = []
    page: Optional[int] = None
    source_url: Optional[str] = None
    uploaded_at: datetime = Field(default_factory=datetime.utcnow)


# ── Query / Chat ──────────────────────────────────────────────────────────────

class QueryRequest(BaseModel):
    """What the frontend sends when the user asks a question."""
    question: str = Field(..., min_length=3, max_length=1000)
    doc_ids: Optional[list[str]] = None    # filter to specific docs; None = search all
    conversation_id: Optional[str] = None  # for multi-turn memory
    top_k: int = Field(default=4, ge=1, le=10)


class SourceChunk(BaseModel):
    """A single retrieved chunk shown as a citation in the UI."""
    text: str
    doc_id: str
    filename: str
    page: Optional[int]
    score: float           # reranker score (0–1, higher = more relevant)
    doc_type: str


class QueryResponse(BaseModel):
    """Full response returned to the frontend."""
    answer: str
    sources: list[SourceChunk]
    conversation_id: str
    is_uncertain: bool     # True if the LLM flagged insufficient context
    latency_ms: int


# ── Quiz ──────────────────────────────────────────────────────────────────────

class QuizRequest(BaseModel):
    doc_id: str
    num_questions: int = Field(default=5, ge=1, le=20)
    difficulty: str = "medium"   # easy | medium | hard


class QuizOption(BaseModel):
    label: str    # "A", "B", "C", "D"
    text: str


class QuizQuestion(BaseModel):
    question: str
    options: list[QuizOption]
    correct_label: str
    explanation: str    # why the correct answer is right — grounded in source text


class QuizResponse(BaseModel):
    doc_id: str
    questions: list[QuizQuestion]


# ── PubMed Live Search ────────────────────────────────────────────────────────

class PubMedSearchRequest(BaseModel):
    query: str
    max_results: int = Field(default=10, ge=1, le=50)
    ingest: bool = False    # if True, also embed the results into Qdrant


class PubMedArticle(BaseModel):
    pmid: str
    title: str
    abstract: str
    authors: list[str]
    published_date: Optional[str]
    url: str


class PubMedSearchResponse(BaseModel):
    query: str
    articles: list[PubMedArticle]
    ingested: bool
