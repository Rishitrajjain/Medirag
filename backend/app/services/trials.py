"""
services/trials.py
------------------
Clinical Trial Finder — hits ClinicalTrials.gov live API.

WHY THIS BEATS CHATGPT:
  ChatGPT's training data has a cutoff. Clinical trials open and close daily.
  When you ask ChatGPT "find me trials for metformin in elderly patients",
  it either says it can't help or invents plausible-sounding NCT numbers
  that don't exist. This feature hits the real NIH database in real-time
  and returns actual trial IDs, real eligibility criteria, real locations.

PIPELINE:
  1. User query → extract structured search params (condition, drug, phase, etc.)
  2. Hit ClinicalTrials.gov v2 API with those params
  3. Get back raw trial JSON (title, status, phase, eligibility, locations)
  4. Run RAG-style LLM over the trial summaries
  5. Return structured TrialReport with ranked results + natural language summary

API DOCS: https://clinicaltrials.gov/data-api/api
Free, no key required, 400k+ trials
"""
import logging
import json
from typing import Optional
import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

CLINICALTRIALS_BASE = "https://clinicaltrials.gov/api/v2"

# ── Prompts ───────────────────────────────────────────────────────────────────

EXTRACT_PARAMS_PROMPT = """Extract search parameters from this clinical trial query.
Return ONLY valid JSON, no preamble:

Query: "{query}"

{{
  "condition": "disease/condition to search (e.g. 'type 2 diabetes')",
  "intervention": "drug or treatment (e.g. 'metformin') or null",
  "phase": "1, 2, 3, 4, or null if not specified",
  "status": "RECRUITING or null",
  "keywords": "additional keywords or null"
}}"""

SUMMARIZE_TRIALS_PROMPT = """You are a clinical research assistant. Analyze these clinical trials
and answer the user's question based ONLY on the trial data provided.

USER QUERY: {query}

CLINICAL TRIALS DATA:
{trials_context}

Provide:
1. A 2-3 sentence summary of what you found
2. The most relevant trials for this query
3. Key patterns across the trials (phases, locations, eligibility)

Be specific — cite actual NCT IDs. If no trials match well, say so clearly.
Do NOT invent information not present in the trial data above."""


# ── ClinicalTrials.gov API ────────────────────────────────────────────────────

async def search_clinical_trials(
    query: str,
    condition: Optional[str] = None,
    intervention: Optional[str] = None,
    status: str = "RECRUITING",
    max_results: int = 10,
) -> list[dict]:
    """
    Search ClinicalTrials.gov v2 API.

    The v2 API uses filter.* params for structured search.
    We combine condition + intervention for precision.
    Returns list of raw trial dicts.
    """
    params = {
        "format": "json",
        "pageSize": max_results,
        "fields": ",".join([
            "NCTId", "BriefTitle", "OfficialTitle", "OverallStatus",
            "Phase", "BriefSummary", "EligibilityCriteria",
            "Condition", "InterventionName", "LeadSponsorName",
            "LocationFacility", "LocationCity", "LocationCountry",
            "StartDate", "PrimaryCompletionDate", "EnrollmentCount",
            "StudyType", "ArmGroupDescription",
        ]),
    }

    # Build query string
    query_parts = []
    if condition:
        query_parts.append(condition)
    if intervention:
        query_parts.append(intervention)
    if not query_parts:
        query_parts.append(query)

    params["query.term"] = " AND ".join(query_parts)

    # Filter by status
    if status:
        params["filter.overallStatus"] = status

    logger.info(f"[Trials] Searching ClinicalTrials.gov: {params['query.term']}")

    async with httpx.AsyncClient(timeout=30.0) as client:
        try:
            res = await client.get(f"{CLINICALTRIALS_BASE}/studies", params=params)
            res.raise_for_status()
            data = res.json()
            studies = data.get("studies", [])
            logger.info(f"[Trials] Found {len(studies)} studies")
            return studies
        except httpx.HTTPStatusError as e:
            logger.error(f"[Trials] API error: {e}")
            return []
        except Exception as e:
            logger.error(f"[Trials] Error: {e}")
            return []


