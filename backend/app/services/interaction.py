"""
services/interaction.py
-----------------------
Drug-Drug Interaction (DDI) checker.

WHY THIS BEATS CHATGPT:
  ChatGPT answers DDI questions from training data — which can be outdated,
  hallucinated, or imprecise. MediRAG answers from actual FDA drug labels,
  citing the exact section and page where the interaction is documented.

  "Is it safe to take warfarin with aspirin?"
  - ChatGPT: plausible-sounding answer, no source, could be wrong
  - MediRAG: pulls warfarin's "Drug Interactions" section + aspirin's
    "Drug Interactions" section, runs LLM over both, returns severity +
    mechanism + recommendation + exact FDA citations

PIPELINE:
  1. For each drug, check if it's in Qdrant already
  2. If not, auto-fetch from FDA API and ingest on-the-fly
  3. Retrieve drug interaction chunks for both drugs
  4. Run specialized LLM prompt over combined context
  5. Return structured InteractionReport
"""
import logging
import json
from typing import Optional

from qdrant_client import QdrantClient
from qdrant_client.models import Filter, FieldCondition, MatchAny

from app.core.config import settings
from app.services.ingest import get_qdrant_client, ingest_text

logger = logging.getLogger(__name__)

# ── Interaction Report Schema ─────────────────────────────────────────────────

SEVERITY_LEVELS = ["MAJOR", "MODERATE", "MINOR", "UNKNOWN"]

INTERACTION_PROMPT = """You are a clinical pharmacologist analyzing drug-drug interactions.
You must answer ONLY from the provided FDA label excerpts below.

DRUG A: {drug_a}
DRUG B: {drug_b}

FDA LABEL EXCERPTS:
{context}

Analyze the interaction between {drug_a} and {drug_b} and respond ONLY with valid JSON:
{{
  "severity": "MAJOR" | "MODERATE" | "MINOR" | "UNKNOWN",
  "interaction_exists": true | false,
  "mechanism": "Brief explanation of why/how these drugs interact (1-2 sentences). Write 'Unknown from provided documents' if not found.",
  "clinical_effect": "What happens to the patient if both are taken (1-2 sentences). Write 'Not specified in provided documents' if not found.",
  "recommendation": "What should clinicians do (1-2 sentences). Write 'Consult current clinical guidelines' if not found.",
  "sources": ["list of source filenames cited"],
  "confidence": "HIGH" | "MEDIUM" | "LOW",
  "confidence_reason": "Why you assigned this confidence level"
}}

SEVERITY GUIDE:
- MAJOR: Potentially life-threatening or contraindicated combination
- MODERATE: May worsen condition or require monitoring/dose adjustment
- MINOR: Minimal clinical effect, usually no action needed
- UNKNOWN: Insufficient data in provided documents

Be conservative — if the documents don't clearly state an interaction, say UNKNOWN.
Never invent interactions not supported by the context."""


# ── Qdrant Helpers ────────────────────────────────────────────────────────────

def get_drug_chunks_from_qdrant(drug_name: str, client: QdrantClient) -> list[str]:
    """
    Retrieve drug interaction and warnings chunks for a specific drug from Qdrant.
    We filter by drug name in metadata AND prioritize interaction/warning sections.
    """
    try:
        # Search for chunks tagged with this drug
        results, _ = client.scroll(
            collection_name=settings.qdrant_collection,
            scroll_filter=Filter(
                must=[
                    FieldCondition(
                        key="doc_type",
                        match=MatchAny(any=["fda_label", "upload", "pubmed"])
                    )
                ]
            ),
            limit=200,
            with_payload=True,
            with_vectors=False,
        )

        # Filter by drug name in filename or drugs metadata
        drug_lower = drug_name.lower()
        relevant = []
        for point in results:
            payload = point.payload or {}
            filename = payload.get("filename", "").lower()
            drugs = [d.lower() for d in payload.get("drugs", [])]

            if drug_lower in filename or any(drug_lower in d for d in drugs):
                # Get text from node_content
                node_content = payload.get("_node_content", {})
                if isinstance(node_content, str):
                    try:
                        node_content = json.loads(node_content)
                    except Exception:
                        node_content = {}
                text = node_content.get("text", "") if isinstance(node_content, dict) else ""
                if not text:
                    text = payload.get("text", "")

                if text:
                    relevant.append({
                        "text": text,
                        "filename": payload.get("filename", ""),
                        "section": _detect_section(text),
                    })

        # Prioritize interaction and warning sections
        priority_sections = ["drug interactions", "warnings", "contraindications", "adverse"]
        prioritized = sorted(
            relevant,
            key=lambda x: 0 if any(s in x["section"].lower() for s in priority_sections) else 1
        )

        logger.info(f"Found {len(prioritized)} chunks for drug: {drug_name}")
        return prioritized[:20]  # top 20 most relevant chunks

    except Exception as e:
        logger.error(f"Error fetching chunks for {drug_name}: {e}")
        return []


