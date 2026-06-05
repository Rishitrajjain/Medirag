"""
api/routes.py
-------------
All FastAPI route handlers. This is the HTTP layer — it receives requests,
calls the appropriate service, and returns responses.

FastAPI auto-generates OpenAPI docs at /docs. Every route here gets a
Swagger UI entry with request/response schema, which is great for demos.

ROUTES:
  POST /ingest/pdf          — upload a PDF, parse + embed it
  POST /ingest/text         — ingest raw text (used internally)
  POST /query               — ask a question (returns full response)
  GET  /query/stream        — ask a question (streams tokens via SSE)
  POST /quiz                — generate MCQ quiz from a document
  POST /pubmed/search       — search PubMed + optionally ingest
  GET  /health              — health check (used by Railway deploy)
  GET  /docs/{doc_id}       — list chunks for a document
"""
import json
import tempfile
import os
import logging
from typing import Optional

from fastapi import APIRouter, UploadFile, File, HTTPException, Form, Query
from fastapi.responses import StreamingResponse

from app.models.schemas import (
    IngestResponse, QueryRequest, QueryResponse,
    QuizRequest, QuizResponse,
    PubMedSearchRequest, PubMedSearchResponse,
)
from app.services.ingest import ingest_pdf, ingest_text
from app.services.rag import query_rag, stream_answer, retrieve_chunks, rerank_chunks, generate_hypothetical_document
from app.services.quiz import generate_quiz
from app.services.pubmed import search_and_ingest_pubmed

logger = logging.getLogger(__name__)
router = APIRouter()


# ── Health Check ──────────────────────────────────────────────────────────────

@router.get("/health")
async def health_check():
    """
    Simple liveness check. Railway uses this to know the app is running.
    Returns 200 OK with a JSON body.
    """
    return {"status": "ok", "service": "MediRAG"}


# ── Ingestion Routes ──────────────────────────────────────────────────────────

@router.post("/ingest/pdf", response_model=IngestResponse)
async def ingest_pdf_route(
    file: UploadFile = File(...),
    doc_type: str = Form(default="upload"),
    conditions: str = Form(default=""),     # comma-separated: "diabetes,hypertension"
    drugs: str = Form(default=""),          # comma-separated: "metformin,insulin"
):
    """
    Upload a PDF and ingest it into the vector store.
    
    The file is temporarily saved to disk (PDFs can't be parsed from memory
    by PyMuPDF), processed, then the temp file is deleted.
    
    conditions/drugs are metadata tags used for filtering later.
    """
    if not file.filename.endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported")

    if file.size and file.size > 50 * 1024 * 1024:    # 50MB limit
        raise HTTPException(status_code=400, detail="File too large. Max 50MB.")

    # Save to temp file
    with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
        content = await file.read()
        tmp.write(content)
        tmp_path = tmp.name

    try:
        conditions_list = [c.strip() for c in conditions.split(",") if c.strip()]
        drugs_list = [d.strip() for d in drugs.split(",") if d.strip()]

        result = await ingest_pdf(
            file_path=tmp_path,
            filename=file.filename,
            doc_type=doc_type,
            conditions=conditions_list,
            drugs=drugs_list,
        )
        return result
    except Exception as e:
        logger.error(f"Ingestion failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        os.unlink(tmp_path)    # always clean up temp file


# ── Query Routes ──────────────────────────────────────────────────────────────

@router.post("/query", response_model=QueryResponse)
async def query_route(request: QueryRequest):
    """
    Main RAG query endpoint. Full pipeline: HyDE → retrieve → rerank → generate.
    Returns complete response with answer + citations.
    """
    try:
        return await query_rag(request)
    except Exception as e:
        logger.error(f"Query failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/query/stream")
async def query_stream_route(
    question: str = Query(..., min_length=3),
    doc_ids: Optional[str] = Query(default=None),    # comma-separated
    conversation_id: Optional[str] = Query(default=None),
):
    """
    Streaming query endpoint using Server-Sent Events (SSE).
    
    WHY SSE INSTEAD OF WEBSOCKETS:
    SSE is simpler — it's a one-way stream over HTTP. The client opens a
    connection and the server pushes text chunks as they're generated.
    No bidirectional handshake needed. Perfect for LLM streaming.
    
    The frontend uses EventSource API to consume this stream.
    Each chunk sent has format: "data: <json>\\n\\n"
    """
    doc_ids_list = [d.strip() for d in doc_ids.split(",")] if doc_ids else None

    async def event_generator():
        try:
            # Step 1: HyDE
            hyde_text = await generate_hypothetical_document(question)

            # Step 2: Retrieve
            chunks = await retrieve_chunks(
                query_text=hyde_text,
                doc_ids=doc_ids_list,
                top_k=10,
            )

            if not chunks:
                yield f"data: {json.dumps({'type': 'error', 'content': 'No relevant documents found.'})}\n\n"
                return

            # Step 3: Rerank
            reranked = rerank_chunks(question=question, chunks=chunks, top_n=4)

            # Step 4: Send sources first (UI can show them before answer)
            sources = [
                {
                    "text": c["text"][:200],
                    "filename": c["filename"],
                    "page": c.get("page"),
                    "score": round(c["score"], 4),
                }
                for c in reranked
            ]
            yield f"data: {json.dumps({'type': 'sources', 'content': sources})}\n\n"

            # Step 5: Load memory and stream answer tokens
            from app.services.memory import conversation_store, trim_history_to_budget
            cid, conv = conversation_store.get_or_create(conversation_id)
            history = trim_history_to_budget(conv.to_openai_messages())

            full_answer = ""
            async for token in stream_answer(question, reranked, history):
                full_answer += token
                yield f"data: {json.dumps({'type': 'token', 'content': token})}\n\n"

            # Step 6: Save turn to memory after stream completes
            conversation_store.add_turn(cid, question, full_answer)
            yield f"data: {json.dumps({'type': 'done', 'conversation_id': cid})}\n\n"

        except Exception as e:
            logger.error(f"Stream error: {e}")
            yield f"data: {json.dumps({'type': 'error', 'content': str(e)})}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",    # disable nginx buffering
        },
    )


