"""
scripts/ingest_fda.py
---------------------
Pulls real drug label data from the open.fda.gov API and ingests it into Qdrant.

WHAT IS open.fda.gov?
  The FDA publishes structured data for every approved drug label in the US —
  indications, contraindications, dosing, warnings, interactions, etc.
  It's completely free, no API key required, and has 100k+ drug labels.
  Docs: https://open.fda.gov/apis/drug/label/

WHY THIS MATTERS FOR THE PROJECT:
  Instead of uploading PDFs manually, this script auto-populates your Qdrant
  vector store with real medical data. You can then immediately demo the RAG
  system asking questions like:
    - "What are the contraindications for metformin?"
    - "What is the mechanism of action of atorvastatin?"
    - "What are the drug interactions for warfarin?"

PIPELINE:
  FDA API → fetch label JSON → extract text sections → chunk + embed → Qdrant

USAGE:
  # Ingest a list of specific drugs
  python scripts/ingest_fda.py --drugs "metformin,atorvastatin,warfarin,aspirin,lisinopril"

  # Ingest top N drugs by search term
  python scripts/ingest_fda.py --search "diabetes" --limit 10

  # Ingest a preset common-drugs list
  python scripts/ingest_fda.py --preset common

  # Dry run — fetch but don't embed (useful for testing)
  python scripts/ingest_fda.py --drugs "metformin" --dry-run
"""

import sys
import os
import asyncio
import argparse
import logging
import uuid
import httpx
from pathlib import Path

# Allow importing from backend/app
sys.path.insert(0, str(Path(__file__).parent.parent / "backend"))

from app.core.config import settings
from app.services.ingest import ingest_text, get_qdrant_client, ensure_collection_exists

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)
logger = logging.getLogger(__name__)

# ── FDA API ───────────────────────────────────────────────────────────────────

FDA_LABEL_URL = "https://api.fda.gov/drug/label.json"

# The sections of a drug label we care about.
# Each is a field name in the FDA JSON response.
# We extract all of them and store as separate chunks for precise retrieval.
LABEL_SECTIONS = {
    "indications_and_usage":          "Indications & Usage",
    "dosage_and_administration":      "Dosage & Administration",
    "contraindications":              "Contraindications",
    "warnings":                       "Warnings",
    "warnings_and_cautions":          "Warnings & Cautions",
    "adverse_reactions":              "Adverse Reactions",
    "drug_interactions":              "Drug Interactions",
    "use_in_specific_populations":    "Use in Specific Populations",
    "clinical_pharmacology":          "Clinical Pharmacology",
    "mechanism_of_action":            "Mechanism of Action",
    "pharmacokinetics":               "Pharmacokinetics",
    "overdosage":                     "Overdosage",
    "description":                    "Description",
    "how_supplied":                   "How Supplied",
    "storage_and_handling":           "Storage & Handling",
}

# Preset drug lists — ready to go for demos
PRESETS = {
    "common": [
        "metformin", "atorvastatin", "lisinopril", "amlodipine",
        "omeprazole", "metoprolol", "simvastatin", "losartan",
        "albuterol", "gabapentin", "sertraline", "levothyroxine",
        "aspirin", "warfarin", "insulin glargine", "amoxicillin",
    ],
    "diabetes": [
        "metformin", "insulin glargine", "insulin lispro",
        "glipizide", "sitagliptin", "empagliflozin",
        "liraglutide", "pioglitazone",
    ],
    "cardiology": [
        "atorvastatin", "lisinopril", "amlodipine", "metoprolol",
        "warfarin", "clopidogrel", "aspirin", "losartan",
        "furosemide", "spironolactone",
    ],
    "antibiotics": [
        "amoxicillin", "azithromycin", "ciprofloxacin",
        "doxycycline", "clindamycin", "vancomycin",
        "ceftriaxone", "meropenem",
    ],
}


# ── FDA Fetch ─────────────────────────────────────────────────────────────────

async def fetch_fda_label(drug_name: str) -> dict | None:
    """
    Search the FDA label API for a drug by name.
    Returns the first matching label as a dict, or None if not found.

    The FDA API uses ElasticSearch-style queries.
    We search in openfda.generic_name and openfda.brand_name fields.
    limit=1 gives us the most relevant result.
    """
    params = {
        "search": f'openfda.generic_name:"{drug_name}" OR openfda.brand_name:"{drug_name}"',
        "limit": 1,
    }
    async with httpx.AsyncClient(timeout=20.0) as client:
        try:
            res = await client.get(FDA_LABEL_URL, params=params)
            if res.status_code == 404:
                logger.warning(f"[FDA] No label found for: {drug_name}")
                return None
            res.raise_for_status()
            data = res.json()
            results = data.get("results", [])
            return results[0] if results else None
        except httpx.HTTPStatusError as e:
            logger.error(f"[FDA] HTTP error for {drug_name}: {e}")
            return None
        except Exception as e:
            logger.error(f"[FDA] Error fetching {drug_name}: {e}")
            return None


