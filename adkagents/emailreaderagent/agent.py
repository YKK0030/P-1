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


root_agent = Agent(
    name="email_reader_agent",
    model=Gemini(id=Config.get_model_name(), api_key=_default_api_key()),
    description="Fetch today's Gmail messages and summarize them.",
    instructions=[
        "Use fetch_emails to get today's emails.",
        "Summarize the emails in a short, practical format.",
    ],
    tools=[fetch_emails],
)