def _detect_section(text: str) -> str:
    """Detect which section a chunk belongs to from its text prefix."""
    text_lower = text.lower()[:200]
    if "drug interactions" in text_lower:
        return "Drug Interactions"
    if "contraindication" in text_lower:
        return "Contraindications"
    if "warning" in text_lower:
        return "Warnings"
    if "adverse" in text_lower:
        return "Adverse Reactions"
    if "mechanism" in text_lower:
        return "Mechanism of Action"
    if "pharmacokinetic" in text_lower:
        return "Pharmacokinetics"
    return "General"


async def ensure_drug_ingested(drug_name: str, client: QdrantClient) -> bool:
    """
    Check if a drug is already in Qdrant. If not, fetch from FDA and ingest.
    Returns True if drug is available after this call.
    """
    chunks = get_drug_chunks_from_qdrant(drug_name, client)
    if chunks:
        logger.info(f"Drug '{drug_name}' already in Qdrant ({len(chunks)} chunks)")
        return True

    # Not found — fetch from FDA and ingest
    logger.info(f"Drug '{drug_name}' not in Qdrant, fetching from FDA...")
    try:
        import httpx
        params = {
            "search": f'openfda.generic_name:"{drug_name}" OR openfda.brand_name:"{drug_name}"',
            "limit": 1,
        }
        async with httpx.AsyncClient(timeout=20.0) as http:
            res = await http.get("https://api.fda.gov/drug/label.json", params=params)
            if res.status_code != 200:
                return False
            results = res.json().get("results", [])
            if not results:
                return False

        label = results[0]
        openfda = label.get("openfda", {})
        generic_name = openfda.get("generic_name", [drug_name])[0]

        # Extract key sections
        sections = {
            "drug_interactions": "Drug Interactions",
            "warnings_and_cautions": "Warnings & Cautions",
            "warnings": "Warnings",
            "contraindications": "Contraindications",
            "adverse_reactions": "Adverse Reactions",
            "clinical_pharmacology": "Clinical Pharmacology",
            "mechanism_of_action": "Mechanism of Action",
        }

        import uuid
        doc_id = f"fda_{generic_name.lower().replace(' ', '_')}_{str(uuid.uuid4())[:8]}"
        filename = f"FDA_{generic_name}.txt"

        for field, heading in sections.items():
            value = label.get(field)
            if not value:
                continue
            text = "\n\n".join(str(v) for v in value) if isinstance(value, list) else str(value)
            if len(text.strip()) < 50:
                continue
            full_text = f"DRUG: {generic_name}\nSECTION: {heading}\n\n{text}"
            await ingest_text(
                text=full_text,
                doc_id=doc_id,
                filename=filename,
                doc_type="fda_label",
                conditions=[],
                drugs=[generic_name],
                page=1,
            )

        logger.info(f"Auto-ingested '{generic_name}' from FDA")
        return True

    except Exception as e:
        logger.error(f"Failed to auto-ingest '{drug_name}': {e}")
        return False


