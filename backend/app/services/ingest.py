"""
services/ingest.py
------------------
Ingestion pipeline — supports both OpenAI and Cohere embeddings.
Set EMBEDDING_PROVIDER=cohere in .env to use free Cohere embeddings.

Cohere embed-english-v3.0 is FREE up to 1000 API calls/minute.
Vector dimension is 1024 (vs 1536 for OpenAI) — we update Qdrant accordingly.
"""
import uuid
import logging
from pathlib import Path
from typing import Optional

from pypdf import PdfReader
from llama_index.core import Document
from llama_index.core.node_parser import SentenceSplitter
from llama_index.core import VectorStoreIndex, StorageContext
from llama_index.vector_stores.qdrant import QdrantVectorStore
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams

from app.core.config import settings
from app.models.schemas import IngestResponse

logger = logging.getLogger(__name__)


def get_qdrant_client() -> QdrantClient:
    if settings.qdrant_api_key:
        return QdrantClient(url=settings.qdrant_url, api_key=settings.qdrant_api_key)
    return QdrantClient(url=settings.qdrant_url)


def get_embedding_model():
    """
    Returns the appropriate embedding model based on EMBEDDING_PROVIDER setting.

    Cohere: free tier, 1024-dim vectors, embed-english-v3.0
    OpenAI: paid, 1536-dim vectors, text-embedding-3-small
    """
    if settings.embedding_provider == "cohere":
        from llama_index.embeddings.cohere import CohereEmbedding
        logger.info("Using Cohere embeddings (free tier)")
        return CohereEmbedding(
            cohere_api_key=settings.cohere_api_key,
            model_name="embed-english-v3.0",
            input_type="search_document",
        )
    else:
        from llama_index.embeddings.openai import OpenAIEmbedding
        logger.info("Using OpenAI embeddings")
        return OpenAIEmbedding(
            model=settings.openai_embedding_model,
            api_key=settings.openai_api_key,
        )


def get_vector_dim() -> int:
    """Cohere embed-english-v3.0 = 1024 dims, OpenAI text-embedding-3-small = 1536 dims."""
    return 1024 if settings.embedding_provider == "cohere" else 1536


def ensure_collection_exists(client: QdrantClient) -> None:
    existing = [c.name for c in client.get_collections().collections]
    if settings.qdrant_collection not in existing:
        client.create_collection(
            collection_name=settings.qdrant_collection,
            vectors_config=VectorParams(size=get_vector_dim(), distance=Distance.COSINE),
        )
        logger.info(f"Created Qdrant collection: {settings.qdrant_collection}")


def parse_pdf(file_path: str) -> list[dict]:
    """Extract text page-by-page using pypdf."""
    reader = PdfReader(file_path)
    pages = []
    for page_num, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        text = text.strip()
        if text:
            pages.append({"text": text, "page": page_num})
    logger.info(f"Parsed {len(pages)} pages from {file_path}")
    return pages


def build_llama_documents(
    pages: list[dict],
    doc_id: str,
    filename: str,
    doc_type: str,
    conditions: list[str],
    drugs: list[str],
) -> list[Document]:
    docs = []
    for page_data in pages:
        docs.append(Document(
            text=page_data["text"],
            metadata={
                "doc_id": doc_id,
                "filename": filename,
                "doc_type": doc_type,
                "conditions": conditions,
                "drugs": drugs,
                "page": page_data["page"],
            },
            excluded_embed_metadata_keys=["doc_id"],
        ))
    return docs


def chunk_and_index(documents: list[Document], qdrant_client: QdrantClient) -> int:
    splitter = SentenceSplitter(
        chunk_size=settings.chunk_size,
        chunk_overlap=settings.chunk_overlap,
    )
    embed_model = get_embedding_model()
    vector_store = QdrantVectorStore(
        client=qdrant_client,
        collection_name=settings.qdrant_collection,
    )
    storage_context = StorageContext.from_defaults(vector_store=vector_store)
    VectorStoreIndex.from_documents(
        documents,
        storage_context=storage_context,
        embed_model=embed_model,
        transformations=[splitter],
        show_progress=True,
    )
    nodes = splitter.get_nodes_from_documents(documents)
    return len(nodes)


async def ingest_pdf(
    file_path: str,
    filename: str,
    doc_type: str = "upload",
    conditions: Optional[list[str]] = None,
    drugs: Optional[list[str]] = None,
) -> IngestResponse:
    doc_id = str(uuid.uuid4())
    conditions = conditions or []
    drugs = drugs or []
    logger.info(f"Starting ingestion: {filename} (doc_id={doc_id})")
    pages = parse_pdf(file_path)
    if not pages:
        raise ValueError(f"Could not extract text from {filename}.")
    documents = build_llama_documents(pages, doc_id, filename, doc_type, conditions, drugs)
    client = get_qdrant_client()
    ensure_collection_exists(client)
    num_chunks = chunk_and_index(documents, client)
    logger.info(f"Ingestion complete: {num_chunks} chunks stored for {filename}")
    return IngestResponse(
        doc_id=doc_id,
        filename=filename,
        num_chunks=num_chunks,
        message=f"Successfully indexed {num_chunks} chunks from {filename}",
    )


async def ingest_text(
    text: str,
    doc_id: str,
    filename: str,
    doc_type: str,
    conditions: list[str],
    drugs: list[str],
    page: Optional[int] = None,
    source_url: Optional[str] = None,
) -> int:
    metadata = {
        "doc_id": doc_id,
        "filename": filename,
        "doc_type": doc_type,
        "conditions": conditions,
        "drugs": drugs,
        "page": page or 1,
        "source_url": source_url or "",
    }
    doc = Document(text=text, metadata=metadata)
    client = get_qdrant_client()
    ensure_collection_exists(client)
    return chunk_and_index([doc], client)
