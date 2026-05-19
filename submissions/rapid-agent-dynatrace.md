# Google Cloud Rapid Agent — Dynatrace Track submission

**Project name**: gemini-dynatrace-agent

**Tagline**: A Gemini 2.0 Flash agent that investigates Dynatrace problems end-to-end through the official MCP server — DQL queries, evidence-cited root causes, and a ranked remediation punch-list with deterministic idempotency keys.

**Track**: Dynatrace

## What it does

The agent is a site-reliability investigation assistant. For any opened problem, it runs the chain a senior SRE would: list problems, pick the top by severity, execute DQL against the impacted service's logs and traces, and summarize the most likely root cause with cited evidence. When asked for a fix, it emits a ranked remediation punch-list where every step carries a deterministic idempotency key (slug of problem-id + step-index), so a downstream system can replay safely.

Every generated DQL is run through `verify_dql` before `execute_dql`. A second, optional MCP layer (`agent-safety-mcp`) is attached over Streamable HTTP, so every call the agent emits can also be validated and policy-checked before it reaches Dynatrace.

## How it uses Google Cloud + Dynatrace

- **Vertex AI**: Gemini 2.0 Flash is the planner / responder. `GOOGLE_GENAI_USE_VERTEXAI=TRUE` routes through Vertex.
- **Google Cloud Agent Builder (ADK)**: the agent is wired with `google.adk.agents.Agent` + `McpToolset` + `StdioConnectionParams`. `adk deploy cloud_run --with_ui` produces a hosted chat URL judges can open and try.
- **Dynatrace**: live observability platform. The agent connects through the official `@dynatrace-oss/dynatrace-mcp-server`. Supports platform-token or OAuth-client-credential auth against any Dynatrace Platform tenant.
- **Dynatrace MCP tools**: `list_problems`, `list_vulnerabilities`, `execute_dql`, `verify_dql`, `find_entity_by_name`, `generate_dql_from_natural_language`, `chat_with_davis_copilot` — enough to drive a full investigation.

## Why Dynatrace

Dynatrace is the rare full-stack observability platform that exposes a first-party MCP server with DQL access. That means a Gemini agent can read the same telemetry an SRE uses to find root causes — without bolting on a brittle API wrapper. The investigation chain (problems → DQL → root cause → remediation) is fully expressible against MCP tools.

## What the agent will be asked

In the 3-min demo video:

1. "What problems opened in the last hour? For the top severity, run DQL to pull the impacted service's logs."
2. "For problem P-2026-1147, what's the likely root cause based on the trace and log evidence?"
3. "Generate a ranked remediation punch-list, with a deterministic idempotency key per item."

The judge sees Gemini decide between Dynatrace MCP tools, verify a DQL query before executing it, ground a root-cause claim in real entities, and emit a remediation list where every item carries a stable idempotency key.

## Stack

- Google Cloud: **Vertex AI** (Gemini 2.0 Flash) + **Cloud Run** (hosted via `adk deploy cloud_run`)
- Dynatrace: **Dynatrace Platform tenant** + **@dynatrace-oss/dynatrace-mcp-server** (official)
- Python 3.12, google-adk 1.33, mcp 1.x
- Optional second MCP: agent-safety-mcp (validate_args / check_egress / diff_snapshot)

## Links

- Repo: https://github.com/MukundaKatta/gemini-dynatrace-agent
- Hosted demo URL: *<filled after Cloud Run deploy>*
- 3-min demo video: *<filled when recorded>*

## Originality

This project was newly created during the contest period. It does not modify any earlier project. It uses the official Dynatrace MCP server as a third-party dependency, and optionally the author's `agent-safety-mcp` HTTP service, also created within the contest period. No code from earlier projects is forked or embedded; both MCP services are accessed only via their public protocol interfaces.
