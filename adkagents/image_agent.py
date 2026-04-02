from agno.agent import Agent
from agno.models.google import Gemini

from config.config import Config
from tools.image_tool import generate_image


def _default_api_key() -> str | None:
    keys = Config.get_gemini_api_keys()
    return keys[0] if keys else None


image_agent = Agent(
    name="image_agent",
    model=Gemini(id=Config.get_model_name(), api_key=_default_api_key()),
    instructions=[
        "You generate images from user descriptions.",
        "Improve prompts slightly before calling the image tool, but keep the user's intent intact.",
    ],
    tools=[generate_image],
)
