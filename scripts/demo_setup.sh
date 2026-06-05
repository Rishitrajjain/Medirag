#!/usr/bin/env bash
# scripts/demo_setup.sh
# ---------------------
# One command to populate MediRAG with real FDA data for a demo.
# Run this after the backend is running and Qdrant is up.
#
# Usage:
#   bash scripts/demo_setup.sh           # loads 'common' preset (~16 drugs)
#   bash scripts/demo_setup.sh diabetes  # loads diabetes drugs only
#   bash scripts/demo_setup.sh cardiology
#   bash scripts/demo_setup.sh antibiotics

set -e

PRESET=${1:-common}
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"

echo ""
echo "╔══════════════════════════════════════╗"
echo "║   MediRAG FDA Demo Setup             ║"
echo "╚══════════════════════════════════════╝"
echo ""
echo "Preset  : $PRESET"
echo "Root    : $PROJECT_ROOT"
echo ""

# Check Qdrant is up
echo "▶ Checking Qdrant..."
if curl -sf http://localhost:6333/healthz > /dev/null; then
    echo "  ✓ Qdrant is running"
else
    echo "  ✗ Qdrant not reachable. Start it with:"
    echo "    docker run -p 6333:6333 qdrant/qdrant"
    exit 1
fi

# Check backend is up
echo "▶ Checking MediRAG backend..."
if curl -sf http://localhost:8000/api/v1/health > /dev/null; then
    echo "  ✓ Backend is running"
else
    echo "  ✗ Backend not reachable. Start it with:"
    echo "    cd backend && uvicorn main:app --reload"
    exit 1
fi

# Test FDA API
echo ""
echo "▶ Testing FDA API connectivity..."
cd "$PROJECT_ROOT/backend"
python ../scripts/test_fda_api.py

# Ingest
echo ""
echo "▶ Ingesting FDA drug labels (preset: $PRESET)..."
python ../scripts/ingest_fda.py --preset "$PRESET"

echo ""
echo "╔══════════════════════════════════════╗"
echo "║   Setup Complete!                    ║"
echo "╚══════════════════════════════════════╝"
echo ""
echo "Open http://localhost:3000/chat and try:"
echo '  "What are the contraindications for metformin?"'
echo '  "What is the mechanism of action of atorvastatin?"'
echo '  "What are the drug interactions for warfarin?"'
echo ""
