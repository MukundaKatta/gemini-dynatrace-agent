# gemini-dynatrace-agent

A Gemini 2.0 Flash agent on Vertex AI that investigates **Dynatrace** problems end-to-end (DQL → root cause → ranked remediation with idempotency keys) via the official **Dynatrace MCP server**, with an optional **agent-safety-mcp** guardrail layer.

Built for the Google Cloud Rapid Agent Hackathon — Dynatrace track.

## Architecture

```
+--------------+          +---------------------+
|   Browser    |  chat    |  ADK web UI on      |
|  (judge)     +--------->|  Cloud Run          |
+--------------+          +----------+----------+
                                     |
                                     | function-calling loop
                                     v
                          +----------+----------+
                          |  Gemini 2.0 Flash   |
                          |  on Vertex AI       |
                          +----------+----------+
                                     |
                  MCP stdio          |        MCP streamable-http
        +------------------+         |         +-----------------------+
        | Dynatrace MCP    |<--------+-------->| agent-safety-mcp      |
        | (DT_ENVIRONMENT) |                   | (optional guardrails) |
        +--------+---------+                   +-----------------------+
                 |
                 | Platform token or OAuth client credentials
                 v
        +--------+---------+
        | Dynatrace        |
        | problems + DQL   |
        +------------------+
```

- **Investigation-shaped**: the system prompt forces list_problems → execute_dql → summarize root cause with evidence.
- **Safe DQL**: every generated DQL goes through `verify_dql` before `execute_dql`.
- **Idempotent remediation**: every step of the ranked fix punch-list gets a deterministic idempotency key so downstream systems can dedupe replays.
- **Safety layer**: validate_args / check_egress / diff_snapshot live in a separate MCP service for layered defense.

## Local dev

Requires Python 3.11+ and Node 22.10+ (for `npx @dynatrace-oss/dynatrace-mcp-server`).

```bash
pip install -e .
export DT_ENVIRONMENT='https://<tenant>.apps.dynatrace.com'
# Auth (either platform token, or OAuth client credentials):
export DT_PLATFORM_TOKEN='...'
# OR
# export OAUTH_CLIENT_ID='...'
# export OAUTH_CLIENT_SECRET='...'

export GOOGLE_GENAI_USE_VERTEXAI=TRUE
export GOOGLE_CLOUD_PROJECT=<your-project>
export GOOGLE_CLOUD_LOCATION=us-central1
# Optional: layer on the safety guardrails
export AGENT_SAFETY_MCP_URL=https://agent-safety-mcp-444075785245.us-central1.run.app/mcp

adk web .
```

Then open http://localhost:8000.

## Deploy to Cloud Run

```bash
adk deploy cloud_run --project="$GOOGLE_CLOUD_PROJECT" \
  --region=us-central1 --service_name=dynatrace-agent \
  --with_ui --allow_origins='*' .
```

Set the following on the Cloud Run service:
- `GOOGLE_GENAI_USE_VERTEXAI=TRUE`
- `GOOGLE_CLOUD_PROJECT`
- `GOOGLE_CLOUD_LOCATION`
- `DT_ENVIRONMENT`
- `DT_PLATFORM_TOKEN` (or `OAUTH_CLIENT_ID` + `OAUTH_CLIENT_SECRET`)
- `AGENT_SAFETY_MCP_URL` (optional)

## What to ask it

Once deployed against a Dynatrace tenant with live problems:

- "What problems opened in the last hour? For the top severity, run DQL to pull the impacted service's logs."
- "For problem P-2026-1147, what's the likely root cause based on the trace and log evidence?"
- "Generate a ranked remediation punch-list with an idempotency key per item."

The agent calls `list_problems` / `verify_dql` / `execute_dql` / `find_entity_by_name` MCP tools and grounds every claim in real Dynatrace records.

## Why this isn't an extension of pre-existing work

The Rapid Agent rules require projects to be newly created during the contest period, not modifications or extensions of earlier work. The agent in this repo is brand new: every Python file in `agent/` was written from scratch during the contest window, and the git history starts inside that window. The two MCP servers it talks to (`@dynatrace-oss/dynatrace-mcp-server`, published by Dynatrace, and `agent-safety-mcp`) are consumed strictly over their public MCP protocol interface. There is no fork, no vendored copy, and no source-level modification of either. They are runtime dependencies, in the same sense a Cloud Run service depends on Vertex AI. The novel contribution is the agent itself: the prompt, the investigation chain, the deterministic idempotency-key scheme, the Cloud Run packaging, and the safety-layer composition.

## License

Apache 2.0