async def search_fda_labels(search_term: str, limit: int = 10) -> list[dict]:
    """
    Search FDA labels by any term (disease, drug class, etc.)
    Returns up to `limit` label dicts.
    """
    params = {
        "search": search_term,
        "limit": min(limit, 100),  # FDA API max is 1000 but let's be polite
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        try:
            res = await client.get(FDA_LABEL_URL, params=params)
            if res.status_code == 404:
                logger.warning(f"[FDA] No results for search: {search_term}")
                return []
            res.raise_for_status()
            return res.json().get("results", [])
        except Exception as e:
            logger.error(f"[FDA] Search error: {e}")
            return []


# ── Label Parsing ─────────────────────────────────────────────────────────────

def extract_drug_info(label: dict) -> dict:
    """
    Extract key metadata from the label's openfda object.

    The openfda sub-object has structured data like generic names,
    brand names, manufacturer, route, etc.
    """
    openfda = label.get("openfda", {})
    return {
        "generic_name": openfda.get("generic_name", ["Unknown"])[0],
        "brand_names": openfda.get("brand_name", []),
        "manufacturer": openfda.get("manufacturer_name", ["Unknown"])[0],
        "route": openfda.get("route", []),
        "product_type": openfda.get("product_type", [""])[0],
        "application_number": openfda.get("application_number", [""])[0],
    }


def extract_label_sections(label: dict, drug_info: dict) -> list[dict]:
    """
    Extract each section of the drug label as a separate text block.

    WHY SEPARATE SECTIONS?
    If we put the entire drug label in one chunk, the chunk would be
    10,000+ tokens — way too big. More importantly, when someone asks
    "what are the contraindications for metformin?", we want the
    contraindications section to be a top-scoring chunk, not buried
    in a giant blob with dosing info and pharmacokinetics.

    Each section becomes its own set of chunks in Qdrant, tagged with
    the section name as metadata for precise filtering.

    Returns a list of {"section": ..., "text": ..., "heading": ...} dicts.
    """
    drug_name = drug_info["generic_name"]
    sections = []

    for field, heading in LABEL_SECTIONS.items():
        value = label.get(field)
        if not value:
            continue

        # FDA fields are lists of strings — join them
        if isinstance(value, list):
            text = "\n\n".join(str(v) for v in value if v)
        else:
            text = str(value)

        text = text.strip()
        if len(text) < 50:  # skip near-empty sections
            continue

        # Prepend heading so the chunk is self-contained
        # (a chunk that just says "do not use if..." is ambiguous without context)
        full_text = (
            f"DRUG: {drug_name}\n"
            f"SECTION: {heading}\n\n"
            f"{text}"
        )

        sections.append({
            "section": field,
            "heading": heading,
            "text": full_text,
        })

    return sections


# ── Ingest ────────────────────────────────────────────────────────────────────

async def ingest_drug_label(label: dict, dry_run: bool = False) -> dict:
    """
    Full pipeline for one drug label:
    1. Extract metadata and text sections
    2. For each section, call ingest_text (chunk + embed + store in Qdrant)
    3. Return a summary dict

    dry_run=True: parse and log but don't call the embedding API.
    Useful for checking what would be ingested without spending API credits.
    """
    drug_info = extract_drug_info(label)
    sections = extract_label_sections(label, drug_info)

    drug_name = drug_info["generic_name"]
    doc_id = f"fda_{drug_name.lower().replace(' ', '_')}_{str(uuid.uuid4())[:8]}"
    filename = f"FDA_{drug_name}.txt"

    logger.info(f"[INGEST] {drug_name} — {len(sections)} sections extracted")

    if dry_run:
        for s in sections:
            logger.info(f"  [DRY RUN] Would ingest section: {s['heading']} ({len(s['text'])} chars)")
        return {"drug": drug_name, "sections": len(sections), "doc_id": doc_id, "dry_run": True}

    total_chunks = 0
    for section_data in sections:
        try:
            chunks = await ingest_text(
                text=section_data["text"],
                doc_id=doc_id,
                filename=filename,
                doc_type="fda_label",
                conditions=[],   # could extract from indications — future improvement
                drugs=[drug_name] + drug_info["brand_names"][:2],
                page=None,
                source_url=f"https://api.fda.gov/drug/label.json?search=openfda.generic_name:\"{drug_name}\"",
            )
            total_chunks += chunks
            logger.info(f"  ✓ {section_data['heading']} → {chunks} chunks")
        except Exception as e:
            logger.error(f"  ✗ {section_data['heading']} failed: {e}")

    return {
        "drug": drug_name,
        "brand_names": drug_info["brand_names"],
        "manufacturer": drug_info["manufacturer"],
        "sections_ingested": len(sections),
        "total_chunks": total_chunks,
        "doc_id": doc_id,
        "filename": filename,
    }


# ── Main ──────────────────────────────────────────────────────────────────────

async def run(args: argparse.Namespace) -> None:
    logger.info("=" * 60)
    logger.info("MediRAG — FDA Drug Label Ingestion")
    logger.info("=" * 60)

    # Ensure Qdrant collection exists before ingesting
    if not args.dry_run:
        try:
            client = get_qdrant_client()
            ensure_collection_exists(client)
            logger.info("Qdrant collection ready ✓")
        except Exception as e:
            logger.error(f"Cannot connect to Qdrant: {e}")
            logger.error("Make sure Qdrant is running: docker run -p 6333:6333 qdrant/qdrant")
            sys.exit(1)

    # Build drug list from CLI args
    drug_labels: list[dict] = []

    if args.preset:
        drug_names = PRESETS.get(args.preset)
        if not drug_names:
            logger.error(f"Unknown preset: {args.preset}. Choose from: {list(PRESETS.keys())}")
            sys.exit(1)
        logger.info(f"Using preset '{args.preset}': {len(drug_names)} drugs")
        for name in drug_names:
            label = await fetch_fda_label(name)
            if label:
                drug_labels.append(label)

    elif args.drugs:
        drug_names = [d.strip() for d in args.drugs.split(",") if d.strip()]
        logger.info(f"Fetching {len(drug_names)} specific drugs...")
        for name in drug_names:
            label = await fetch_fda_label(name)
            if label:
                drug_labels.append(label)

    elif args.search:
        logger.info(f"Searching FDA for: '{args.search}' (limit={args.limit})")
        drug_labels = await search_fda_labels(args.search, args.limit)

    else:
        logger.error("Provide --drugs, --preset, or --search")
        sys.exit(1)

    if not drug_labels:
        logger.warning("No drug labels found. Nothing to ingest.")
        return

    logger.info(f"\nFound {len(drug_labels)} labels. Starting ingestion...\n")

    # Ingest each label
    results = []
    for i, label in enumerate(drug_labels, 1):
        drug_info = extract_drug_info(label)
        logger.info(f"[{i}/{len(drug_labels)}] Processing: {drug_info['generic_name']}")
        result = await ingest_drug_label(label, dry_run=args.dry_run)
        results.append(result)
        logger.info("")

    # Summary
    logger.info("=" * 60)
    logger.info("INGESTION SUMMARY")
    logger.info("=" * 60)
    total_chunks = sum(r.get("total_chunks", 0) for r in results)
    for r in results:
        brands = ", ".join(r.get("brand_names", [])[:2])
        brand_str = f" ({brands})" if brands else ""
        dry = " [DRY RUN]" if r.get("dry_run") else ""
        logger.info(
            f"  ✓ {r['drug']}{brand_str} — "
            f"{r['sections_ingested']} sections, "
            f"{r.get('total_chunks', 0)} chunks{dry}"
        )
    logger.info(f"\nTotal: {len(results)} drugs, {total_chunks} chunks indexed into Qdrant")
    if not args.dry_run:
        logger.info("\nYou can now ask questions about these drugs in the MediRAG chat!")
        logger.info("Example questions:")
        for r in results[:3]:
            logger.info(f"  - What are the contraindications for {r['drug']}?")
    logger.info("=" * 60)


def main():
    parser = argparse.ArgumentParser(
        description="Ingest FDA drug labels into MediRAG's Qdrant vector store",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python scripts/ingest_fda.py --drugs "metformin,aspirin,warfarin"
  python scripts/ingest_fda.py --preset common
  python scripts/ingest_fda.py --preset diabetes
  python scripts/ingest_fda.py --search "beta blocker" --limit 5
  python scripts/ingest_fda.py --drugs "metformin" --dry-run

Available presets: common, diabetes, cardiology, antibiotics
        """
    )
    parser.add_argument(
        "--drugs",
        type=str,
        help="Comma-separated drug names, e.g. 'metformin,aspirin,warfarin'"
    )
    parser.add_argument(
        "--preset",
        type=str,
        choices=list(PRESETS.keys()),
        help="Use a preset list: common | diabetes | cardiology | antibiotics"
    )
    parser.add_argument(
        "--search",
        type=str,
        help="Free-text search term for FDA API, e.g. 'beta blocker'"
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=10,
        help="Max results when using --search (default: 10)"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Fetch and parse without embedding or storing in Qdrant"
    )

    args = parser.parse_args()
    asyncio.run(run(args))


if __name__ == "__main__":
    main()
