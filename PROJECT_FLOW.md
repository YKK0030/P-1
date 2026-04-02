# Project Flow

This document explains how the current Telegram + Agno + Clockify project works end to end.

## High-Level Graph

```mermaid
flowchart TD
    A[Telegram User Message] --> B[main.py]
    B --> C{Authorized User?}
    C -- No --> D[Reply: THIS BOT IS ONLY ACCESSIBLE FOR "YKK"]
    C -- Yes --> E[Send 'Thinking...' message]
    E --> F[adk_runner.run_agent]

    F --> G[memory.cache.get_cache]
    G --> H[Fetch last 5 messages]
    H --> I[Build context query]
    I --> J[build_nova_agent in adkagents/root_agent.py]

    J --> K[Agno Agent + Gemini Model]
    K --> L{Need Tool?}

    L -- No --> M[Direct LLM Response]
    L -- Email --> N[tools.email_tool.fetch_todays_emails]
    L -- Web --> O[tools.web_search_tool.search_web]
    L -- Image --> P[tools.image_tool.generate_image]
    L -- Billable --> Q[tools.clockify_tool.create_billable_time_entry]
    L -- Break --> R[tools.clockify_tool.create_break_time_entry]

    Q --> S[Parse date/time]
    R --> S
    S --> T[Build Clockify payload]
    T --> U[POST to Clockify API]
    U --> V[Tool result]

    N --> V
    O --> V
    P --> V
    M --> W[Final agent response]
    V --> W

    W --> X[memory.cache.cache_history]
    X --> Y[Store user + assistant messages]
    Y --> Z[main.py sends final Telegram reply]
```

## Request Flow

### 1. Telegram entrypoint

File: [main.py](/d:/Personal-AI/P-1/main.py)

- The bot starts with `ApplicationBuilder().token(BOT_TOKEN).build()`.
- It registers:
  - `/start`
  - `/clear`
  - normal text messages
- Every incoming message first passes the Telegram authorization check.
- Only chat ID `1254758211` is allowed.
- Any other user gets:

```text
THIS BOT IS ONLY ACCESSIBLE FOR "YKK"
```

### 2. Incoming message handling

When an authorized user sends a normal text message:

1. `main.py` logs the incoming message.
2. The bot sends `🤖 Thinking...`.
3. `main.py` calls `run_agent(user_id, query_text)` from [adk_runner.py](/d:/Personal-AI/P-1/adk_runner.py).

## Agent Flow

### 3. Context building

File: [adk_runner.py](/d:/Personal-AI/P-1/adk_runner.py)

- `get_cache(user_id, limit=5)` is called.
- Only the last `5` cached messages are retrieved for context.
- If history exists, the runner builds this structure:

```text
PREVIOUS CONVERSATION HISTORY:
...

---

CURRENT USER MESSAGE:
...
```

### 4. Agent creation

File: [adkagents/root_agent.py](/d:/Personal-AI/P-1/adkagents/root_agent.py)

- `build_nova_agent()` creates the Agno agent.
- The agent uses:
  - `agno.agent.Agent`
  - `agno.models.google.Gemini`
- Gemini API keys are managed through `APIKeyRotator` from [config/config.py](/d:/Personal-AI/P-1/config/config.py).
- If one Gemini key hits quota, the runner can rotate to the next key.

### 5. Agent decision

Nova decides whether to:

- answer directly
- fetch emails
- do web search
- generate image
- create a billable Clockify entry
- create a break Clockify entry

## Tool Flow

### 6. Email tool

File: [tools/email_tool.py](/d:/Personal-AI/P-1/tools/email_tool.py)

- Loads Gmail OAuth credentials
- Refreshes token or runs OAuth flow if needed
- Connects to Gmail via IMAP
- Fetches today's emails only
- Returns structured email data

### 7. Web search tool

File: [tools/web_search_tool.py](/d:/Personal-AI/P-1/tools/web_search_tool.py)

- Uses Tavily if configured
- Falls back to Serper if Tavily is not configured
- Returns search results and optional answer summary

### 8. Image tool

File: [tools/image_tool.py](/d:/Personal-AI/P-1/tools/image_tool.py)

- Currently logs the request
- Returns the fallback error response because the real image flow is not active yet

### 9. Clockify tool

