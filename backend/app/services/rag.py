"""
services/rag.py
---------------
The query pipeline. This is Phase 2 of RAG — taking a user question and
returning a grounded, cited answer.

ADVANCED PIPELINE:
  Question
    → HyDE (generate hypothetical answer to improve retrieval)
    → Semantic search in Qdrant (top_k=10)
    → Cohere Reranker (keep top 4)
    → LLM with context + system prompt
    → Hallucination guard check
    → Streamed response with citations

WHY EACH STEP:
  HyDE: A question like "Is metformin safe in CKD?" has different embeddings
    than a medical text that answers it. HyDE generates a fake "answer" first,
    embeds that, and retrieves docs similar to the answer shape — much better recall.
  
  Reranker: Vector similarity is fast but noisy. A cross-encoder reranker reads
    both the query AND each chunk together, giving much more accurate relevance scores.
    This 2-stage approach (retrieve many, rerank to few) is industry standard.
  
  Hallucination guard: We tell the LLM to prepend [UNCERTAIN] if context is
    insufficient. The backend detects this and sets is_uncertain=True in the response.
"""
import time
import uuid
import logging
from typing import AsyncGenerator, Optional

import cohere
from openai import AsyncOpenAI
from llama_index.core import VectorStoreIndex, StorageContext
from llama_index.vector_stores.qdrant import QdrantVectorStore
from llama_index.embeddings.openai import OpenAIEmbedding
from llama_index.llms.openai import OpenAI
from llama_index.postprocessor.cohere_rerank import CohereRerank
from llama_index.core.retrievers import VectorIndexRetriever
from llama_index.core.query_engine import RetrieverQueryEngine
from llama_index.core.postprocessor import SimilarityPostprocessor
from qdrant_client import QdrantClient
from qdrant_client.models import Filter, FieldCondition, MatchAny

from app.core.config import settings
from app.models.schemas import QueryRequest, QueryResponse, SourceChunk
from app.services.ingest import get_qdrant_client

logger = logging.getLogger(__name__)

# ── Prompts ───────────────────────────────────────────────────────────────────

SYSTEM_PROMPT = """You are MediRAG, an AI clinical knowledge assistant.
You answer questions STRICTLY based on the provided context documents.

RULES:
1. Only use information from the CONTEXT below — never add external knowledge.
2. If the context does not contain enough information to answer confidently,
   start your response with [UNCERTAIN] and explain what is missing.
3. Always cite which document your answer comes from (use the filename).
4. Use clear, professional medical language appropriate for healthcare providers.
5. Never give personal medical advice or diagnoses.
6. If a question involves drug dosing, always recommend consulting current guidelines.

CONTEXT:
{context}
"""

HYDE_PROMPT = """You are a medical expert. Write a short, factual paragraph (3-5 sentences)
that would be found in a clinical guideline or medical reference, directly answering:

"{question}"

Write only the paragraph. No preamble."""


# ── HyDE: Hypothetical Document Embedding ────────────────────────────────────

async def generate_hypothetical_document(question: str) -> str:
    """
    HyDE (Gao et al., 2022): Instead of embedding the question directly,
    generate a hypothetical answer and embed THAT.
    
    WHY IT WORKS: Medical questions and medical answers live in different
    embedding spaces. A question asks; a passage answers. By generating a
    fake answer, we search in the "answer space" where the real docs live.
    This typically improves recall by 5-15% on domain-specific corpora.
    """
    if settings.groq_api_key:
        from groq import AsyncGroq
        client = AsyncGroq(api_key=settings.groq_api_key)
        hyde_model = "llama-3.3-70b-versatile"   # small fast model for HyDE
    else:
        client = AsyncOpenAI(api_key=settings.openai_api_key)
        hyde_model = "gpt-4o-mini"
    response = await client.chat.completions.create(
        model=hyde_model,    # cheap model for HyDE — quality matters less here
        messages=[
            {"role": "user", "content": HYDE_PROMPT.format(question=question)}
        ],
        max_tokens=200,
        temperature=0.3,
    )
    hypothetical = response.choices[0].message.content.strip()
    logger.debug(f"HyDE generated: {hypothetical[:100]}...")
    return hypothetical


# ── Retrieval ─────────────────────────────────────────────────────────────────

def build_metadata_filter(doc_ids: Optional[list[str]]) -> Optional[Filter]:
    """
    Qdrant metadata filter: if doc_ids are provided, only search within those docs.
    This is how we support "search only this document" queries.
    
    FieldCondition + MatchAny = SQL WHERE doc_id IN (...)
    """
    if not doc_ids:
        return None
    return Filter(
        must=[
            FieldCondition(
                key="doc_id",
                match=MatchAny(any=doc_ids),
            )
        ]
    )


