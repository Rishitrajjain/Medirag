"""
services/pubmed.py
------------------
Fetches real medical abstracts from PubMed's free E-utilities API.
No API key required — just an email address for polite usage.

PubMed has 35+ million citations. We can:
1. Search → get PMIDs (article IDs)
2. Fetch → get full abstract text for those PMIDs
3. Optionally ingest → embed the abstracts into Qdrant for RAG

This turns MediRAG into a live medical knowledge base, not just 
a static document search tool.

API DOCS: https://www.ncbi.nlm.nih.gov/books/NBK25501/
"""
import uuid
import logging
import httpx
import xml.etree.ElementTree as ET
from typing import Optional

from app.core.config import settings
from app.models.schemas import PubMedArticle, PubMedSearchResponse
from app.services.ingest import ingest_text

logger = logging.getLogger(__name__)

PUBMED_BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"


async def search_pubmed(query: str, max_results: int = 10) -> list[str]:
    """
    Step 1: ESearch — returns a list of PMIDs matching the query.
    
    PMIDs are PubMed's unique article identifiers (like "38734561").
    """
    params = {
        "db": "pubmed",
        "term": query,
        "retmax": max_results,
        "retmode": "json",
        "email": settings.pubmed_email,
        "tool": "medirag",
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.get(f"{PUBMED_BASE}/esearch.fcgi", params=params)
        response.raise_for_status()
        data = response.json()

    pmids = data.get("esearchresult", {}).get("idlist", [])
    logger.info(f"PubMed search '{query}' → {len(pmids)} PMIDs")
    return pmids


async def fetch_pubmed_articles(pmids: list[str]) -> list[PubMedArticle]:
    """
    Step 2: EFetch — fetch full article metadata + abstracts for a list of PMIDs.
    PubMed returns XML; we parse it manually.
    """
    if not pmids:
        return []

    params = {
        "db": "pubmed",
        "id": ",".join(pmids),
        "retmode": "xml",
        "rettype": "abstract",
        "email": settings.pubmed_email,
        "tool": "medirag",
    }

    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.get(f"{PUBMED_BASE}/efetch.fcgi", params=params)
        response.raise_for_status()
        xml_data = response.text

    return _parse_pubmed_xml(xml_data)


def _parse_pubmed_xml(xml_text: str) -> list[PubMedArticle]:
    """
    Parse PubMed's XML response to extract key fields.
    
    PubMed XML is nested and verbose. We extract:
    - PMID, Title, Abstract, Authors, Publication date
    """
    articles = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as e:
        logger.error(f"Failed to parse PubMed XML: {e}")
        return []

    for article_el in root.findall(".//PubmedArticle"):
        try:
            pmid = article_el.findtext(".//PMID", "")
            title = article_el.findtext(".//ArticleTitle", "No title")

            # Abstract can have multiple sections (background, methods, results, etc.)
            abstract_parts = article_el.findall(".//AbstractText")
            abstract = " ".join(
                (el.get("Label", "") + ": " if el.get("Label") else "") + (el.text or "")
                for el in abstract_parts
            ).strip()

            # Authors: LastName + ForeName
            authors = []
            for author in article_el.findall(".//Author"):
                last = author.findtext("LastName", "")
                first = author.findtext("ForeName", "")
                if last:
                    authors.append(f"{last} {first}".strip())

            # Publication date
            pub_date_el = article_el.find(".//PubDate")
            pub_date = ""
            if pub_date_el is not None:
                year = pub_date_el.findtext("Year", "")
                month = pub_date_el.findtext("Month", "")
                pub_date = f"{month} {year}".strip() if month else year

            if abstract:    # only include articles with abstracts
                articles.append(PubMedArticle(
                    pmid=pmid,
                    title=title,
                    abstract=abstract,
                    authors=authors[:5],    # limit to 5 authors
                    published_date=pub_date,
                    url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
                ))
        except Exception as e:
            logger.warning(f"Failed to parse article: {e}")
            continue

    return articles


async def search_and_ingest_pubmed(
    query: str,
    max_results: int = 10,
    ingest: bool = False,
) -> PubMedSearchResponse:
    """
    Full PubMed flow: search → fetch → optionally ingest into Qdrant.
    
    When ingest=True, each abstract is treated as a document and embedded
    into Qdrant so users can ask RAG questions about it immediately.
    """
    pmids = await search_pubmed(query, max_results)
    articles = await fetch_pubmed_articles(pmids)

    if ingest and articles:
        logger.info(f"Ingesting {len(articles)} PubMed abstracts into Qdrant...")
        for article in articles:
            doc_id = f"pubmed_{article.pmid}"
            text = f"Title: {article.title}\n\nAbstract: {article.abstract}"
            await ingest_text(
                text=text,
                doc_id=doc_id,
                filename=f"PubMed_{article.pmid}.txt",
                doc_type="pubmed",
                conditions=[],
                drugs=[],
                page=1,
                source_url=article.url,
            )

    return PubMedSearchResponse(
        query=query,
        articles=articles,
        ingested=ingest,
    )
