"""
services/quiz.py
----------------
Generates MCQ quizzes from indexed documents.

HOW IT WORKS:
1. Retrieve the most information-dense chunks from the requested doc
2. Ask the LLM to generate N MCQ questions grounded in those chunks
3. Return structured QuizResponse with questions, options, correct answers, explanations

The LLM is prompted to respond in JSON so we can parse it programmatically
rather than regex-parsing freeform text (fragile and error-prone).
"""
import json
import logging
from openai import AsyncOpenAI
from qdrant_client import QdrantClient
from qdrant_client.models import Filter, FieldCondition, MatchValue

from app.core.config import settings
from app.models.schemas import QuizRequest, QuizResponse, QuizQuestion, QuizOption
from app.services.ingest import get_qdrant_client

logger = logging.getLogger(__name__)

QUIZ_PROMPT = """You are a medical educator creating a quiz based on clinical documents.

Based on the following medical text, generate exactly {num_questions} multiple-choice questions
at {difficulty} difficulty level.

MEDICAL TEXT:
{context}

REQUIREMENTS:
- Each question must be directly answerable from the text above
- 4 options per question (A, B, C, D)
- One clearly correct answer
- A brief explanation citing where in the text the answer comes from

Return ONLY valid JSON in this exact format (no preamble, no markdown):
{{
  "questions": [
    {{
      "question": "...",
      "options": [
        {{"label": "A", "text": "..."}},
        {{"label": "B", "text": "..."}},
        {{"label": "C", "text": "..."}},
        {{"label": "D", "text": "..."}}
      ],
      "correct_label": "A",
      "explanation": "..."
    }}
  ]
}}"""


async def get_doc_chunks(doc_id: str, limit: int = 20) -> list[str]:
    """
    Retrieve all chunks for a document from Qdrant.
    
    LlamaIndex stores two different doc_ids:
    - top-level payload doc_id = LlamaIndex's internal node UUID
    - _node_content.metadata.doc_id = our application doc_id
    
    We search by filename instead, which is consistent in both places.
    """
    import json
    qdrant = get_qdrant_client()

    # First try: search by metadata doc_id inside _node_content
    # by scrolling all and filtering in Python (small collection, fine for now)
    results, _ = qdrant.scroll(
        collection_name=settings.qdrant_collection,
        limit=500,
        with_payload=True,
        with_vectors=False,
    )

    chunks = []
    for point in results:
        payload = point.payload or {}
        
        # Parse _node_content
        node_content = payload.get("_node_content", {})
        if isinstance(node_content, str):
            try:
                node_content = json.loads(node_content)
            except Exception:
                node_content = {}
        
        # Get metadata from node_content
        metadata = node_content.get("metadata", {}) if isinstance(node_content, dict) else {}
        
        # Check if this chunk belongs to our doc_id
        # Try both top-level doc_id and metadata doc_id
        top_doc_id = payload.get("doc_id", "")
        meta_doc_id = metadata.get("doc_id", "")
        
        if top_doc_id == doc_id or meta_doc_id == doc_id:
            text = node_content.get("text", "") if isinstance(node_content, dict) else ""
            if not text:
                text = payload.get("text", "")
            if text:
                chunks.append(text)
        
        if len(chunks) >= limit:
            break

    return chunks


async def generate_quiz(request: QuizRequest) -> QuizResponse:
    """
    Generate a quiz from the indexed document.
    
    Flow:
    1. Fetch document chunks from Qdrant
    2. Concatenate into context (truncate if too long)
    3. Call GPT-4o with JSON-mode prompt
    4. Parse and validate response
    5. Return QuizResponse
    """
    # client set below based on provider

    # Get document chunks
    chunks = await get_doc_chunks(request.doc_id)
    if not chunks:
        raise ValueError(f"No content found for doc_id: {request.doc_id}")

    # Combine chunks, truncate to ~3000 tokens (rough: 4 chars/token)
    context = "\n\n".join(chunks)
    max_chars = 12000
    if len(context) > max_chars:
        context = context[:max_chars] + "... [truncated]"

    prompt = QUIZ_PROMPT.format(
        num_questions=request.num_questions,
        difficulty=request.difficulty,
        context=context,
    )

    # Use Groq if available, else OpenAI
    if settings.groq_api_key:
        from groq import AsyncGroq
        client = AsyncGroq(api_key=settings.groq_api_key)
        model = settings.groq_chat_model
        # Groq doesn't support response_format json_object for all models
        # so we rely on the prompt instruction instead
        response = await client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=2000,
            temperature=0.3,
        )
    else:
        response = await client.chat.completions.create(
            model=settings.openai_chat_model,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=2000,
            temperature=0.3,
            response_format={"type": "json_object"},
        )

    raw = response.choices[0].message.content
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        # Fallback: strip markdown fences if present
        cleaned = raw.strip().strip("```json").strip("```").strip()
        data = json.loads(cleaned)

    questions = []
    for q_data in data.get("questions", []):
        questions.append(QuizQuestion(
            question=q_data["question"],
            options=[QuizOption(**opt) for opt in q_data["options"]],
            correct_label=q_data["correct_label"],
            explanation=q_data["explanation"],
        ))

    return QuizResponse(doc_id=request.doc_id, questions=questions)
