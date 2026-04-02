from agno.agent import Agent
from agno.models.google import Gemini

from config.config import Config


def get_current_time(city: str) -> dict:
    """Returns a placeholder current time in a specified city."""
    return {"status": "success", "city": city, "time": "10:30 AM"}


def _default_api_key() -> str | None:
    keys = Config.get_gemini_api_keys()
    return keys[0] if keys else None


root_agent = Agent(
    name="root_agent",
    model=Gemini(id=Config.get_model_name(), api_key=_default_api_key()),
    description="Tells the current time in a specified city.",
    instructions=[
        "You are a helpful assistant that tells the current time in cities.",
        "Use the get_current_time tool when the answer depends on the tool.",
    ],
    tools=[get_current_time],
)
