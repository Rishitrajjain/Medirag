"""
eval/ragas_eval.py
------------------
Evaluates the RAG pipeline quality using RAGAS metrics.

RAGAS (RAG Assessment) measures 4 key metrics:

1. FAITHFULNESS (0-1): Does the answer contain only information from the retrieved context?
   - High = no hallucination. LLM sticks to what the docs say.
   - Low = LLM is adding facts not in the context (hallucinating).

2. ANSWER RELEVANCY (0-1): Is the answer actually relevant to the question?
   - High = the answer directly addresses what was asked.
   - Low = the answer is off-topic or too generic.

3. CONTEXT RECALL (0-1): Did the retrieval find all the necessary information?
   - Requires a ground truth answer to compare against.
   - High = the retrieved chunks contain everything needed to answer.
   - Low = the retriever missed important documents.

4. CONTEXT PRECISION (0-1): Are the retrieved chunks actually useful?
   - High = few irrelevant chunks retrieved.
   - Low = lots of noise in the retrieved context.

WHY THIS MATTERS FOR INTERVIEWS:
Most RAG projects just build the pipeline and demo it. Having RAGAS scores
shows you understand evaluation, not just implementation. Interviewers love this.
"""
import asyncio
import json
import httpx
from datasets import Dataset

# If ragas is installed
try:
    from ragas import evaluate
    from ragas.metrics import (
        faithfulness,
        answer_relevancy,
        context_recall,
        context_precision,
    )
    RAGAS_AVAILABLE = True
except ImportError:
    RAGAS_AVAILABLE = False
    print("Install ragas: pip install ragas")


# ── Test Questions ─────────────────────────────────────────────────────────────
# Ideally, create 20-50 of these for a thorough eval.
# Each needs: question, ground_truth answer, and what answer the RAG gives.

TEST_QUESTIONS = [
    {
        "question": "What is the mechanism of action of metformin?",
        "ground_truth": "Metformin decreases hepatic glucose production, decreases intestinal absorption of glucose, and improves insulin sensitivity by increasing peripheral glucose uptake and utilization.",
    },
    {
        "question": "What are the contraindications for aspirin use?",
        "ground_truth": "Aspirin is contraindicated in patients with known allergy, active peptic ulcer disease, bleeding disorders, and children with viral infections due to risk of Reye's syndrome.",
    },
    {
        "question": "What are the diagnostic criteria for Type 2 diabetes?",
        "ground_truth": "Fasting plasma glucose ≥126 mg/dL, 2-hour plasma glucose ≥200 mg/dL during OGTT, HbA1c ≥6.5%, or random plasma glucose ≥200 mg/dL with symptoms.",
    },
]


async def run_rag_query(question: str, api_url: str = "http://localhost:8000") -> dict:
    """Call the live RAG API and return the response."""
    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.post(
            f"{api_url}/api/v1/query",
            json={"question": question, "top_k": 4},
        )
        response.raise_for_status()
        return response.json()


async def build_eval_dataset(api_url: str = "http://localhost:8000") -> dict:
    """
    Run all test questions through the RAG pipeline and collect:
    - questions
    - answers (from RAG)
    - contexts (retrieved chunks)
    - ground_truths (our reference answers)
    
    This is the format RAGAS expects.
    """
    questions = []
    answers = []
    contexts = []
    ground_truths = []

    print(f"Running {len(TEST_QUESTIONS)} questions through RAG pipeline...")

    for i, item in enumerate(TEST_QUESTIONS):
        print(f"  [{i+1}/{len(TEST_QUESTIONS)}] {item['question'][:60]}...")
        try:
            result = await run_rag_query(item["question"], api_url)
            questions.append(item["question"])
            answers.append(result["answer"])
            contexts.append([s["text"] for s in result["sources"]])
            ground_truths.append(item["ground_truth"])
        except Exception as e:
            print(f"    ERROR: {e}")
            continue

    return {
        "question": questions,
        "answer": answers,
        "contexts": contexts,
        "ground_truth": ground_truths,
    }


def evaluate_rag(data: dict) -> dict:
    """
    Run RAGAS evaluation and return scores.
    """
    if not RAGAS_AVAILABLE:
        print("RAGAS not installed. Run: pip install ragas")
        return {}

    dataset = Dataset.from_dict(data)

    scores = evaluate(
        dataset=dataset,
        metrics=[
            faithfulness,
            answer_relevancy,
            context_recall,
            context_precision,
        ],
    )

    return scores


async def main():
    print("=" * 60)
    print("MediRAG — RAGAS Evaluation")
    print("=" * 60)

    # Step 1: Build dataset
    data = await build_eval_dataset()
    print(f"\nCollected {len(data['question'])} Q&A pairs for evaluation\n")

    # Save raw data
    with open("eval_dataset.json", "w") as f:
        json.dump(data, f, indent=2)
    print("Saved raw dataset to eval_dataset.json")

    # Step 2: Evaluate
    if RAGAS_AVAILABLE:
        print("\nRunning RAGAS evaluation...")
        scores = evaluate_rag(data)

        print("\n" + "=" * 60)
        print("RAGAS SCORES")
        print("=" * 60)
        for metric, score in scores.items():
            status = "✓" if score > 0.7 else "⚠" if score > 0.5 else "✗"
            print(f"  {status} {metric:<25} {score:.4f}")
        print("=" * 60)

        # Save scores
        with open("ragas_scores.json", "w") as f:
            json.dump(dict(scores), f, indent=2)
        print("\nSaved scores to ragas_scores.json")
        print("\nTIP: Include these scores in your README/resume!")
    else:
        print("\nSkipping RAGAS eval — install ragas package to enable")
        print("The eval_dataset.json is ready for manual inspection.")


if __name__ == "__main__":
    asyncio.run(main())
