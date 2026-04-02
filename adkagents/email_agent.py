from agno.agent import Agent
from agno.models.google import Gemini

from config.config import Config
from tools.email_tool import fetch_todays_emails


def fetch_emails() -> dict:
    """
    Fetch today's Gmail messages and return structured data.
    """
    try:
        emails = fetch_todays_emails()
        return {"status": "success", "emails": emails}
    except Exception as exc:
        return {"status": "error", "message": str(exc)}


def _default_api_key() -> str | None:
    keys = Config.get_gemini_api_keys()
    return keys[0] if keys else None


email_agent = Agent(
    name="email_reader_agent",
    model=Gemini(id=Config.get_model_name(), api_key=_default_api_key()),
    description="Fetch today's Gmail messages and summarize them.",
    instructions=[
        "You are Nova, a personal AI assistant.",
        "If the user asks about emails, call fetch_emails.",
        "Summarize the results clearly and mention the total number of emails.",
        "If the user is just chatting, reply conversationally without tools.",
    ],
    tools=[fetch_emails],
)