async def retrieve_chunks(
    query_text: str,
    doc_ids: Optional[list[str]],
    top_k: int,
) -> list[dict]:
    """
    Embed the query (or HyDE text) and do cosine similarity search in Qdrant.
    Returns top_k most similar chunks with their metadata.
    """
    from qdrant_client.models import SearchRequest

    qdrant = get_qdrant_client()
    # Use same embedding provider as ingestion (must match!)
    from app.services.ingest import get_embedding_model
    embed_model = get_embedding_model()

    # For Cohere, set input_type to search_query (different from search_document used in ingestion)
    if settings.embedding_provider == "cohere":
        from llama_index.embeddings.cohere import CohereEmbedding
        embed_model = CohereEmbedding(
            cohere_api_key=settings.cohere_api_key,
            model_name="embed-english-v3.0",
            input_type="search_query",
        )

    # Embed the query text
    query_vector = await embed_model.aget_text_embedding(query_text)

    search_kwargs = {
        "collection_name": settings.qdrant_collection,
        "query_vector": query_vector,
        "limit": top_k,
        "with_payload": True,    # return metadata alongside vectors
    }

    if doc_ids:
        search_kwargs["query_filter"] = build_metadata_filter(doc_ids)

    results = qdrant.search(**search_kwargs)

    chunks = []
    for hit in results:
        payload = hit.payload or {}
        # _node_content can be a dict or a JSON string depending on llama-index version
        node_content = payload.get("_node_content", {})
        if isinstance(node_content, str):
            import json
            try:
                node_content = json.loads(node_content)
            except Exception:
                node_content = {}
        text = node_content.get("text", "") if isinstance(node_content, dict) else ""
        # fallback: some versions store text directly in payload
        if not text:
            text = payload.get("text", "")
        chunks.append({
            "text": text,
            "score": hit.score,
            "doc_id": payload.get("doc_id", ""),
            "filename": payload.get("filename", ""),
            "page": payload.get("page"),
            "doc_type": payload.get("doc_type", ""),
        })

    return chunks


# ── Reranking ─────────────────────────────────────────────────────────────────

def rerank_chunks(question: str, chunks: list[dict], top_n: int) -> list[dict]:
    """
    Cohere Rerank: a cross-encoder model that reads (question, chunk) pairs
    together and scores relevance. Much more accurate than cosine similarity.
    
    WHY TWO STAGES:
    - Stage 1 (vector search): Fast approximate search. Fetch top 10.
      O(log n) with HNSW index. But cosine similarity is "bag of words-ish"
      — it misses nuance.
    - Stage 2 (reranker): Slow but precise. Re-scores top 10, keeps top 4.
      Cross-encoder reads full (query, passage) pair — understands context.
    
    This gives us speed + accuracy. Using reranker alone would be too slow
    (can't run it over all 100k chunks). Using vector search alone misses relevance.
    """
    if not settings.cohere_api_key or not chunks:
        return chunks[:top_n]

    co = cohere.Client(settings.cohere_api_key)
    docs_for_rerank = [c["text"] for c in chunks]

    response = co.rerank(
        query=question,
        documents=docs_for_rerank,
        model="rerank-english-v3.0",
        top_n=top_n,
    )

    reranked = []
    for result in response.results:
        chunk = chunks[result.index].copy()
        chunk["score"] = result.relevance_score
        reranked.append(chunk)

    logger.info(f"Reranked {len(chunks)} → {len(reranked)} chunks")
    return reranked


# ── LLM Answer Generation ─────────────────────────────────────────────────────

async def generate_answer(
    question: str,
    chunks: list[dict],
    conversation_history: list[dict],
) -> tuple[str, bool]:
    """
    Generate a grounded answer. Uses Groq (free) if groq_api_key is set,
    otherwise falls back to OpenAI.
    """
    if settings.groq_api_key:
        from groq import AsyncGroq
        client = AsyncGroq(api_key=settings.groq_api_key)
        model = settings.groq_chat_model
    else:
        client = AsyncOpenAI(api_key=settings.openai_api_key)
        model = settings.openai_chat_model

    # Format context: each chunk labeled with its source
    context_parts = []
    for i, chunk in enumerate(chunks, 1):
        context_parts.append(
            f"[{i}] SOURCE: {chunk['filename']} (Page {chunk.get('page', '?')})\n"
            f"{chunk['text']}"
        )
    context_str = "\n\n---\n\n".join(context_parts)

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT.format(context=context_str)},
        *conversation_history,          # multi-turn memory
        {"role": "user", "content": question},
    ]

    response = await client.chat.completions.create(
        model=model,
        messages=messages,
        max_tokens=1000,
        temperature=0.1,
    )

    answer = response.choices[0].message.content.strip()
    is_uncertain = answer.startswith("[UNCERTAIN]")
    if is_uncertain:
        answer = answer.replace("[UNCERTAIN]", "").strip()

    return answer, is_uncertain


# ── Streaming Answer ──────────────────────────────────────────────────────────

