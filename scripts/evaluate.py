"""Deterministic, no-API retrieval smoke benchmark. Run from the project root."""

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app.ingest import chunk_file
from app.retrieval import search

CASES = [
    ("What happens to inventory when a payment is declined?", "shop/orders.py"),
    ("How does calculate_total apply discounts and delivery charges?", "shop/pricing.py"),
    ("How does the TTL cache expire entries?", "shop/cache.py"),
    ("Where is insufficient inventory rejected?", "shop/inventory.py"),
    ("How does the payment gateway avoid repeated charges?", "shop/payments.py"),
    ("Where is the service constructed with initial stock?", "shop/api.py"),
    ("What is the maximum discount percent?", "shop/pricing.py"),
    ("How is inventory restored after failure?", "shop/inventory.py"),
    ("What does checkout do for a completed order ID?", "shop/orders.py"),
    ("Where are cache entries assigned an expiration time?", "shop/cache.py"),
    ("What token causes a simulated payment decline?", "shop/payments.py"),
    ("Where is the delivery fee waived?", "shop/pricing.py"),
]


def main():
    chunks = []
    for path in sorted((ROOT / "demo").rglob("*")):
        if path.is_file() and path.suffix in {".py", ".md"}:
            chunks.extend(
                chunk_file(
                    {
                        "path": path.relative_to(ROOT / "demo").as_posix(),
                        "content": path.read_text(encoding="utf-8"),
                    }
                )
            )
    results = []
    for question, expected in CASES:
        sources = search(chunks, question, limit=5)
        rank = next((i for i, s in enumerate(sources, 1) if s["path"] == expected), None)
        results.append(
            {
                "question": question,
                "expected": expected,
                "rank": rank,
                "retrieved": [s["path"] for s in sources],
            }
        )
    report = {
        "status": "complete",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "scope": "Small, developer-authored smoke benchmark on Atlas Shop. Measures expected-file retrieval, not answer correctness or generalization. No held-out corpus or model-judged scoring. Dense embeddings and live generation are not evaluated here.",
        "mode": "BM25 + symbol reranking (offline)",
        "questions": len(results),
        "chunks": len(chunks),
        "hit_rate_at_5": sum(r["rank"] is not None for r in results) / len(results),
        "mrr": sum(1 / r["rank"] if r["rank"] else 0 for r in results) / len(results),
        "results": results,
    }
    (ROOT / "artifacts").mkdir(exist_ok=True)
    (ROOT / "artifacts" / "evaluation.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Hit@5: {report['hit_rate_at_5']:.1%} | MRR: {report['mrr']:.3f} | {len(results)} questions")
    return report


if __name__ == "__main__":
    main()
