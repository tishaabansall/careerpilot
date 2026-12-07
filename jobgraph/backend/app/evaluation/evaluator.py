"""JobGraph search evaluation: Precision@K, Recall@K, MRR, NDCG@K, p50/p95 latency."""

import math
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.retrieval.engine import search_jobs
from app.schemas.search import EvaluationMetricsItem, EvaluationResponse, SearchFilters

DEFAULT_EVAL_QUERIES: list[dict[str, Any]] = [
    {"query": "Python internship involving LLMs and RAG", "expected_keywords": ["python", "llm", "rag"]},
    {"query": "Backend engineering internship with FastAPI", "expected_keywords": ["backend", "fastapi", "python"]},
    {"query": "Machine learning internship involving NLP", "expected_keywords": ["machine learning", "nlp"]},
    {"query": "C++ developer internship in Bangalore", "expected_keywords": ["c++", "bangalore"]},
]


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    sorted_vals = sorted(values)
    idx = min(len(sorted_vals) - 1, max(0, int(math.ceil((pct / 100.0) * len(sorted_vals))) - 1))
    return round(sorted_vals[idx], 2)


async def run_evaluation(db: AsyncSession, k: int = 5) -> EvaluationResponse:
    methods: list[str] = ["keyword", "semantic", "hybrid", "hybrid_reranked"]
    metrics_list: list[EvaluationMetricsItem] = []

    for method in methods:
        precisions: list[float] = []
        recalls: list[float] = []
        mrrs: list[float] = []
        ndcgs: list[float] = []
        latencies: list[float] = []

        for item in DEFAULT_EVAL_QUERIES:
            results, _, latency_ms = await search_jobs(
                db,
                query=item["query"],
                filters=SearchFilters(),
                method=method,  # type: ignore[arg-type]
                top_k=k,
                page=1,
                page_size=k,
            )
            latencies.append(latency_ms)
            expected = [kw.lower() for kw in item["expected_keywords"]]

            rels: list[int] = []
            for r in results:
                blob = f"{r.title} {r.location} {' '.join(r.required_skills)} {r.job_description}".lower()
                is_rel = 1 if any(kw in blob for kw in expected) else 0
                rels.append(is_rel)

            hits = sum(rels)
            precisions.append(hits / max(len(results), 1))
            recalls.append(1.0 if hits > 0 else 0.0)

            rr = 0.0
            for idx, rel in enumerate(rels):
                if rel == 1:
                    rr = 1.0 / (idx + 1)
                    break
            mrrs.append(rr)

            dcg = sum(rel / math.log2(idx + 2) for idx, rel in enumerate(rels))
            ideal = sorted(rels, reverse=True)
            idcg = sum(rel / math.log2(idx + 2) for idx, rel in enumerate(ideal)) or 1.0
            ndcgs.append(dcg / idcg)

        n = len(DEFAULT_EVAL_QUERIES) or 1
        metrics_list.append(
            EvaluationMetricsItem(
                method=method,
                precision_at_5=round(sum(precisions) / n, 4),
                recall_at_5=round(sum(recalls) / n, 4),
                mrr=round(sum(mrrs) / n, 4),
                ndcg_at_5=round(sum(ndcgs) / n, 4),
                p50_latency_ms=_percentile(latencies, 50),
                p95_latency_ms=_percentile(latencies, 95),
            )
        )

    return EvaluationResponse(
        dataset_queries=len(DEFAULT_EVAL_QUERIES),
        evaluated_at=datetime.now(timezone.utc),
        metrics=metrics_list,
    )
