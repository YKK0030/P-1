from __future__ import annotations

import os
import re
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import requests
from dateutil import parser as date_parser
from dotenv import load_dotenv

from config.logger import get_logger

load_dotenv()

logger = get_logger()

CLOCKIFY_API_URL = "https://api.clockify.me/api/v1"
TIMEZONE_ALIASES = {
    "asia/calcutta": "Asia/Kolkata",
}
RELATIVE_DATE_OFFSETS = {
    "today": 0,
    "tomorrow": 1,
    "yesterday": -1,
}
DESCRIPTION_PREFIX_PATTERNS = [
    r"^for\s+description[:\-\s]*",
    r"^description[:\-\s]*",
    r"^for\s+the\s+description[:\-\s]*",
]
TECH_TERM_REPLACEMENTS = {
    "langraph": "LangGraph",
    "langgraph": "LangGraph",
    "docker": "Docker",
    "agno": "Agno",
    "redis": "Redis",
    "gmail": "Gmail",
    "clockify": "Clockify",
    "telegram": "Telegram",
    "api": "API",
    "apis": "APIs",
    "llm": "LLM",
}


def _normalise_timezone(timezone_name: str | None) -> str:
    if not timezone_name:
        return os.getenv("CLOCKIFY_TIMEZONE", "Asia/Kolkata")

    candidate = timezone_name.strip()
    alias = TIMEZONE_ALIASES.get(candidate.lower())
    return alias or candidate


def _get_timezone(timezone_name: str | None) -> ZoneInfo:
    resolved_name = _normalise_timezone(timezone_name)
    try:
        return ZoneInfo(resolved_name)
    except ZoneInfoNotFoundError:
        logger.warning("Unknown timezone '%s', falling back to Asia/Kolkata", resolved_name)
        return ZoneInfo("Asia/Kolkata")


def _clockify_config() -> tuple[str | None, str | None, str | None, str | None, str | None]:
    api_key = os.getenv("CLOCKIFY_API_KEY")
    workspace_id = os.getenv("CLOCKIFY_WORKSPACE_ID")
    default_project_id = os.getenv("CLOCKIFY_DEFAULT_PROJECT_ID")
    break_project_id = os.getenv("CLOCKIFY_BREAK_PROJECT_ID")
    learning_project_id = os.getenv("CLOCKIFY_LEARNING_PROJECT_ID")
    return api_key, workspace_id, default_project_id, break_project_id, learning_project_id


def _headers(api_key: str) -> dict[str, str]:
    return {
        "X-Api-Key": api_key,
        "Content-Type": "application/json",
    }


def _extract_project_name(project: dict) -> str:
    return project.get("name") or project.get("clientName") or "Unnamed project"


def _sentence_case_with_terms(text: str) -> str:
    words = text.split()
    if not words:
        return text

    normalized_words = []
    for index, word in enumerate(words):
        prefix_match = re.match(r"^[^\w]*", word)
        suffix_match = re.search(r"[^\w]*$", word)
        prefix = prefix_match.group(0) if prefix_match else ""
        suffix = suffix_match.group(0) if suffix_match else ""
        core = word[len(prefix): len(word) - len(suffix) if suffix else len(word)]
        lower_core = core.lower()

        if lower_core in TECH_TERM_REPLACEMENTS:
            final_core = TECH_TERM_REPLACEMENTS[lower_core]
        elif index == 0 and core:
            final_core = core[:1].upper() + core[1:].lower()
        else:
            final_core = core.lower() if core else core

        normalized_words.append(f"{prefix}{final_core}{suffix}")

    sentence = " ".join(normalized_words).strip()
    if sentence and sentence[-1] not in ".!?":
        sentence += "."
    return sentence


