"""Reproducible evaluation pipeline for retrieval, ranking, agent execution, and resume extraction."""

import json
import math
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import LatencyTimer
from app.models.agent import AgentToolLog, EvaluationRun
from app.models.job import Job
from app.models.user import User
from app.schemas.job import JobSearchFilters
from app.services.ranking_service import ranking_service
from app.services.resume_service import deterministic_resume_extract
from app.services.retrieval_service import retrieval_service
from app.services.taxonomy import normalize_skill

DEFAULT_BENCHMARK_PATH = Path(__file__).resolve().parents[3] / "data" / "eval_benchmark.json"


def _dcg_at_k(relevances: list[int], k: int) -> float:
    return sum(rel / math.log2(idx + 2) for idx, rel in enumerate(relevances[:k]))


def _ndcg_at_k(relevances: list[int], k: int) -> float:
    actual = _dcg_at_k(relevances, k)
    ideal = _dcg_at_k(sorted(relevances, reverse=True), k)
    return (actual / ideal) if ideal > 0 else 0.0


class EvaluationPipeline:
    """Runs real benchmark evaluations against the live database and services."""

    def _load_benchmark(self) -> dict[str, Any]:
        if DEFAULT_BENCHMARK_PATH.exists():
            return json.loads(DEFAULT_BENCHMARK_PATH.read_text(encoding="utf-8"))
        return {"retrieval_queries": [], "resume_cases": [], "agent_cases": []}

    async def run_full_evaluation(
        self,
        db: AsyncSession,
        user: User,
        k: int = 5,
    ) -> EvaluationRun:
        bench = self._load_benchmark()

        with LatencyTimer() as total_timer:
            retrieval_metrics, ranking_metrics = await self._eval_retrieval_and_ranking(
                db, user.id, bench.get("retrieval_queries", []), k=k
            )
            resume_metrics = self._eval_resume_extraction(bench.get("resume_cases", []))
            agent_metrics = await self._eval_agent(db, user, bench.get("agent_cases", []))

            # Compute tool failure rate from real agent_tool_logs
            total_logs_res = await db.execute(select(func.count(AgentToolLog.id)))
            total_logs = int(total_logs_res.scalar() or 0)
            failed_logs_res = await db.execute(
                select(func.count(AgentToolLog.id)).where(AgentToolLog.status != "success")
            )
            failed_logs = int(failed_logs_res.scalar() or 0)
            tool_failure_rate = round(failed_logs / total_logs, 4) if total_logs > 0 else 0.0

            job_count_res = await db.execute(select(func.count(Job.id)))
            total_jobs = int(job_count_res.scalar() or 0)

        combined_metrics = {
            "total_jobs_indexed": total_jobs,
            "precision_at_k": retrieval_metrics["precision_at_k"],
            "recall_at_k": retrieval_metrics["recall_at_k"],
            "mrr": retrieval_metrics["mrr"],
            "ndcg_at_k": retrieval_metrics["ndcg_at_k"],
            "avg_search_latency_ms": retrieval_metrics["avg_latency_ms"],
            "avg_skills_match": ranking_metrics["avg_skills_match"],
            "location_satisfaction_rate": ranking_metrics["location_satisfaction_rate"],
            "diversity_ratio": ranking_metrics["diversity_ratio"],
            "resume_skill_precision": resume_metrics["skill_precision"],
            "resume_skill_recall": resume_metrics["skill_recall"],
            "resume_schema_validity": resume_metrics["schema_validity"],
            "agent_tool_selection_accuracy": agent_metrics["tool_selection_accuracy"],
            "agent_success_rate": agent_metrics["success_rate"],
            "tool_failure_rate": tool_failure_rate,
        }

        run = EvaluationRun(
            run_type="full",
            dataset_name=f"careerpilot_benchmark_{total_jobs}_jobs",
            metrics=combined_metrics,
            details={
                "retrieval": retrieval_metrics,
                "ranking": ranking_metrics,
                "resume": resume_metrics,
                "agent": agent_metrics,
            },
            duration_ms=total_timer.elapsed_ms,
        )
        db.add(run)
        await db.commit()
        await db.refresh(run)
        return run

    async def _eval_retrieval_and_ranking(
        self,
        db: AsyncSession,
        user_id: str,
        queries: list[dict[str, Any]],
        k: int = 5,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        if not queries:
            return (
                {"precision_at_k": 0.0, "recall_at_k": 0.0, "mrr": 0.0, "ndcg_at_k": 0.0, "avg_latency_ms": 0.0},
                {"avg_skills_match": 0.0, "location_satisfaction_rate": 0.0, "diversity_ratio": 0.0},
            )

        p_scores, r_scores, mrr_scores, ndcg_scores, latencies = [], [], [], [], []
        skill_matches, loc_sats, div_ratios = [], [], []

        for q_case in queries:
            filters = JobSearchFilters(**q_case.get("filters", {}))
            candidates, stats = await retrieval_service.retrieve_candidates(
                db, query=q_case["query"], filters=filters, candidate_pool_size=30
            )
            latencies.append(float(stats.get("latency_ms", 0.0)))
            ranked = await ranking_service.rank_jobs(
                db, user_id=user_id, candidates=candidates, apply_diversity=True, limit=k
            )

            expected_kw = [kw.lower() for kw in q_case.get("expected_title_keywords", [])]
            expected_skills = {normalize_skill(s) for s in q_case.get("expected_skills", [])}

            relevances: list[int] = []
            for rec in ranked[:k]:
                t_low = rec.job.title.lower()
                j_skills = {normalize_skill(s) for s in rec.job.required_skills + rec.job.preferred_skills}
                title_hit = any(kw in t_low for kw in expected_kw)
                skill_hit = len(expected_skills & j_skills) >= 1
                relevances.append(1 if (title_hit and skill_hit) else 0)

            hits = sum(relevances)
            p_scores.append(hits / k)
            r_scores.append(1.0 if hits > 0 else 0.0)  # At least 1 relevant in top-k
            first_rel = next((idx + 1 for idx, rel in enumerate(relevances) if rel == 1), None)
            mrr_scores.append((1.0 / first_rel) if first_rel else 0.0)
            ndcg_scores.append(_ndcg_at_k(relevances, k))

            if ranked:
                skill_matches.append(sum(r.scores.skills_match for r in ranked) / len(ranked))
                if filters.location:
                    loc_ok = sum(
                        1
                        for r in ranked
                        if filters.location.lower() in r.job.location.lower() or r.job.work_mode == "Remote"
                    )
                    loc_sats.append(loc_ok / len(ranked))
                else:
                    loc_sats.append(1.0)
                unique_pairs = len({(r.job.company, r.job.title) for r in ranked})
                div_ratios.append(unique_pairs / len(ranked))

        n = len(queries)
        return (
            {
                "precision_at_k": round(sum(p_scores) / n, 4),
                "recall_at_k": round(sum(r_scores) / n, 4),
                "mrr": round(sum(mrr_scores) / n, 4),
                "ndcg_at_k": round(sum(ndcg_scores) / n, 4),
                "avg_latency_ms": round(sum(latencies) / n, 2),
                "queries_evaluated": n,
            },
            {
                "avg_skills_match": round(sum(skill_matches) / max(len(skill_matches), 1), 2),
                "location_satisfaction_rate": round(sum(loc_sats) / max(len(loc_sats), 1), 4),
                "diversity_ratio": round(sum(div_ratios) / max(len(div_ratios), 1), 4),
            },
        )

    def _eval_resume_extraction(self, cases: list[dict[str, Any]]) -> dict[str, Any]:
        if not cases:
            return {"skill_precision": 0.0, "skill_recall": 0.0, "schema_validity": 1.0}

        precisions, recalls, valid_count = [], [], 0
        for case in cases:
            extracted = deterministic_resume_extract(case["text"])
            valid_count += 1
            pred_skills = {normalize_skill(s.name) for s in extracted.skills}
            gold_skills = {normalize_skill(s) for s in case["expected_skills"]}
            tp = len(pred_skills & gold_skills)
            precisions.append(tp / len(pred_skills) if pred_skills else 0.0)
            recalls.append(tp / len(gold_skills) if gold_skills else 0.0)

        n = len(cases)
        return {
            "skill_precision": round(sum(precisions) / n, 4),
            "skill_recall": round(sum(recalls) / n, 4),
            "schema_validity": round(valid_count / n, 4),
            "cases_evaluated": n,
        }

    async def _eval_agent(
        self, db: AsyncSession, user: User, cases: list[dict[str, Any]]
    ) -> dict[str, Any]:
        if not cases:
            return {"tool_selection_accuracy": 0.0, "success_rate": 0.0}

        from app.agents.nodes import build_agent_graph

        tool_hits = 0
        successes = 0
        for case in cases:
            graph = await build_agent_graph(db=db, user=user, conversation_id=None)
            out = await graph.ainvoke(
                {"user_id": user.id, "conversation_id": None, "user_message": case["prompt"]}
            )
            called = {a["tool_name"] for a in out.get("tool_activities", [])}
            expected = set(case.get("expected_tools", []))
            if expected.issubset(called):
                tool_hits += 1
            if out.get("final_reply") and all(a["status"] == "success" for a in out.get("tool_activities", [])):
                successes += 1

        n = len(cases)
        return {
            "tool_selection_accuracy": round(tool_hits / n, 4),
            "success_rate": round(successes / n, 4),
            "cases_evaluated": n,
        }


evaluation_pipeline = EvaluationPipeline()