async def stream_answer(
    question: str,
    chunks: list[dict],
    conversation_history: list[dict],
) -> AsyncGenerator[str, None]:
    """
    Same as generate_answer but streams tokens as they're generated.
    Uses Groq if available, otherwise OpenAI.
    """
    if settings.groq_api_key:
        from groq import AsyncGroq
        client = AsyncGroq(api_key=settings.groq_api_key)
        model = settings.groq_chat_model
    else:
        client = AsyncOpenAI(api_key=settings.openai_api_key)
        model = settings.openai_chat_model

    context_parts = []
    for i, chunk in enumerate(chunks, 1):
        context_parts.append(
            f"[{i}] SOURCE: {chunk['filename']} (Page {chunk.get('page', '?')})\n"
            f"{chunk['text']}"
        )
    context_str = "\n\n---\n\n".join(context_parts)

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT.format(context=context_str)},
        *conversation_history,
        {"role": "user", "content": question},
    ]

    # Groq and OpenAI have different streaming APIs
    if settings.groq_api_key:
        stream = await client.chat.completions.create(
            model=model,
            messages=messages,
            max_tokens=1000,
            temperature=0.1,
            stream=True,
        )
        async for chunk in stream:
            delta = chunk.choices[0].delta.content
            if delta:
                yield delta
    else:
        async with client.chat.completions.stream(
            model=model,
            messages=messages,
            max_tokens=1000,
            temperature=0.1,
        ) as stream:
            async for chunk in stream:
                delta = chunk.choices[0].delta.content
                if delta:
                    yield delta


# ── Main Entry Point ──────────────────────────────────────────────────────────

async def query_rag(request: QueryRequest) -> QueryResponse:
    """
    Full RAG pipeline with conversation memory.

    Flow:
    1. Load conversation history from memory store
    2. HyDE: generate hypothetical answer → better retrieval query
    3. Retrieve: cosine search in Qdrant (top 10)
    4. Rerank: cross-encoder reranking (keep top 4)
    5. Generate: LLM answer with history + context
    6. Save turn to memory store
    7. Return structured response with citations
    """
    from app.services.memory import conversation_store, trim_history_to_budget

    start = time.time()

    # Step 1: Get or create conversation — memory continuity
    conversation_id, conversation = conversation_store.get_or_create(
        request.conversation_id
    )
    history = trim_history_to_budget(conversation.to_openai_messages())
    logger.info(
        f"[RAG] Question: {request.question[:80]} | "
        f"conversation={conversation_id[:8]} | history_turns={len(history)//2}"
    )

    # Step 2: HyDE — generate a better retrieval query
    # Pass the last user message for context if there's history
    # so HyDE can generate a more contextually-aware hypothetical doc
    hyde_question = request.question
    if history:
        last_user = next(
            (m["content"] for m in reversed(history) if m["role"] == "user"), ""
        )
        if last_user and last_user != request.question:
            hyde_question = f"Previous context: {last_user}\n\nCurrent question: {request.question}"
    hyde_text = await generate_hypothetical_document(hyde_question)

    # Step 3: Retrieve top_k chunks using HyDE embedding
    chunks = await retrieve_chunks(
        query_text=hyde_text,
        doc_ids=request.doc_ids,
        top_k=settings.top_k_retrieval,
    )
    logger.info(f"[RAG] Retrieved {len(chunks)} chunks from Qdrant")

    if not chunks:
        answer = (
            "I couldn't find any relevant documents to answer your question. "
            "Please upload relevant medical documents first."
        )
        conversation_store.add_turn(conversation_id, request.question, answer)
        return QueryResponse(
            answer=answer,
            sources=[],
            conversation_id=conversation_id,
            is_uncertain=True,
            latency_ms=int((time.time() - start) * 1000),
        )

    # Step 4: Rerank — cross-encoder scores (question, chunk) pairs
    reranked = rerank_chunks(
        question=request.question,
        chunks=chunks,
        top_n=request.top_k,
    )

    # Step 5: Generate answer — history enables follow-up questions
    answer, is_uncertain = await generate_answer(
        question=request.question,
        chunks=reranked,
        conversation_history=history,   # ← the key addition
    )

    # Step 6: Save this turn to memory
    sources_raw = [
        {"filename": c["filename"], "page": c.get("page"), "score": c["score"]}
        for c in reranked
    ]
    conversation_store.add_turn(
        conversation_id, request.question, answer, sources=sources_raw
    )

    # Step 7: Build response
    sources = [
        SourceChunk(
            text=c["text"][:300] + "..." if len(c["text"]) > 300 else c["text"],
            doc_id=c["doc_id"],
            filename=c["filename"],
            page=c.get("page"),
            score=round(c["score"], 4),
            doc_type=c["doc_type"],
        )
        for c in reranked
    ]

    latency = int((time.time() - start) * 1000)
    logger.info(f"[RAG] Done in {latency}ms | uncertain={is_uncertain}")

    return QueryResponse(
        answer=answer,
        sources=sources,
        conversation_id=conversation_id,
        is_uncertain=is_uncertain,
        latency_ms=latency,
    )