def enhance_clockify_description(raw_description: str) -> str:
    """
    Clean and slightly improve a raw Clockify description without changing its meaning.
    """
    text = " ".join((raw_description or "").replace("\n", " ").split()).strip()
    if not text:
        return ""

    lowered = text.lower()
    if lowered in {"break", "lunch", "tea break", "coffee break"}:
        return "Break"

    for pattern in DESCRIPTION_PREFIX_PATTERNS:
        text = re.sub(pattern, "", text, flags=re.IGNORECASE).strip()

    text = re.sub(r"\bfor the worked on\b", "worked on", text, flags=re.IGNORECASE)
    text = re.sub(r"\bfor the\b", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\bwork(ed)? on the\b", "worked on", text, flags=re.IGNORECASE)
    text = re.sub(r"\bwork(ed)? on\b", "worked on", text, flags=re.IGNORECASE)
    text = re.sub(r"\blearn(ed)? about\b", "learned", text, flags=re.IGNORECASE)
    text = re.sub(r"\bcore componets\b", "core components", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+", " ", text).strip(" -:\t")

    lower_text = text.lower()
    if not re.match(r"^(worked on|learned|studied|fixed|built|researched|reviewed|implemented|explored)\b", lower_text):
        text = f"Worked on {text}"

    return _sentence_case_with_terms(text)


def _resolve_base_date(date_value: str | None, tz: ZoneInfo) -> datetime.date:
    if not date_value:
        return datetime.now(tz).date()

    cleaned = re.sub(r"\s+", " ", date_value.strip().lower())
    cleaned = re.sub(r"[^a-z0-9\s-]", "", cleaned)
    if cleaned in RELATIVE_DATE_OFFSETS:
        return (datetime.now(tz) + timedelta(days=RELATIVE_DATE_OFFSETS[cleaned])).date()

    parsed_date = date_parser.parse(date_value, fuzzy=True)
    if parsed_date.tzinfo is not None:
        parsed_date = parsed_date.astimezone(tz)
    return parsed_date.date()


def _extract_relative_date_from_text(text: str, tz: ZoneInfo) -> datetime.date | None:
    lowered = text.lower()
    for word, offset in RELATIVE_DATE_OFFSETS.items():
        if re.search(rf"\b{word}\b", lowered):
            return (datetime.now(tz) + timedelta(days=offset)).date()
    return None


def _normalise_time_text(time_value: str) -> str:
    value = time_value.strip()
    value = re.sub(r"\b(\d{1,2})\.(\d{2})\b", r"\1:\2", value)
    value = re.sub(r"\b(\d{1,2})[:\-](\d{2})\s*(am|pm)\b", r"\1:\2 \3", value, flags=re.IGNORECASE)

    def replace_compact(match: re.Match[str]) -> str:
        digits = match.group(1)
        if len(digits) == 3:
            return f"{digits[0]}:{digits[1:]}"
        return f"{digits[:2]}:{digits[2:]}"

    value = re.sub(r"\b(\d{3,4})\b", replace_compact, value)
    return value


def _parse_clockify_datetime(date_value: str | None, time_value: str, tz: ZoneInfo) -> datetime:
    inferred_date = _extract_relative_date_from_text(time_value, tz)
    base_date = inferred_date or _resolve_base_date(date_value, tz)
    default_dt = datetime.combine(base_date, time(0, 0), tzinfo=tz)
    parsed_dt = date_parser.parse(_normalise_time_text(time_value), fuzzy=True, default=default_dt)

    if parsed_dt.tzinfo is None:
        return parsed_dt.replace(tzinfo=tz)

    return parsed_dt.astimezone(tz)


def _to_clockify_timestamp(value: datetime) -> str:
    return value.astimezone(ZoneInfo("UTC")).isoformat().replace("+00:00", "Z")


def _project_lookup_map(projects: list[dict]) -> dict[str, dict]:
    return {project.get("id", ""): project for project in projects if project.get("id")}


def list_clockify_projects(search: str = "") -> dict:
    """
    List Clockify projects for the configured workspace.

    Args:
        search: Optional project name filter.
    """
    api_key, workspace_id, _, _, _ = _clockify_config()
    if not api_key or not workspace_id:
        return {
            "status": "error",
            "message": "Clockify is not configured. Set CLOCKIFY_API_KEY and CLOCKIFY_WORKSPACE_ID.",
        }

    try:
        response = requests.get(
            f"{CLOCKIFY_API_URL}/workspaces/{workspace_id}/projects",
            headers=_headers(api_key),
            params={"page-size": 500},
            timeout=15,
        )
        response.raise_for_status()
        projects = response.json()

        if search:
            search_lower = search.strip().lower()
            projects = [
                project
                for project in projects
                if search_lower in _extract_project_name(project).lower()
            ]

        return {
            "status": "success",
            "count": len(projects),
            "projects": [
                {
                    "id": project.get("id"),
                    "name": _extract_project_name(project),
                    "clientName": project.get("clientName"),
                    "color": project.get("color"),
                }
                for project in projects
            ],
        }
    except Exception as exc:
        logger.exception("Clockify project lookup failed")
        return {"status": "error", "message": str(exc)}


def _match_project(projects: list[dict], project_name: str) -> tuple[str | None, str | None]:
    project_name_lower = project_name.strip().lower()
    exact_matches = [
        project for project in projects if _extract_project_name(project).strip().lower() == project_name_lower
    ]
    if len(exact_matches) == 1:
        return exact_matches[0].get("id"), None

    partial_matches = [
        project for project in projects if project_name_lower in _extract_project_name(project).strip().lower()
    ]
    if len(partial_matches) == 1:
        return partial_matches[0].get("id"), None

    if exact_matches or partial_matches:
        options = exact_matches or partial_matches
        names = ", ".join(_extract_project_name(project) for project in options[:5])
        return None, f"Multiple Clockify projects matched '{project_name}': {names}"

    return None, f"No Clockify project matched '{project_name}'."


def _parse_entry_window(start_time: str, end_time: str, date: str = "", timezone: str = "") -> tuple[datetime, datetime]:
    tz = _get_timezone(timezone)
    logger.info(
        "🕒 Clockify parsing window | start=%s | end=%s | date=%s | timezone=%s",
        start_time,
        end_time,
        date or "<default>",
        tz.key,
    )
    start_dt = _parse_clockify_datetime(date_value=date, time_value=start_time, tz=tz)
    end_dt = _parse_clockify_datetime(date_value=date, time_value=end_time, tz=tz)
    if end_dt <= start_dt:
        end_dt += timedelta(days=1)
        logger.info("🕒 Clockify end time rolled to next day")
    logger.info("🕒 Clockify parsed window | start=%s | end=%s", start_dt.isoformat(), end_dt.isoformat())
    return start_dt, end_dt


def _post_time_entry(
    *,
    description: str,
    project_id: str,
    start_dt: datetime,
    end_dt: datetime,
    billable: bool,
) -> dict:
    api_key, workspace_id, _, _, _ = _clockify_config()
    if not api_key or not workspace_id:
        logger.error("Clockify config missing api key or workspace id")
        return {
            "status": "error",
            "message": "Clockify is not configured. Set CLOCKIFY_API_KEY and CLOCKIFY_WORKSPACE_ID.",
        }
    if not project_id:
        logger.error("Clockify project id missing before payload creation")
        return {"status": "error", "message": "Clockify project id is required."}

    enhanced_description = enhance_clockify_description(description)

    payload = {
        "billable": billable,
        "description": enhanced_description,
        "projectId": project_id,
        "start": _to_clockify_timestamp(start_dt),
        "end": _to_clockify_timestamp(end_dt),
        "type": "REGULAR",
    }
    logger.info(
        "🧾 Clockify payload prepared | billable=%s | raw_description=%s | final_description=%s | projectId=%s | start=%s | end=%s",
        billable,
        description,
        enhanced_description,
        project_id,
        payload["start"],
        payload["end"],
    )

    try:
        logger.info("📡 Posting Clockify time entry to workspace %s", workspace_id)
        response = requests.post(
            f"{CLOCKIFY_API_URL}/workspaces/{workspace_id}/time-entries",
            json=payload,
            headers=_headers(api_key),
            timeout=15,
        )
        response.raise_for_status()
        entry = response.json()

        duration = end_dt - start_dt
        hours = round(duration.total_seconds() / 3600, 2)

        return {
            "status": "success",
            "message": "Clockify time entry created successfully.",
            "entryId": entry.get("id"),
            "payload": payload,
            "description": payload["description"],
            "projectId": project_id,
            "startLocal": start_dt.isoformat(),
            "endLocal": end_dt.isoformat(),
            "hours": hours,
            "billable": billable,
        }
    except requests.HTTPError as exc:
        response_text = exc.response.text if exc.response is not None else str(exc)
        logger.exception("Clockify entry creation failed with HTTP error: %s", response_text)
        return {"status": "error", "message": response_text, "payload": payload}
    except Exception as exc:
        logger.exception("Clockify entry creation failed")
        return {"status": "error", "message": str(exc), "payload": payload}


def create_billable_time_entry(
    description: str,
    start_time: str,
    end_time: str,
    date: str = "",
    project_id: str = "",
    timezone: str = "",
) -> dict:
    """
    Create a billable Clockify work entry.

    Args:
        description: Work description.
        start_time: Start time, for example "9:30 AM".
        end_time: End time, for example "11:15 AM".
        date: Optional date when times are time-only values.
        project_id: Optional project ID. Defaults to CLOCKIFY_DEFAULT_PROJECT_ID.
        timezone: Optional IANA timezone.
    """
    if not description.strip():
        logger.warning("Billable Clockify entry rejected: empty description")
        return {"status": "error", "message": "Description is required for a billable entry."}
    if not start_time.strip() or not end_time.strip():
        logger.warning("Billable Clockify entry rejected: missing start or end time")
        return {"status": "error", "message": "Both start_time and end_time are required."}

    _, _, default_project_id, _, _ = _clockify_config()
    resolved_project_id = project_id.strip() or default_project_id or ""
    logger.info(
        "🧰 Billable Clockify entry started | description=%s | start=%s | end=%s | using_default_project=%s",
        description,
        start_time,
        end_time,
        project_id.strip() == "",
    )

    try:
        start_dt, end_dt = _parse_entry_window(start_time=start_time, end_time=end_time, date=date, timezone=timezone)
    except Exception as exc:
        return {"status": "error", "message": f"Could not parse the entry time values: {exc}"}

    return _post_time_entry(
        description=description.strip(),
        project_id=resolved_project_id,
        start_dt=start_dt,
        end_dt=end_dt,
        billable=True,
    )


def create_break_time_entry(
    start_time: str,
    end_time: str,
    date: str = "",
    project_id: str = "",
    timezone: str = "",
) -> dict:
    """
    Create a non-billable Clockify break entry using the fixed description 'Break'.

    Args:
        start_time: Break start time.
        end_time: Break end time.
        date: Optional date when times are time-only values.
        project_id: Optional break project ID. Defaults to CLOCKIFY_BREAK_PROJECT_ID.
        timezone: Optional IANA timezone.
    """
    if not start_time.strip() or not end_time.strip():
        logger.warning("Break Clockify entry rejected: missing start or end time")
        return {"status": "error", "message": "Both start_time and end_time are required."}

    _, _, _, break_project_id, _ = _clockify_config()
    resolved_project_id = project_id.strip() or break_project_id or ""
    logger.info(
        "🧰 Break Clockify entry started | start=%s | end=%s | using_default_break_project=%s",
        start_time,
        end_time,
        project_id.strip() == "",
    )

    try:
        start_dt, end_dt = _parse_entry_window(start_time=start_time, end_time=end_time, date=date, timezone=timezone)
    except Exception as exc:
        return {"status": "error", "message": f"Could not parse the entry time values: {exc}"}

    return _post_time_entry(
        description="Break",
        project_id=resolved_project_id,
        start_dt=start_dt,
        end_dt=end_dt,
        billable=False,
    )


def create_clockify_time_entry(
    description: str,
    start_time: str,
    end_time: str,
    project_id: str = "",
    date: str = "",
    billable: bool = True,
    timezone: str = "",
) -> dict:
    """
    Backward-compatible wrapper that routes to the billable or break entry tools.
    """
    if billable:
        return create_billable_time_entry(
            description=description,
            start_time=start_time,
            end_time=end_time,
            date=date,
            project_id=project_id,
            timezone=timezone,
        )
    return create_break_time_entry(
        start_time=start_time,
        end_time=end_time,
        date=date,
        project_id=project_id,
        timezone=timezone,
    )
