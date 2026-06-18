# gemini-dynatrace-agent

An incident root-cause-analysis agent built on **Google Cloud Agent
Builder (ADK)**, **Vertex AI Gemini 2.5 Flash**, and the **Dynatrace MCP
server** (`@dynatrace-oss/dynatrace-mcp-server`).

You name a problem ("what is the root cause of P-2401?"). The agent reads
the problem, its root-cause entity, that entity's recent logs, and a
confirming DQL aggregation, then returns a **ROOT CAUSE** analysis with
byte-for-byte evidence: the exact problem title, the exact severityLevel,
the exact entity names, the exact log lines, the exact timestamps, and a
ready-to-run DQL query. No paraphrasing.

Built for the Google Cloud Rapid Agent Hackathon, Dynatrace partner
track. Deadline: 2026-06-11.

## What it does

The agent uses five read-only operations the Dynatrace MCP server
exposes:

1. `list_problems(status)` lists the open problems with their problemId,
   title, and severityLevel.
2. `get_problem_details(problem_id)` reads the title, severityLevel,
   impactLevel, status, startTime, rootCauseEntity, and impactedEntities.
3. `find_entity(name_or_id)` resolves the root-cause entity to its
   entityId, displayName, and type.
4. `get_logs_for_entity(entity_id)` reads the entity's most recent log
   records (each has a `timestamp`, a `level`, and `content`).
5. `execute_dql(query)` runs a confirming aggregation over Grail.

The answer is five labeled sections: **ROOT CAUSE**, **EVIDENCE**,
**IMPACT**, **DQL**, **NEXT STEP**. Every problem id, title,
severityLevel, entity name, log line, timestamp, and DQL query is
byte-for-byte from a tool result. An unknown problem id is reported as
**UNKNOWN** with no invented evidence. The agent is read-only: it
diagnoses, it never closes a problem or restarts a service.

## Demo scenario

Ask: `What is the root cause of problem P-2401?`

The agent:
1. Lists two open problems (`P-2401`, `P-2402`).
2. Reads `P-2401` ("High CPU saturation on checkout-service"):
   severityLevel `RESOURCE_CONTENTION`, root-cause entity
   `SERVICE-CHECKOUT`, startTime `2026-05-28T05:40:00Z`.
3. Resolves `SERVICE-CHECKOUT` to `checkout-service` (type `SERVICE`).
4. Reads its logs: most recent is `[ERROR] GC overhead limit exceeded;
   CPU at 98% for 120s` at `2026-05-28T05:42:11Z`.
5. Runs a confirming DQL aggregation (143 ERROR records).
6. Returns **ROOT CAUSE: checkout-service (SERVICE-CHECKOUT)** with the
   verbatim title, the log line, the timestamps, and the DQL query all
   quoted exactly.

**Live demo:** https://gemini-dynatrace-agent-1030412920700.us-central1.run.app
(stub mode, no credentials needed).

## Quickstart (stub mode, zero cloud setup)

```sh
python -m venv .venv
.venv/bin/pip install -e ".[dev]"

# Run the deterministic smoke (no LLM call, no Dynatrace creds needed)
.venv/bin/python smoke.py

# Run the test suite
.venv/bin/pytest -q
```

Stub mode is the default. The five tools return hand-written fixtures
shaped exactly like the Dynatrace MCP server's responses, so agent
behavior is identical between stub and real mode.

### Zero-dependency tests

The core tool-chain and the deterministic RCA renderer have a parallel
test suite written against the Python **standard library** `unittest`
only -- no pytest, no google-adk, no pip install. Run it on a bare
interpreter:

```sh
GEMINI_DYNATRACE_STUB=1 PYTHONPATH=src python -m unittest discover -s tests
```

`tests/test_runner_stdlib.py` imports and exercises the real
`gemini_dynatrace_agent` code (the five tools, the verbatim-citation
contract, severity ranking, problem-id extraction, and the
fleet/unknown/RCA renderers). The `.github/workflows/ci.yml` lane runs
exactly this command (plus `python -m py_compile` and `smoke.py`) across
Python 3.10-3.13, while `test.yml` installs the full ADK stack and runs
the pytest suite.

## Real mode (live Dynatrace MCP server + Vertex AI Gemini)

In real mode the agent is wired to the live Dynatrace MCP server over
stdio via an ADK `McpToolset`. Set:

```sh
# Switch off stub mode -> the agent uses the Dynatrace MCP server
export GEMINI_DYNATRACE_STUB=0

# Dynatrace (the MCP server reads these)
export DT_ENVIRONMENT="https://abc12345.apps.dynatrace.com"
export DT_PLATFORM_TOKEN="<platform-token>"

# Vertex AI Gemini
export GOOGLE_CLOUD_PROJECT="my-gcp-project"
export GOOGLE_CLOUD_LOCATION="us-central1"
export GOOGLE_GENAI_USE_VERTEXAI=true
```

The MCP server itself is launched by ADK as:

```sh
npx -y @dynatrace-oss/dynatrace-mcp-server
```

The agent only ever calls read-only problem / entity / log / DQL
operations, so it can diagnose but never change Dynatrace. Then:

```python
from gemini_dynatrace_agent.runner import ask
print(ask("What is the root cause of problem P-2401?", use_llm=True).final_text)
```

## Environment variables

| Variable                    | Purpose                                    | Default |
| --------------------------- | ------------------------------------------ | ------- |
| `GEMINI_DYNATRACE_STUB`     | `1` = fixtures, `0` = live Dynatrace MCP   | `1`     |
| `DT_ENVIRONMENT`            | Dynatrace environment URL (real mode only) | unset   |
| `DT_PLATFORM_TOKEN`         | Dynatrace platform token (real mode only)  | unset   |
| `GOOGLE_CLOUD_PROJECT`      | Vertex AI project (LLM path only)          | unset   |
| `GOOGLE_CLOUD_LOCATION`     | Vertex AI region                           | unset   |
| `GOOGLE_GENAI_USE_VERTEXAI` | `true` to use Vertex AI Gemini             | unset   |

## Output contract

Five sections, in order, from `src/gemini_dynatrace_agent/prompt.py`.

- **ROOT CAUSE**: the root-cause entity (displayName + entityId) and the
  problem id, title, and verbatim severityLevel/status.
- **EVIDENCE**: the most recent log content, level, and timestamp, plus
  the `execute_dql` count.
- **IMPACT**: which entities are impacted and since when, quoting the
  impacted entity names and the startTime.
- **DQL**: the verbatim DQL query to paste into Grail to confirm.
- **NEXT STEP**: one concrete action.

## Repo layout

```
src/gemini_dynatrace_agent/
  __init__.py
  agent.py     # build_agent() -> ADK LlmAgent with Dynatrace tools
  prompt.py    # 5-section system prompt (ROOT CAUSE/EVIDENCE/...)
  runner.py    # ask() with use_llm toggle for tests vs Vertex AI
  stubs.py     # fixtures shaped like the Dynatrace MCP server
  tools.py     # 5 tools + real-mode McpToolset wiring

tests/
  conftest.py
  test_tools.py
  test_agent.py

smoke.py        # end-to-end stub-mode smoke test
main.py         # FastAPI entry for Cloud Run
Procfile
pyproject.toml
LICENSE         # MIT
```

## License

MIT, see `LICENSE`.
