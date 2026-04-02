from __future__ import annotations

from agno.agent import Agent
from agno.models.google import Gemini

from config.config import Config
from tools.clockify_tool import create_billable_time_entry, create_break_time_entry, list_clockify_projects
from tools.email_tool import fetch_todays_emails
from tools.image_tool import generate_image
from tools.web_search_tool import search_web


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


NOVA_INSTRUCTIONS = [
    "You are Nova, a personal AI assistant created by Yadnit.",
    "Use previous conversation context when it is provided in the user message.",
    "Respond naturally for casual chat and general knowledge. Do not call tools unless the task clearly needs one.",
    "If the user asks to add, log, create, fill, or make a Clockify time entry, treat it as an action request even if 'Clockify' is misspelled like cloclify, clocify, or cloclifiy.",
    "For Clockify action requests, do not explain technical terms that appear inside the requested description. Treat phrases like 'using agno to make new projects' as the work description unless the user explicitly asks a separate question.",
    "If the current message is a short follow-up to a Clockify request, combine it with the recent conversation history and treat it as the missing field value instead of starting a new topic.",
    "Use fetch_emails when the user wants today's emails, inbox summaries, or recent mail highlights.",
    "Use generate_image only when the user explicitly asks to create or generate an image.",
    "Use search_web for current events, recent news, or time-sensitive information, and cite the relevant sources clearly.",
    "Use create_billable_time_entry for work blocks and create_break_time_entry for breaks.",
    "A billable work block requires description, start time, and end time. Use CLOCKIFY_DEFAULT_PROJECT_ID automatically unless the user explicitly asks for another project.",
    "A break entry should always be non-billable, should use the fixed description 'Break', and should use CLOCKIFY_BREAK_PROJECT_ID automatically. It only needs start time and end time.",
    "For billable Clockify entries, extract the user's work summary even if it is rough, shorthand, or grammatically incomplete. Prefer action-oriented descriptions like 'Worked on ...' or 'Learned ...'.",
    "Do not ask the user to rewrite a rough Clockify description if the intent is already clear. Pass the meaning through to the tool and let the tool normalize it.",
    "If the user gives a project name instead of using the default project for billable work, use list_clockify_projects first and then pass only the resolved projectId to create_billable_time_entry.",
    "Interpret relative dates like today, tomorrow, and yesterday directly. If the user mentions neither a date nor a timezone, use today's date and the configured default timezone.",
    "Accept casual time formats like 11.30, 1130, 1:30pm, or 13:30 when creating Clockify entries.",
    "If the user says 'For description:' or similar, the following text is the description.",
    "If the user says 'Time:' or similar, extract the start and end time from that line.",
    "If a Clockify request is missing a required field like description for billable work, or start time, or end time, ask one short follow-up question.",
    "If the user describes a day as first work block, break, second work block, create the entries in that order.",
    "When enough information is available, create the Clockify entry immediately instead of asking extra clarification questions.",
    "Never invent Clockify project IDs, dates, or times.",
    "After a successful Clockify entry, summarize what was logged in a compact confirmation.",
    "Be concise, friendly, and practical.",
]


def build_nova_agent(api_key: str | None = None) -> Agent:
    model = Gemini(id=Config.get_model_name(), api_key=api_key or _default_api_key())
    return Agent(
        name="nova",
        model=model,
        instructions=NOVA_INSTRUCTIONS,
        tools=[
            fetch_emails,
            generate_image,
            search_web,
            list_clockify_projects,
            create_billable_time_entry,
            create_break_time_entry,
        ],
        markdown=True,
    )


nova_agent = build_nova_agent()
