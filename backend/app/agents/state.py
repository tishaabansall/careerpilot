"""LangGraph agent state definition."""

from typing import Any, Optional, TypedDict


class AgentState(TypedDict, total=False):
    user_id: str
    conversation_id: str
    user_message: str
    chat_history: list[dict[str, str]]
    intent: str
    profile_context: dict[str, Any]
    memory_context: dict[str, Any]
    planned_tools: list[dict[str, Any]]
    tool_activities: list[dict[str, Any]]
    tool_results: list[dict[str, Any]]
    recommended_jobs: list[dict[str, Any]]
    memory_updates: list[str]
    iteration: int
    max_iterations: int
    needs_more_tools: bool
    final_reply: str
    provider_mode: str
    token_usage: Optional[dict[str, int]]
