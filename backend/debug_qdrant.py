"""
Run this in your backend terminal to see exactly what's stored in Qdrant.
It will show you the payload structure of the first 3 points.

Usage:
  cd C:\Users\RISHIT\OneDrive\Desktop\Medirag\backend
  venv\Scripts\activate
  python debug_qdrant.py
"""
import sys
sys.path.insert(0, ".")

from app.core.config import settings
from app.services.ingest import get_qdrant_client

client = get_qdrant_client()

# Get first 3 points from collection
results, _ = client.scroll(
    collection_name=settings.qdrant_collection,
    limit=3,
    with_payload=True,
    with_vectors=False,
)

print(f"\nTotal points found: checking first 3...\n")
for i, point in enumerate(results):
    print(f"--- Point {i+1} ---")
    print(f"ID: {point.id}")
    payload = point.payload or {}
    print(f"Payload keys: {list(payload.keys())}")
    print(f"doc_id: {payload.get('doc_id', 'NOT FOUND')}")
    print(f"filename: {payload.get('filename', 'NOT FOUND')}")
    node_content = payload.get("_node_content", "NOT FOUND")
    if isinstance(node_content, str):
        print(f"_node_content type: string (first 100 chars): {node_content[:100]}")
    elif isinstance(node_content, dict):
        print(f"_node_content type: dict, keys: {list(node_content.keys())}")
        print(f"text preview: {node_content.get('text', '')[:100]}")
    else:
        print(f"_node_content: {node_content}")
    print()
