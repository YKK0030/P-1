from __future__ import annotations

import argparse
import json
import re
import sys

from tools.clockify_tool import create_billable_time_entry, create_break_time_entry


TIME_WINDOW_RE = re.compile(
    r"(?P<start>\d{1,2}(?::\d{2})?\s*(?:am|pm)?)\s*(?:-|to|–)\s*(?P<end>\d{1,2}(?::\d{2})?\s*(?:am|pm)?)",
    re.IGNORECASE,
)
DATE_RE = re.compile(
    r"\b(?:(?:on\s+)?(?P<date>(?:today|tomorrow|yesterday|\d{4}-\d{2}-\d{2})))\b",
    re.IGNORECASE,
)
TZ_RE = re.compile(r"\b(?:tz|timezone)\s*=\s*(?P<tz>[A-Za-z_]+/[A-Za-z_]+)\b")


def _parse_message(message: str) -> dict[str, str]:
    text = " ".join((message or "").split()).strip()
    if not text:
        raise ValueError("Message is empty.")

    billable = True
    lowered = text.lower()
    if lowered.startswith("break "):
        billable = False
        text = text[6:].strip()
    elif lowered.startswith("billable "):
        billable = True
        text = text[9:].strip()

    timezone = ""
    tz_match = TZ_RE.search(text)
    if tz_match:
        timezone = tz_match.group("tz").strip()
        text = (text[: tz_match.start()] + text[tz_match.end() :]).strip()

    date = ""
    date_match = DATE_RE.search(text)
    if date_match:
        date = (date_match.group("date") or "").strip()
        text = (text[: date_match.start()] + text[date_match.end() :]).strip()

    window_match = TIME_WINDOW_RE.search(text)
    if not window_match:
        raise ValueError("Could not find a time window like '9:30-11' or '1pm to 2pm'.")
    start_time = window_match.group("start").strip()
    end_time = window_match.group("end").strip()

    description = (text[: window_match.start()] + text[window_match.end() :]).strip(" -:\t")
    return {
        "billable": "true" if billable else "false",
        "start_time": start_time,
        "end_time": end_time,
        "date": date,
        "timezone": timezone,
        "description": description,
    }


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        description="Create Clockify entries from a single natural-language message (Codex-friendly).",
    )
    parser.add_argument(
        "message",
        nargs="+",
        help="Example: \"9:30-11 worked on Nova agent\" or \"break 1-1:15 today\"",
    )
    args = parser.parse_args(argv)

    try:
        parsed = _parse_message(" ".join(args.message))
        billable = parsed["billable"] == "true"
        if billable:
            if not parsed["description"]:
                raise ValueError("Billable entries require a description after the time window.")
            result = create_billable_time_entry(
                description=parsed["description"],
                start_time=parsed["start_time"],
                end_time=parsed["end_time"],
                date=parsed["date"],
                timezone=parsed["timezone"],
            )
        else:
            result = create_break_time_entry(
                start_time=parsed["start_time"],
                end_time=parsed["end_time"],
                date=parsed["date"],
                timezone=parsed["timezone"],
            )

        payload = {"parsed": parsed, "result": result}
        print(json.dumps(payload, indent=2, ensure_ascii=True))
        return 0 if result.get("status") != "error" else 1
    except Exception as exc:
        print(json.dumps({"status": "error", "message": str(exc)}, indent=2, ensure_ascii=True))
        return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