# ── Memory / Conversation Routes ──────────────────────────────────────────────

@router.get("/conversation/{conversation_id}")
async def get_conversation(conversation_id: str):
    """Get conversation history and stats."""
    from app.services.memory import conversation_store
    summary = conversation_store.get_summary(conversation_id)
    if not summary["found"]:
        raise HTTPException(status_code=404, detail="Conversation not found or expired")
    return summary


@router.delete("/conversation/{conversation_id}")
async def delete_conversation(conversation_id: str):
    """Delete a conversation (called when user clicks Clear chat)."""
    from app.services.memory import conversation_store
    deleted = conversation_store.delete(conversation_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return {"deleted": True, "conversation_id": conversation_id}


@router.get("/memory/stats")
async def memory_stats():
    """Dev/debug endpoint — shows active conversations in memory."""
    from app.services.memory import conversation_store
    return {
        "active_conversations": conversation_store.active_count,
        "max_conversations": 500,
        "max_turns_per_conversation": 10,
        "ttl_hours": 24,
    }


# ── Quiz Routes ───────────────────────────────────────────────────────────────

@router.post("/quiz", response_model=QuizResponse)
async def generate_quiz_route(request: QuizRequest):
    """Generate an MCQ quiz from an indexed document."""
    try:
        return await generate_quiz(request)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"Quiz generation failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ── Drug Interaction Routes ──────────────────────────────────────────────────

@router.post("/interactions/check")
async def check_interaction_route(request: dict):
    """
    Check drug-drug interaction between two drugs.
    Auto-fetches FDA data if drugs aren't already indexed.
    This is the killer feature — grounded DDI vs ChatGPT hallucination.
    """
    drug_a = request.get("drug_a", "").strip()
    drug_b = request.get("drug_b", "").strip()

    if not drug_a or not drug_b:
        raise HTTPException(status_code=400, detail="Both drug_a and drug_b are required")

    try:
        from app.services.interaction import check_drug_interaction
        report = await check_drug_interaction(drug_a, drug_b)
        return report
    except Exception as e:
        logger.error(f"Interaction check failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ── Clinical Trials Routes ───────────────────────────────────────────────────

@router.post("/trials/search")
async def search_trials_route(request: dict):
    """
    Search ClinicalTrials.gov live API with natural language.
    Returns real trials with NCT IDs, eligibility, locations, status.
    Data is live — not from AI training data.
    """
    query = request.get("query", "").strip()
    max_results = request.get("max_results", 10)

    if not query:
        raise HTTPException(status_code=400, detail="query is required")

    try:
        from app.services.trials import find_clinical_trials
        result = await find_clinical_trials(query, max_results=max_results)
        return result
    except Exception as e:
        logger.error(f"Trials search failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ── PubMed Routes ─────────────────────────────────────────────────────────────

@router.post("/pubmed/search", response_model=PubMedSearchResponse)
async def pubmed_search_route(request: PubMedSearchRequest):
    """
    Search PubMed for medical literature.
    If ingest=True, abstracts are also embedded into Qdrant.
    """
    try:
        return await search_and_ingest_pubmed(
            query=request.query,
            max_results=request.max_results,
            ingest=request.ingest,
        )
    except Exception as e:
        logger.error(f"PubMed search failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))
