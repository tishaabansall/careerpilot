"""High-level LangGraph Career Agent runner with persistent conversation & message storage."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.nodes import build_agent_graph
from app.core.logging import LatencyTimer
from app.models.agent import Conversation, Message
from app.models.user import User
from app.schemas.agent import AgentChatResponse, ToolActivity


async def run_career_agent(
    db: AsyncSession,
    user: User,
    user_message: str,
    conversation_id: str | None = None,
) -> AgentChatResponse:
    """Persist user message, run compiled LangGraph agent, and persist assistant response."""
    with LatencyTimer() as timer:
        conversation: Conversation | None = None
        if conversation_id:
            res = await db.execute(
                select(Conversation).where(
                    Conversation.id == conversation_id, Conversation.user_id == user.id
                )
            )
            conversation = res.scalar_one_or_none()

        if conversation is None:
            title = user_message.strip()[:60] or "Career Consultation"
            conversation = Conversation(user_id=user.id, title=title)
            db.add(conversation)
            await db.flush()

        user_msg_row = Message(
            conversation_id=conversation.id,
            role="user",
            content=user_message,
        )
        db.add(user_msg_row)
        await db.commit()

        # Load recent conversation history for context
        hist_res = await db.execute(
            select(Message)
            .where(Message.conversation_id == conversation.id)
            .order_by(Message.created_at.desc())
            .limit(8)
        )
        history = [
            {"role": m.role, "content": m.content}
            for m in reversed(list(hist_res.scalars().all()))
        ]

        compiled_graph = await build_agent_graph(db=db, user=user, conversation_id=conversation.id)
        final_state = await compiled_graph.ainvoke(
            {
                "user_id": user.id,
                "conversation_id": conversation.id,
                "user_message": user_message,
                "chat_history": history,
            }
        )

        activities = [ToolActivity(**act) for act in final_state.get("tool_activities", [])]
        rec_jobs = final_state.get("recommended_jobs", [])
        reply = final_state.get("final_reply", "Unable to generate response.")
        mem_updates = final_state.get("memory_updates", [])
        provider_mode = final_state.get("provider_mode", "deterministic_fallback")
        token_usage = final_state.get("token_usage")

        assistant_msg = Message(
            conversation_id=conversation.id,
            role="assistant",
            content=reply,
            tool_calls=[a.model_dump() for a in activities],
            recommended_jobs=rec_jobs,
            token_usage=token_usage,
            latency_ms=timer.elapsed_ms,
        )
        db.add(assistant_msg)
        await db.commit()
        await db.refresh(assistant_msg)

    return AgentChatResponse(
        conversation_id=conversation.id,
        message_id=assistant_msg.id,
        reply=reply,
        tool_activities=activities,
        recommended_jobs=rec_jobs,
        memory_updates=mem_updates,
        latency_ms=timer.elapsed_ms,
        provider_mode=provider_mode,
    )
