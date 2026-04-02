# Clockify (Codex)

Use this skill when the user wants to log a Clockify time entry directly from Codex.

## Requirements

- `.env` must contain `CLOCKIFY_API_KEY` and `CLOCKIFY_WORKSPACE_ID`
- For billable work: set `CLOCKIFY_DEFAULT_PROJECT_ID`
- For breaks: set `CLOCKIFY_BREAK_PROJECT_ID`
- Optional: `CLOCKIFY_TIMEZONE` (defaults to `Asia/Kolkata`)

## How To Use

Run the helper script with one natural-language message:

```powershell
python scripts/clockify_from_codex.py "9:30-11 worked on Nova agent"
python scripts/clockify_from_codex.py "break 1-1:15 today"
python scripts/clockify_from_codex.py "9-10 on 2026-04-02 tz=Asia/Kolkata worked on logging"
```

### Message Format

- Time window is required: `start-end` or `start to end`
- Optional prefix: `break ...` (otherwise assumes billable)
- Optional date: `today`, `tomorrow`, `yesterday`, or `YYYY-MM-DD` (can be prefixed with `on`)
- Optional timezone: `tz=Region/City` or `timezone=Region/City`
- For billable entries, include a short description after the time window

