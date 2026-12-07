"""LangGraph agent workflow nodes and conditional routing."""

import json
import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.state import AgentState
from app.agents.tools import CareerAgentToolkit
from app.core.config import get_settings
from app.core.logging import get_logger
from app.models.job import Job, SavedJob
from app.models.user import User
from app.services.memory_service import memory_service

logger = get_logger(__name__)

KNOWN_CITIES = ["bangalore", "bengaluru", "hyderabad", "pune", "mumbai", "delhi", "chennai", "remote", "san francisco", "london"]


def _extract_search_constraints(message: str, memory_ctx: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    lowered = message.lower()
    filters: dict[str, Any] = {}

    for city in KNOWN_CITIES:
        if city in lowered:
            if city == "remote":
                filters["work_mode"] = "Remote"
            else:
                filters["location"] = "Bangalore" if city == "bengaluru" else city.title()
            break

    if "intern" in lowered:
        filters["job_type"] = "Internship"
    elif "full-time" in lowered or "full time" in lowered:
        filters["job_type"] = "Full-time"

    stipend_m = re.search(r"(?:above|over|minimum|min|>=|at least)\s*(?:₹|rs\.?|inr|\$)?\s*([\d,]{4,8})", lowered)
    if stipend_m:
        filters["min_compensation"] = float(stipend_m.group(1).replace(",", ""))

    if memory_ctx.get("explicit_preferences", {}).get("exclude_unpaid"):
        filters["exclude_unpaid"] = True

    return message, filters


async def build_agent_graph(db: AsyncSession, user: User, conversation_id: str | None = None):
    """Compile and return a LangGraph StateGraph bound to the current DB session and user."""
    from langgraph.graph import END, StateGraph

    toolkit = CareerAgentToolkit(db=db, user=user, conversation_id=conversation_id)
    settings = get_settings()

    async def understand_and_classify(state: AgentState) -> dict[str, Any]:
        msg = state["user_message"]
        low = msg.lower()

        if any(w in low for w in ["remember", "don't want", "do not want", "also interested", "update my preference", "exclude"]):
            intent = "memory_update"
        elif any(w in low for w in ["compare", "versus", "vs"]):
            intent = "compare_jobs"
        elif any(w in low for w in ["skill gap", "missing", "what skills", "learn next", "roadmap", "prepare"]):
            intent = "skill_gap_or_roadmap"
        elif any(w in low for w in ["saved", "shortlist", "bookmark"]):
            intent = "saved_jobs"
        elif any(w in low for w in ["application", "applied", "status", "tracker", "interview"]):
            intent = "application_tracking"
        elif any(w in low for w in ["why did you recommend", "why this job", "explain"]):
            intent = "explain_recommendation"
        elif any(w in low for w in ["resume", "cv"]):
            intent = "resume_analysis"
        elif any(w in low for w in ["find", "search", "show", "recommend", "best", "jobs", "internship", "roles"]):
            intent = "job_search_recommend"
        else:
            intent = "general_career_advice"

        return {
            "intent": intent,
            "iteration": 0,
            "max_iterations": 4,
            "tool_activities": [],
            "tool_results": [],
            "recommended_jobs": [],
            "memory_updates": [],
            "provider_mode": "openai" if settings.is_llm_configured else "deterministic_fallback",
        }

    async def retrieve_context(state: AgentState) -> dict[str, Any]:
        result, activity = await toolkit.execute_tool("get_user_memory", {"user_id": user.id})
        activities = list(state.get("tool_activities", []))
        activities.append(activity)
        return {
            "profile_context": {
                "summary": result.get("profile_summary"),
                "skills": result.get("skills", []),
                "experience_level": result.get("experience_level"),
            },
            "memory_context": result.get("memory", {}),
            "tool_activities": activities,
        }

    async def select_tools(state: AgentState) -> dict[str, Any]:
        msg = state["user_message"]
        intent = state["intent"]
        mem_ctx = state.get("memory_context", {})
        planned: list[dict[str, Any]] = []

        if intent == "memory_update":
            updates = await memory_service.parse_and_apply_conversational_preference(db, user.id, msg)
            state_updates = list(state.get("memory_updates", [])) + updates
            # Also search/recommend after preference update so user gets immediate updated matches
            planned.append({"tool_name": "recommend_jobs", "args": {"user_id": user.id, "limit": 4}})
            return {"planned_tools": planned, "memory_updates": state_updates}

        if intent == "job_search_recommend":
            low = msg.lower()
            if "matching my profile" in low or "best for my" in low or "recommend" in low:
                planned.append({"tool_name": "recommend_jobs", "args": {"user_id": user.id, "limit": 5}})
            else:
                q, filters = _extract_search_constraints(msg, mem_ctx)
                planned.append({"tool_name": "search_jobs", "args": {"query": q, "filters": filters, "limit": 5}})

        elif intent == "compare_jobs":
            # Pull user's saved jobs or top recommended jobs to compare
            saved_res = await db.execute(
                select(SavedJob.job_id).where(SavedJob.user_id == user.id).limit(3)
            )
            job_ids = list(saved_res.scalars().all())
            if len(job_ids) < 2:
                rec_res, rec_act = await toolkit.execute_tool("recommend_jobs", {"user_id": user.id, "limit": 3})
                state["tool_activities"].append(rec_act)
                job_ids = [j["job"]["id"] for j in rec_res.get("jobs", [])[:3]]
            if job_ids:
                planned.append({"tool_name": "compare_jobs", "args": {"job_ids": job_ids}})

        elif intent == "skill_gap_or_roadmap":
            # Find top recommended or saved job to ground skill gap analysis
            saved_res = await db.execute(select(SavedJob.job_id).where(SavedJob.user_id == user.id).limit(1))
            target_job_id = saved_res.scalar_one_or_none()
            if not target_job_id:
                q, filters = _extract_search_constraints(msg, mem_ctx)
                s_res, s_act = await toolkit.execute_tool(
                    "search_jobs", {"query": q, "filters": filters, "limit": 1}
                )
                state["tool_activities"].append(s_act)
                jobs = s_res.get("jobs", [])
                if jobs:
                    target_job_id = jobs[0]["job"]["id"]
            if target_job_id:
                tool_name = "generate_learning_plan" if any(w in msg.lower() for w in ["learn next", "roadmap", "plan"]) else "analyze_skill_gap"
                planned.append({"tool_name": tool_name, "args": {"user_id": user.id, "job_id": target_job_id}})

        elif intent == "saved_jobs":
            saved_res = await db.execute(
                select(Job.id).join(SavedJob, SavedJob.job_id == Job.id).where(SavedJob.user_id == user.id).limit(5)
            )
            ids = list(saved_res.scalars().all())
            if ids:
                planned.append({"tool_name": "compare_jobs", "args": {"job_ids": ids}})
            else:
                planned.append({"tool_name": "recommend_jobs", "args": {"user_id": user.id, "limit": 4}})

        elif intent == "application_tracking":
            planned.append({"tool_name": "get_application_status", "args": {"user_id": user.id}})

        elif intent == "resume_analysis":
            planned.append({"tool_name": "analyze_resume", "args": {}})

        else:
            planned.append({"tool_name": "recommend_jobs", "args": {"user_id": user.id, "limit": 3}})

        return {"planned_tools": planned}

    async def execute_tools(state: AgentState) -> dict[str, Any]:
        planned = state.get("planned_tools", [])
        activities = list(state.get("tool_activities", []))
        results = list(state.get("tool_results", []))
        rec_jobs = list(state.get("recommended_jobs", []))

        for item in planned:
            res, act = await toolkit.execute_tool(item["tool_name"], item.get("args", {}))
            activities.append(act)
            results.append({"tool_name": item["tool_name"], "result": res})
            if "jobs" in res and isinstance(res["jobs"], list):
                rec_jobs = res["jobs"]

        return {
            "planned_tools": [],
            "tool_activities": activities,
            "tool_results": results,
            "recommended_jobs": rec_jobs,
            "iteration": state.get("iteration", 0) + 1,
        }

    async def validate_results(state: AgentState) -> dict[str, Any]:
        # Fallback retry with relaxed filters if filtered search returned 0 jobs on first attempt
        results = state.get("tool_results", [])
        iteration = state.get("iteration", 0)
        max_iter = state.get("max_iterations", 4)

        if iteration < max_iter and results:
            last = results[-1]
            if last["tool_name"] == "search_jobs" and len(last["result"].get("jobs", [])) == 0:
                return {
                    "needs_more_tools": True,
                    "planned_tools": [
                        {
                            "tool_name": "search_jobs",
                            "args": {"query": state["user_message"], "filters": {}, "limit": 5},
                        }
                    ],
                }
        return {"needs_more_tools": False}

    def route_after_validation(state: AgentState) -> str:
        if state.get("needs_more_tools") and state.get("iteration", 0) < state.get("max_iterations", 4):
            return "execute_tools"
        return "generate_response"

    async def generate_response(state: AgentState) -> dict[str, Any]:
        tool_results = state.get("tool_results", [])
        mem_updates = state.get("memory_updates", [])
        profile_ctx = state.get("profile_context", {})
        token_usage = None

        if settings.is_llm_configured:
            try:
                from openai import AsyncOpenAI

                client = AsyncOpenAI(
                    api_key=settings.openai_api_key,
                    base_url=settings.openai_base_url,
                    timeout=settings.llm_timeout_seconds,
                )
                grounded_context = {
                    "profile": profile_ctx,
                    "memory_updates": mem_updates,
                    "tool_results": [
                        {
                            "tool": tr["tool_name"],
                            "data": tr["result"]
                            if tr["tool_name"] not in {"search_jobs", "recommend_jobs"}
                            else {
                                "count": len(tr["result"].get("jobs", [])),
                                "top_jobs": [
                                    {
                                        "id": j["job"]["id"],
                                        "title": j["job"]["title"],
                                        "company": j["job"]["company"],
                                        "location": j["job"]["location"],
                                        "overall_score": j["scores"]["overall_score"],
                                        "why_matches": j["why_matches"],
                                        "missing_required_skills": j["missing_required_skills"],
                                    }
                                    for j in tr["result"].get("jobs", [])[:5]
                                ],
                            },
                        }
                        for tr in tool_results
                    ],
                }
                resp = await client.chat.completions.create(
                    model=settings.openai_model,
                    temperature=settings.openai_temperature,
                    messages=[
                        {
                            "role": "system",
                            "content": (
                                "You are CareerPilot AI, a precise career advisor. Use ONLY the verified tool results "
                                "and database records provided below. Never invent job listings, salaries, or skills. "
                                "Note clearly when listings are synthetic benchmark records. Offer concrete next steps."
                            ),
                        },
                        {
                            "role": "user",
                            "content": f"User query: {state['user_message']}\n\nVerified tool context:\n{json.dumps(grounded_context, default=str)[:12000]}",
                        },
                    ],
                )
                reply_text = resp.choices[0].message.content or ""
                if resp.usage:
                    token_usage = {
                        "prompt_tokens": resp.usage.prompt_tokens,
                        "completion_tokens": resp.usage.completion_tokens,
                        "total_tokens": resp.usage.total_tokens,
                    }
                if reply_text.strip():
                    return {"final_reply": reply_text, "token_usage": token_usage}
            except Exception as exc:
                logger.warning("openai_agent_response_failed_using_grounded_synthesizer", error=str(exc))

        # Deterministic grounded synthesis from actual tool results
        parts: list[str] = []
        if mem_updates:
            parts.append("**Preferences Updated & Saved:**\n" + "\n".join(f"- {u}" for u in mem_updates))

        for tr in tool_results:
            tname = tr["tool_name"]
            res = tr["result"]
            if tname in {"search_jobs", "recommend_jobs"}:
                jobs = res.get("jobs", [])
                if not jobs:
                    parts.append("No jobs matched all strict filters in the current database. Try relaxing location or stipend filters.")
                else:
                    lines = [f"Found **{len(jobs)} ranked opportunities** from hybrid retrieval (from {res.get('retrieval_stats', {}).get('total_filtered', len(jobs))} filtered records):"]
                    for idx, rec in enumerate(jobs[:5], start=1):
                        j = rec["job"]
                        sc = rec["scores"]
                        comp = f"{j['compensation_currency']} {int(j['compensation_min']):,}/{j['compensation_period']}" if j.get("compensation_min") else "Compensation undisclosed"
                        lines.append(
                            f"{idx}. **{j['title']}** at {j['company']} ({j['location']} · {j['work_mode']}) — **{sc['overall_score']}% Match** ({comp})\n"
                            f"   - *Why it matches:* {rec['explanation']}"
                        )
                    parts.append("\n".join(lines))
            elif tname == "compare_jobs":
                comp_list = res.get("compared", [])
                if comp_list:
                    lines = ["**Job Comparison:**"]
                    for c in comp_list:
                        lines.append(
                            f"- **{c['title']}** ({c['company']}): Overall **{c['overall_score']}%** | Skills **{c['skills_match']}%** | Matched: {', '.join(c['matching_skills'][:4]) or 'None'} | Missing: {', '.join(c['missing_required_skills'][:3]) or 'None'}"
                        )
                    parts.append("\n".join(lines))
            elif tname in {"analyze_skill_gap", "generate_learning_plan"}:
                missing_req = res.get("missing_required", [])
                parts.append(
                    f"**Skill Gap & Readiness for {res.get('job_title')} ({res.get('company')}):**\n"
                    f"- Current Readiness: **{res.get('readiness_score', 0)}%**\n"
                    f"- Matching Skills: {', '.join(res.get('matching_skills', [])) or 'None detected yet'}\n"
                    f"- Missing Required Skills: {', '.join(m['skill_name'] for m in missing_req) or 'None — great coverage!'}"
                )
                if res.get("roadmap_id"):
                    parts.append("A prioritized learning roadmap has been saved to your **Learning Roadmap** page.")
            elif tname == "get_application_status":
                apps = res.get("applications", [])
                if apps:
                    lines = ["**Your Tracked Applications:**"] + [
                        f"- **{a['title']}** at {a['company']} — Status: `{a['status']}`" for a in apps
                    ]
                    parts.append("\n".join(lines))
                else:
                    parts.append("You have no tracked applications yet. Save a job or move one into the Application Tracker to get started.")
            elif tname == "analyze_resume":
                if res.get("found"):
                    sd = res.get("structured_data") or {}
                    parts.append(f"**Resume Analyzed ({res.get('filename')}):** {sd.get('candidate_summary', 'Profile updated.')}")
                else:
                    parts.append("No uploaded resume was found. Upload a PDF resume on the **Profile & Resume** page to extract structured skills.")

        if not parts:
            skills_preview = ", ".join(profile_ctx.get("skills", [])[:6]) or "none listed yet"
            parts.append(
                f"Based on your profile (skills: {skills_preview}), ask me to search jobs, compare top roles, "
                "analyze skill gaps, or update your career preferences."
            )

        parts.append("\n*Next steps:* You can save any card below, run a Skill Gap Analysis, or ask me to compare specific roles.")
        return {"final_reply": "\n\n".join(parts), "token_usage": token_usage}

    async def update_memory_node(state: AgentState) -> dict[str, Any]:
        # Record conversational decision memory when preferences changed or roadmap created
        if state.get("memory_updates"):
            await memory_service.create_memory(
                db=db,
                user_id=user.id,
                category="conversational",
                memory_key="agent_session_update",
                content="; ".join(state["memory_updates"]),
                is_explicit=True,
                confidence=1.0,
                source="langgraph_agent",
            )
        return {}

    graph = StateGraph(AgentState)
    graph.add_node("understand_and_classify", understand_and_classify)
    graph.add_node("retrieve_context", retrieve_context)
    graph.add_node("select_tools", select_tools)
    graph.add_node("execute_tools", execute_tools)
    graph.add_node("validate_results", validate_results)
    graph.add_node("generate_response", generate_response)
    graph.add_node("update_memory", update_memory_node)

    graph.set_entry_point("understand_and_classify")
    graph.add_edge("understand_and_classify", "retrieve_context")
    graph.add_edge("retrieve_context", "select_tools")
    graph.add_edge("select_tools", "execute_tools")
    graph.add_edge("execute_tools", "validate_results")
    graph.add_conditional_edges(
        "validate_results",
        route_after_validation,
        {"execute_tools": "execute_tools", "generate_response": "generate_response"},
    )
    graph.add_edge("generate_response", "update_memory")
    graph.add_edge("update_memory", END)

    return graph.compile()