def parse_trial(study: dict) -> dict:
    """
    Parse raw ClinicalTrials.gov v2 study JSON into a clean dict.
    The v2 API nests everything under protocolSection.
    """
    proto = study.get("protocolSection", {})
    id_module = proto.get("identificationModule", {})
    status_module = proto.get("statusModule", {})
    design_module = proto.get("designModule", {})
    desc_module = proto.get("descriptionModule", {})
    eligibility_module = proto.get("eligibilityModule", {})
    contacts_module = proto.get("contactsLocationsModule", {})
    arms_module = proto.get("armsInterventionsModule", {})
    sponsor_module = proto.get("sponsorCollaboratorsModule", {})

    # Extract locations (first 3)
    locations = []
    for loc in contacts_module.get("locations", [])[:3]:
        city = loc.get("city", "")
        country = loc.get("country", "")
        facility = loc.get("facility", "")
        if facility or city:
            locations.append(f"{facility}, {city}, {country}".strip(", "))

    # Extract interventions
    interventions = []
    for arm in arms_module.get("interventions", [])[:4]:
        name = arm.get("name", "")
        itype = arm.get("type", "")
        if name:
            interventions.append(f"{name} ({itype})" if itype else name)

    # Extract phases
    phases = design_module.get("phases", [])
    phase_str = " / ".join(phases) if phases else "Not specified"

    return {
        "nct_id": id_module.get("nctId", ""),
        "title": id_module.get("briefTitle", "No title"),
        "official_title": id_module.get("officialTitle", ""),
        "status": status_module.get("overallStatus", "Unknown"),
        "phase": phase_str,
        "study_type": design_module.get("studyType", ""),
        "brief_summary": desc_module.get("briefSummary", "")[:500],
        "eligibility": eligibility_module.get("eligibilityCriteria", "")[:600],
        "conditions": proto.get("conditionsModule", {}).get("conditions", [])[:3],
        "interventions": interventions[:3],
        "sponsor": sponsor_module.get("leadSponsor", {}).get("name", ""),
        "locations": locations,
        "enrollment": design_module.get("enrollmentInfo", {}).get("count", ""),
        "start_date": status_module.get("startDateStruct", {}).get("date", ""),
        "completion_date": status_module.get("primaryCompletionDateStruct", {}).get("date", ""),
        "url": f"https://clinicaltrials.gov/study/{id_module.get('nctId', '')}",
    }


# ── LLM Analysis ──────────────────────────────────────────────────────────────

async def extract_search_params(query: str) -> dict:
    """Use LLM to extract structured search params from natural language query."""
    if settings.groq_api_key:
        from groq import AsyncGroq
        client = AsyncGroq(api_key=settings.groq_api_key)
        model = "llama-3.3-70b-versatile"
    else:
        from openai import AsyncOpenAI
        client = AsyncOpenAI(api_key=settings.openai_api_key)
        model = settings.openai_chat_model

    try:
        response = await client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": EXTRACT_PARAMS_PROMPT.format(query=query)}],
            max_tokens=200,
            temperature=0.1,
        )
        raw = response.choices[0].message.content.strip()
        clean = raw.strip("```json").strip("```").strip()
        return json.loads(clean)
    except Exception as e:
        logger.warning(f"[Trials] Param extraction failed: {e}, using raw query")
        return {"condition": query, "intervention": None, "phase": None, "status": "RECRUITING"}


async def summarize_trials(query: str, trials: list[dict]) -> str:
    """Run LLM over trial summaries to generate a natural language answer."""
    if not trials:
        return "No clinical trials found matching your criteria."

    # Build context from parsed trials
    context_parts = []
    for t in trials[:8]:  # top 8 trials
        part = f"""NCT ID: {t['nct_id']}
Title: {t['title']}
Status: {t['status']} | Phase: {t['phase']}
Conditions: {', '.join(t['conditions'])}
Interventions: {', '.join(t['interventions'])}
Sponsor: {t['sponsor']}
Enrollment: {t['enrollment']} participants
Locations: {' | '.join(t['locations'][:2]) if t['locations'] else 'Not specified'}
Summary: {t['brief_summary']}
URL: {t['url']}"""
        context_parts.append(part)

    context = "\n\n---\n\n".join(context_parts)

    if settings.groq_api_key:
        from groq import AsyncGroq
        client = AsyncGroq(api_key=settings.groq_api_key)
        model = "llama-3.3-70b-versatile"
    else:
        from openai import AsyncOpenAI
        client = AsyncOpenAI(api_key=settings.openai_api_key)
        model = settings.openai_chat_model

    response = await client.chat.completions.create(
        model=model,
        messages=[{
            "role": "user",
            "content": SUMMARIZE_TRIALS_PROMPT.format(query=query, trials_context=context)
        }],
        max_tokens=600,
        temperature=0.1,
    )
    return response.choices[0].message.content.strip()


# ── Main Entry Point ──────────────────────────────────────────────────────────

async def find_clinical_trials(query: str, max_results: int = 10) -> dict:
    """
    Full clinical trial search pipeline.

    1. Extract structured params from natural language query
    2. Hit ClinicalTrials.gov live API
    3. Parse results into clean dicts
    4. Run LLM summarization over results
    5. Return structured response
    """
    logger.info(f"[Trials] Query: {query}")

    # Step 1: Extract params
    params = await extract_search_params(query)
    logger.info(f"[Trials] Extracted params: {params}")

    # Step 2: Search
    raw_studies = await search_clinical_trials(
        query=query,
        condition=params.get("condition"),
        intervention=params.get("intervention"),
        status="RECRUITING",
        max_results=max_results,
    )

    # If no results with RECRUITING filter, try without
    if not raw_studies:
        logger.info("[Trials] No recruiting trials, trying all statuses...")
        raw_studies = await search_clinical_trials(
            query=query,
            condition=params.get("condition"),
            intervention=params.get("intervention"),
            status=None,
            max_results=max_results,
        )

    # Step 3: Parse
    trials = [parse_trial(s) for s in raw_studies]

    # Step 4: Summarize
    summary = await summarize_trials(query, trials)

    return {
        "query": query,
        "search_params": params,
        "total_found": len(trials),
        "trials": trials,
        "summary": summary,
        "source": "ClinicalTrials.gov (live)",
        "data_note": "Data pulled live from NIH ClinicalTrials.gov — not from AI training data",
    }