File: [tools/clockify_tool.py](/d:/Personal-AI/P-1/tools/clockify_tool.py)

There are two main Clockify actions:

- `create_billable_time_entry(...)`
- `create_break_time_entry(...)`

#### Billable flow

- Requires:
  - description
  - start time
  - end time
- Automatically uses `CLOCKIFY_DEFAULT_PROJECT_ID` if no explicit project is provided
- Creates payload:

```json
{
  "billable": true,
  "description": "...",
  "projectId": "...",
  "start": "...",
  "end": "...",
  "type": "REGULAR"
}
```

#### Break flow

- Requires:
  - start time
  - end time
- Uses fixed description: `Break`
- Automatically uses `CLOCKIFY_BREAK_PROJECT_ID`
- Creates payload:

```json
{
  "billable": false,
  "description": "Break",
  "projectId": "...",
  "start": "...",
  "end": "...",
  "type": "REGULAR"
}
```

#### Date and time parsing

The Clockify tool currently understands:

- `today`
- `tomorrow`
- `yesterday`
- `11.30`
- `1130`
- `13:30`
- `1:30pm`

If no date is given, it uses today's date in the configured timezone.

## Memory Flow

File: [memory/cache.py](/d:/Personal-AI/P-1/memory/cache.py)

The app tries memory in this order:

1. Upstash Redis REST
2. Redis TCP
3. in-memory fallback

### Current behavior

- Up to 20 messages are stored per user
- Only the last 5 messages are retrieved for agent context
- `/clear` removes that user's stored chat history

## Logging Flow

Current logs now show:

- incoming Telegram messages
- unauthorized access attempts
- thinking message sent
- final outgoing bot reply
- agent start/build/call/response
- cache retrieval and cache save
- Clockify parse/payload/post steps
- Gmail fetch steps
- web search provider/results

## Sequence Graph

```mermaid
sequenceDiagram
    participant U as User
    participant T as Telegram Bot
    participant R as adk_runner.py
    participant C as memory/cache.py
    participant A as Agno Agent
    participant K as Clockify Tool
    participant API as Clockify API

    U->>T: Send message
    T->>T: Check allowed Telegram user
    alt Unauthorized
        T-->>U: THIS BOT IS ONLY ACCESSIBLE FOR "YKK"
    else Authorized
        T-->>U: 🤖 Thinking...
        T->>R: run_agent(user_id, text)
        R->>C: get_cache(limit=5)
        C-->>R: recent history
        R->>A: arun(context_query)
        alt Clockify needed
            A->>K: create_billable_time_entry(...) or create_break_time_entry(...)
            K->>K: Parse date/time
            K->>API: POST /time-entries
            API-->>K: Result
            K-->>A: Tool response
        else No tool needed
            A-->>R: Direct response
        end
        R->>C: cache user + assistant messages
        R-->>T: final response
        T-->>U: final reply
    end
```

## File Responsibility Map

- [main.py](/d:/Personal-AI/P-1/main.py): Telegram bot entrypoint, auth check, reply sending
- [adk_runner.py](/d:/Personal-AI/P-1/adk_runner.py): context building, agent execution, cache usage
- [adkagents/root_agent.py](/d:/Personal-AI/P-1/adkagents/root_agent.py): Nova agent definition and tool wiring
- [tools/clockify_tool.py](/d:/Personal-AI/P-1/tools/clockify_tool.py): Clockify entry creation and date/time parsing
- [tools/email_tool.py](/d:/Personal-AI/P-1/tools/email_tool.py): Gmail fetch flow
- [tools/web_search_tool.py](/d:/Personal-AI/P-1/tools/web_search_tool.py): web search providers
- [tools/image_tool.py](/d:/Personal-AI/P-1/tools/image_tool.py): image flow stub
- [memory/cache.py](/d:/Personal-AI/P-1/memory/cache.py): Redis/in-memory cache
- [config/config.py](/d:/Personal-AI/P-1/config/config.py): config values and Gemini key rotation
- [config/logger.py](/d:/Personal-AI/P-1/config/logger.py): shared logger

## Current Notes

- The app is Telegram-first. Everything starts from `main.py`.
- The project name `adk_runner.py` remains for compatibility, but the runtime is now Agno-based.
- The Clockify flow is one of the most structured parts of the project now.
- Image generation is still stubbed and not fully active yet.