# ── LLM Interaction Analysis ──────────────────────────────────────────────────

async def analyze_interaction(
    drug_a: str,
    drug_b: str,
    chunks_a: list[dict],
    chunks_b: list[dict],
) -> dict:
    """
    Run the interaction analysis LLM prompt over combined FDA chunks.
    Returns parsed JSON report.
    """
    # Build context from both drugs' chunks
    context_parts = []
    for chunk in chunks_a[:8]:  # top 8 chunks per drug
        context_parts.append(
            f"[{chunk['filename']} — {chunk['section']}]\n{chunk['text'][:600]}"
        )
    for chunk in chunks_b[:8]:
        context_parts.append(
            f"[{chunk['filename']} — {chunk['section']}]\n{chunk['text'][:600]}"
        )

    context = "\n\n---\n\n".join(context_parts)
    prompt = INTERACTION_PROMPT.format(
        drug_a=drug_a.upper(),
        drug_b=drug_b.upper(),
        context=context,
    )

    # Use Groq or OpenAI
    if settings.groq_api_key:
        from groq import AsyncGroq
        client = AsyncGroq(api_key=settings.groq_api_key)
        model = settings.groq_chat_model
    else:
        from openai import AsyncOpenAI
        client = AsyncOpenAI(api_key=settings.openai_api_key)
        model = settings.openai_chat_model

    response = await client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        max_tokens=800,
        temperature=0.1,
    )

    raw = response.choices[0].message.content.strip()

    # Parse JSON — strip markdown fences if present
    try:
        clean = raw.strip("```json").strip("```").strip()
        return json.loads(clean)
    except json.JSONDecodeError:
        logger.error(f"Failed to parse interaction JSON: {raw[:200]}")
        return {
            "severity": "UNKNOWN",
            "interaction_exists": False,
            "mechanism": "Could not parse response.",
            "clinical_effect": "Could not parse response.",
            "recommendation": "Consult current clinical guidelines.",
            "sources": [],
            "confidence": "LOW",
            "confidence_reason": "Parse error",
        }


# ── Main Entry Point ──────────────────────────────────────────────────────────

async def check_drug_interaction(drug_a: str, drug_b: str) -> dict:
    """
    Full DDI pipeline:
    1. Ensure both drugs are in Qdrant (auto-ingest from FDA if needed)
    2. Retrieve relevant chunks for both drugs
    3. Run LLM analysis over combined context
    4. Return structured report
    """
    client = get_qdrant_client()

    logger.info(f"[DDI] Checking interaction: {drug_a} × {drug_b}")

    # Step 1: Ensure both drugs are ingested
    drug_a_available = await ensure_drug_ingested(drug_a, client)
    drug_b_available = await ensure_drug_ingested(drug_b, client)

    if not drug_a_available and not drug_b_available:
        return {
            "drug_a": drug_a,
            "drug_b": drug_b,
            "severity": "UNKNOWN",
            "interaction_exists": False,
            "mechanism": f"Could not find FDA data for {drug_a} or {drug_b}.",
            "clinical_effect": "No data available.",
            "recommendation": "Consult clinical pharmacist or current guidelines.",
            "sources": [],
            "confidence": "LOW",
            "confidence_reason": "No FDA data found for either drug",
            "drug_a_found": False,
            "drug_b_found": False,
        }

    # Step 2: Get chunks
    chunks_a = get_drug_chunks_from_qdrant(drug_a, client)
    chunks_b = get_drug_chunks_from_qdrant(drug_b, client)

    # Step 3: Analyze
    report = await analyze_interaction(drug_a, drug_b, chunks_a, chunks_b)

    # Step 4: Enrich with metadata
    report["drug_a"] = drug_a
    report["drug_b"] = drug_b
    report["drug_a_found"] = drug_a_available
    report["drug_b_found"] = drug_b_available
    report["chunks_used"] = len(chunks_a) + len(chunks_b)

    logger.info(f"[DDI] Result: {drug_a} × {drug_b} → severity={report.get('severity')}")
    return report
