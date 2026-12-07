"""JobGraph search evaluation comparing keyword, semantic, hybrid, and hybrid_reranked."""

import json
import math
from pathlib import Path
import time
from typing import Any

import numpy as np
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.job import JGSearchEvalRun
from app.schemas.search import SearchFilters, SearchRequest
from app.services.ingestion import normalize_skill
from app.services.search_engine import search_engine

BENCHMARK_PATH = Path(__file__).resolve().parents[3] / "data" / "eval_benchmark.json"


def _ndcg(rels: list[int], k: int) -> float:
    dcg = sum(r / math.log2(i + 2) for i, r in enumerate(rels[:k]))
    idcg = sum(r / math.log2(i + 2) for i, r in enumerate(sorted(rels, reverse=True)[:k]))
    return dcg / idcg if idcg > 0 else 0.0


async def run_search_evaluation(db: AsyncSession, k: int = 5) -> JGSearchEvalRun:
    t0 = time.perf_counter()
    queries = []
    if BENCHMARK_PATH.exists():
        queries = json.loads(BENCHMARK_PATH.read_text(encoding="utf-8")).get("retrieval_queries", [])

    methods = ["keyword", "semantic", "hybrid", "hybrid_reranked"]
    metrics_by_method: dict[str, Any] = {}

    for method in methods:
        p_list, r_list, mrr_list, ndcg_list, lats = [], [], [], [], []
        for q in queries:
            req = SearchRequest(
                query=q["query"],
                filters=SearchFilters(**q.get("filters", {})),
                retrieval_method=method,  # type: ignore[arg-type]
                top_k=k,
                page_size=k,
            )
            resp = await search_engine.search(db, req)
            lats.append(resp.latency_ms)

            exp_kw = [kw.lower() for kw in q.get("expected_title_keywords", [])]
            exp_sk = {normalize_skill(s) for s in q.get("expected_skills", [])}
            rels = []
            for item in resp.results[:k]:
                t_hit = any(kw in item.title.lower() for kw in exp_kw)
                s_hit = len(exp_sk & {normalize_skill(s) for s in item.required_skills + item.preferred_skills}) > 0
                rels.append(1 if (t_hit and s_hit) else 0)

            hits = sum(rels)
            p_list.append(hits / k)
            r_list.append(1.0 if hits > 0 else 0.0)
            first = next((i + 1 for i, r in enumerate(rels) if r == 1), None)
            mrr_list.append((1.0 / first) if first else 0.0)
            ndcg_list.append(_ndcg(rels, k))

        n = max(len(queries), 1)
        metrics_by_method[method] = {
            "precision_at_k": round(sum(p_list) / n, 4),
            "recall_at_k": round(sum(r_list) / n, 4),
            "mrr": round(sum(mrr_list) / n, 4),
            "ndcg_at_k": round(sum(ndcg_list) / n, 4),
            "p50_latency_ms": round(float(np.percentile(lats, 50)) if lats else 0.0, 2),
            "p95_latency_ms": round(float(np.percentile(lats, 95)) if lats else 0.0, 2),
        }

    run = JGSearchEvalRun(
        metrics_by_method=metrics_by_method,
        duration_ms=round((time.perf_counter() - t0) * 1000.0, 2),
    )
    db.add(run)
    await db.commit()
    await db.refresh(run)
    return run
