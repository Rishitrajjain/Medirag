"""
scripts/test_fda_api.py
-----------------------
Quick test to verify the FDA API is reachable and returning data.
Run this BEFORE running ingest_fda.py to make sure everything is working.
No API keys, no Qdrant, no OpenAI — just HTTP.

Usage:
  python scripts/test_fda_api.py
"""
import asyncio
import httpx
import json


async def test_fda_api():
    print("Testing FDA open.fda.gov API...")
    print("=" * 50)

    test_drugs = ["metformin", "aspirin", "warfarin"]

    async with httpx.AsyncClient(timeout=20.0) as client:
        for drug in test_drugs:
            url = "https://api.fda.gov/drug/label.json"
            params = {
                "search": f'openfda.generic_name:"{drug}"',
                "limit": 1,
            }
            try:
                res = await client.get(url, params=params)
                if res.status_code == 200:
                    data = res.json()
                    results = data.get("results", [])
                    if results:
                        label = results[0]
                        openfda = label.get("openfda", {})
                        generic = openfda.get("generic_name", ["?"])[0]
                        brand = openfda.get("brand_name", ["?"])[0]
                        sections = [k for k in label.keys() if not k.startswith("openfda") and k != "set_id" and k != "id" and k != "effective_time" and k != "version"]
                        print(f"✓ {drug}")
                        print(f"  Generic: {generic}")
                        print(f"  Brand:   {brand}")
                        print(f"  Sections available: {', '.join(sections[:6])}...")
                    else:
                        print(f"✗ {drug} — no results")
                else:
                    print(f"✗ {drug} — HTTP {res.status_code}")
            except Exception as e:
                print(f"✗ {drug} — error: {e}")
            print()

    print("=" * 50)
    print("If all drugs show ✓, you're ready to run ingest_fda.py")


if __name__ == "__main__":
    asyncio.run(test_fda_api())
