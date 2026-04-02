from tools.email_tool import fetch_todays_emails


def preview_text(text: str, limit: int = 120) -> str:
    compact = " ".join((text or "").split())
    if len(compact) <= limit:
        return compact
    return compact[: limit - 3] + "..."


def main() -> None:
    print("Checking today's Gmail fetch...")
    emails = fetch_todays_emails()
    print(f"Total emails fetched: {len(emails)}")

    if not emails:
        print("No emails returned by fetch_todays_emails().")
        return

    for index, email in enumerate(emails, start=1):
        print(f"\nEmail #{index}")
        print(f"From: {preview_text(email.get('from', ''))}")
        print(f"Subject: {preview_text(email.get('subject', ''))}")
        print(f"Body: {preview_text(email.get('body', ''))}")


if __name__ == "__main__":
    main()
