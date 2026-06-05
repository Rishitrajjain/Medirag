"""
main.py
-------
FastAPI application entry point. This is what uvicorn starts.

Responsibilities:
- Create the FastAPI app instance
- Configure CORS (so the Next.js frontend can call the API)
- Mount the router
- Add logging config
- Startup/shutdown lifecycle hooks
"""
import logging
import sys
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.core.config import settings

# ── Logging ───────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO if settings.is_production else logging.DEBUG,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger(__name__)


# ── Lifespan (startup/shutdown hooks) ────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Code before yield = runs on startup.
    Code after yield = runs on shutdown.
    
    We verify the Qdrant collection exists at startup so the first
    request doesn't have to wait for collection creation.
    """
    logger.info("MediRAG starting up...")
    try:
        from app.services.ingest import get_qdrant_client, ensure_collection_exists
        client = get_qdrant_client()
        ensure_collection_exists(client)
        logger.info("Qdrant collection verified ✓")
    except Exception as e:
        logger.warning(f"Could not connect to Qdrant at startup: {e}")
        logger.warning("Make sure Qdrant is running: docker run -p 6333:6333 qdrant/qdrant")

    yield    # app runs here

    logger.info("MediRAG shutting down...")


# ── App ───────────────────────────────────────────────────────────────────────

app = FastAPI(
    title="MediRAG API",
    description="AI-powered clinical knowledge assistant using RAG over medical documents",
    version="1.0.0",
    docs_url="/docs",          # Swagger UI at /docs
    redoc_url="/redoc",        # ReDoc UI at /redoc
    lifespan=lifespan,
)

# CORS: allow the frontend origin to call this API
# In production, replace * with your actual frontend URL
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount all routes under /api/v1
app.include_router(router, prefix="/api/v1")


# ── Entry point for local dev ─────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,           # auto-restart on code changes in dev
        log_level="debug",
    )
