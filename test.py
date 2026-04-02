import argparse
from pprint import pprint

from tools.clockify_tool import create_billable_time_entry, create_break_time_entry


def main() -> None:
    parser = argparse.ArgumentParser(description="Create a Clockify time entry.")
    parser.add_argument("--mode", choices=["billable", "break"], default="billable", help="Entry mode")
    parser.add_argument("--description", default="", help="Work description for billable mode")
    parser.add_argument("--start", required=True, help="Start time, for example '9:30 AM'")
    parser.add_argument("--end", required=True, help="End time, for example '11:15 AM'")
    parser.add_argument("--date", default="", help="Optional date, for example '2026-04-01'")
    parser.add_argument("--project-id", default="", help="Optional Clockify project ID")
    parser.add_argument("--timezone", default="", help="Optional IANA timezone, for example 'Asia/Kolkata'")
    args = parser.parse_args()

    if args.mode == "break":
        result = create_break_time_entry(
            start_time=args.start,
            end_time=args.end,
            project_id=args.project_id,
            date=args.date,
            timezone=args.timezone,
        )
    else:
        result = create_billable_time_entry(
            description=args.description,
            start_time=args.start,
            end_time=args.end,
            project_id=args.project_id,
            date=args.date,
            timezone=args.timezone,
        )
    pprint(result)


if __name__ == "__main__":
    main()
