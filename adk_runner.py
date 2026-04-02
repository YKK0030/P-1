from __future__ import annotations

from dotenv import load_dotenv

from adkagents.root_agent import build_nova_agent
from config.config import APIKeyRotator
from config.logger import get_logger
from memory.cache import cache_history, get_cache

load_dotenv()

logger = get_logger()
CONTEXT_CACHE_LIMIT = 5

try:
    gemini_rotator = APIKeyRotator("gemini")
except RuntimeError:
    gemini_rotator = None


def _build_context_query(user_id: str, query_text: str) -> str:
    """Attach recent cached history so the agent keeps conversational context."""
    conversation_history = get_cache(user_id, limit=CONTEXT_CACHE_LIMIT)
    history_lines = len(conversation_history.splitlines()) if conversation_history else 0
    logger.info("Retrieved %s cached messages for %s (limit=%s)", history_lines, user_id, CONTEXT_CACHE_LIMIT)

    if not conversation_history:
        return query_text

    return f"""
PREVIOUS CONVERSATION HISTORY:
{conversation_history}

---

CURRENT USER MESSAGE:
{query_text}
""".strip()


def _preview_text(text: str, limit: int = 200) -> str:
    compact = " ".join((text or "").split())
    if len(compact) <= limit:
        return compact
    return compact[: limit - 3] + "..."


def _format_agent_output(content: object) -> str:
    if content is None:
        return "No response generated."
    if isinstance(content, str):
        return content
    return str(content)


def _is_quota_error(exc: Exception) -> bool:
    message = str(exc).lower()
    return any(keyword in message for keyword in ["quota", "exhausted", "rate limit", "429", "403"])


async def run_agent(user_id: str, query_text: str) -> str:
    """
    Run the Nova agent via Agno while preserving the existing cache-based history.
    """
    context_query = _build_context_query(user_id=user_id, query_text=query_text)
    max_retries = len(gemini_rotator.keys) if gemini_rotator else 1
    attempt = 0
    logger.info("🤖 Agent run started for %s | query=%s", user_id, _preview_text(query_text))

    while attempt < max_retries:
        try:
            api_key = gemini_rotator.get_current_key() if gemini_rotator else None
            logger.info("🧠 Building Agno agent for %s | attempt=%s", user_id, attempt + 1)
            agent = build_nova_agent(api_key=api_key)
            logger.info("🚀 Calling agent for %s", user_id)
            response = await agent.arun(context_query, user_id=user_id, session_id=user_id)
            final_text = _format_agent_output(response.content)
            logger.info("✅ Agent response ready for %s | response=%s", user_id, _preview_text(final_text))

            cache_history(user_id, f"user: {query_text}")
            cache_history(user_id, f"assistant: {final_text}")
            logger.info(f"Conversation cached for {user_id}")
            return final_text

        except Exception as exc:
            if gemini_rotator and _is_quota_error(exc) and gemini_rotator.rotate_to_next_key():
                attempt += 1
                logger.warning(
                    "Quota hit on Gemini key %s/%s, retrying with the next key",
                    gemini_rotator.current_index,
                    len(gemini_rotator.keys),
                )
                continue

            logger.exception("Agent execution failed for %s", user_id)
            error_text = "❌ Something went wrong while generating a response. Please try again."
            cache_history(user_id, f"user: {query_text}")
            cache_history(user_id, f"assistant: {error_text}")
            return error_text

    error_text = "❌ All configured Gemini API keys appear to be exhausted."
    cache_history(user_id, f"user: {query_text}")
    cache_history(user_id, f"assistant: {error_text}")
    return error_text


async def run_adk_agent(user_id: str, query_text: str) -> str:
    """Compatibility wrapper for older imports that still call the ADK runner name."""
    return await run_agent(user_id=user_id, query_text=query_text)
