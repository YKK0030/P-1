import base64
import datetime
import json
import os
import pickle

from dotenv import load_dotenv
from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from config.logger import get_logger

load_dotenv()
logger = get_logger()

EMAIL = os.getenv("USER_EMAIL")
GMAIL_OAUTH_CONFIG = os.getenv("GMAIL_OAUTH_CONFIG", "")
GMAIL_OAUTH_HEADLESS = os.getenv("GMAIL_OAUTH_HEADLESS", "false").strip().lower() in {"1", "true", "yes"}
SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CREDENTIALS_FILE = os.path.join(BASE_DIR, "credentials.json")
TOKEN_FILE = os.path.join(BASE_DIR, "token.pickle")


def _preview_text(text: str, limit: int = 120) -> str:
    compact = " ".join((text or "").split())
    if len(compact) <= limit:
        return compact
    return compact[: limit - 3] + "..."


def _decode_oauth_config() -> dict | None:
    if not GMAIL_OAUTH_CONFIG:
        return None

    raw = GMAIL_OAUTH_CONFIG.strip()
    try:
        if raw.startswith("{"):
            return json.loads(raw)
        decoded = base64.b64decode(raw).decode("utf-8")
        return json.loads(decoded)
    except Exception:
        logger.exception("📧 Failed to decode GMAIL_OAUTH_CONFIG")
        return None


def _build_oauth_flow() -> InstalledAppFlow:
    oauth_config = _decode_oauth_config()
    if oauth_config:
        logger.info("📧 Building Gmail OAuth flow from GMAIL_OAUTH_CONFIG")
        return InstalledAppFlow.from_client_config({"installed": oauth_config}, SCOPES)

    logger.info("📧 Building Gmail OAuth flow from credentials file")
    return InstalledAppFlow.from_client_secrets_file(CREDENTIALS_FILE, SCOPES)


def _delete_token_file() -> None:
    if os.path.exists(TOKEN_FILE):
        os.remove(TOKEN_FILE)
        logger.warning("📧 Deleted invalid Gmail token file: %s", TOKEN_FILE)


def _run_full_oauth_flow():
    logger.info("📧 Starting fresh Gmail OAuth flow | headless=%s", GMAIL_OAUTH_HEADLESS)
    flow = _build_oauth_flow()
    creds = flow.run_local_server(port=0, open_browser=not GMAIL_OAUTH_HEADLESS)
    with open(TOKEN_FILE, "wb") as token:
        pickle.dump(creds, token)
    logger.info("📧 Fresh Gmail token saved")
    return creds


def get_gmail_creds():
    creds = None
    logger.info("📧 Loading Gmail credentials | token=%s | credentials=%s", TOKEN_FILE, CREDENTIALS_FILE)
    if os.path.exists(TOKEN_FILE):
        logger.info("📧 Existing Gmail token file found")
        with open(TOKEN_FILE, "rb") as token:
            creds = pickle.load(token)
    else:
        logger.warning("📧 Gmail token file not found, OAuth may be required")

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            logger.info("📧 Refreshing existing Gmail token")
            try:
                creds.refresh(Request())
                logger.info("📧 Gmail token refresh succeeded")
            except RefreshError as exc:
                logger.warning("📧 Gmail token refresh failed with invalid_grant or auth issue: %s", exc)
                _delete_token_file()
                creds = _run_full_oauth_flow()
            except Exception:
                logger.exception("📧 Unexpected Gmail token refresh failure")
                _delete_token_file()
                creds = _run_full_oauth_flow()
        else:
            creds = _run_full_oauth_flow()

        if creds and not os.path.exists(TOKEN_FILE):
            with open(TOKEN_FILE, "wb") as token:
                pickle.dump(creds, token)
            logger.info("📧 Gmail token saved")
    else:
        logger.info("📧 Gmail token is already valid")

    return creds


def _gmail_service(creds):
    logger.info("📧 Building Gmail API client")
    return build("gmail", "v1", credentials=creds, cache_discovery=False)


def _extract_header(headers: list[dict], name: str) -> str:
    for header in headers:
        if header.get("name", "").lower() == name.lower():
            return header.get("value", "")
    return ""


def _decode_part_data(data: str) -> str:
    if not data:
        return ""
    try:
        padding = "=" * (-len(data) % 4)
        return base64.urlsafe_b64decode(data + padding).decode("utf-8", errors="ignore")
    except Exception:
        return ""


def _extract_body_from_payload(payload: dict) -> str:
    mime_type = payload.get("mimeType", "")
    body_data = payload.get("body", {}).get("data", "")
    parts = payload.get("parts", [])

    if mime_type == "text/plain" and body_data:
        return _decode_part_data(body_data).strip()

    for part in parts:
        part_mime = part.get("mimeType", "")
        if part_mime == "text/plain":
            text = _decode_part_data(part.get("body", {}).get("data", ""))
            if text.strip():
                return text.strip()

    for part in parts:
        nested_parts = part.get("parts", [])
        if nested_parts:
            text = _extract_body_from_payload(part)
            if text.strip():
                return text.strip()

    return ""


def fetch_todays_emails():
    """
    Return a list of emails received today with keys: from, subject, body.
    Uses the Gmail API instead of IMAP for better OAuth reliability.
    """
    results = []
    try:
        logger.info("📧 Fetching today's emails for %s", EMAIL)
        creds = get_gmail_creds()
        service = _gmail_service(creds)

        today = datetime.date.today()
        tomorrow = today + datetime.timedelta(days=1)
        query = f"after:{today.strftime('%Y/%m/%d')} before:{tomorrow.strftime('%Y/%m/%d')} in:inbox"
        logger.info("📧 Gmail API query: %s", query)

        response = service.users().messages().list(userId="me", q=query, maxResults=50).execute()
        messages = response.get("messages", [])
        logger.info("📧 Gmail API returned %s messages", len(messages))

        for message_meta in messages:
            message_id = message_meta.get("id", "")
            logger.info("📧 Fetching Gmail API message id=%s", message_id)
            message = service.users().messages().get(userId="me", id=message_id, format="full").execute()
            payload = message.get("payload", {})
            headers = payload.get("headers", [])

            from_ = _extract_header(headers, "From")
            subject = _extract_header(headers, "Subject")
            body = _extract_body_from_payload(payload) or message.get("snippet", "")

            results.append({
                "from": from_,
                "subject": subject,
                "body": body.strip(),
            })
            logger.info(
                "📧 Parsed email | from=%s | subject=%s | body_preview=%s",
                _preview_text(from_),
                _preview_text(subject),
                _preview_text(body.strip()),
            )

        logger.info("📧 Gmail API fetch completed with %s emails", len(results))
        return results

    except HttpError as exc:
        logger.exception("📧 Gmail API request failed: %s", exc)
        return []
    except Exception:
        logger.exception("📧 Gmail fetch failed")
        return []


if __name__ == "__main__":
    emails = fetch_todays_emails()
    print(f"Fetched {len(emails)} emails:")
    for email in emails:
        print(f"From: {email['from']}, Subject: {email['subject']}\nBody: {email['body'][:100]}...\n")
