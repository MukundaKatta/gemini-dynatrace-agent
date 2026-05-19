"""Gemini agent that investigates Dynatrace problems end-to-end with DQL via MCP.

Architecture:
  - Gemini 2.0 Flash on Vertex AI is the planner / responder.
  - Dynatrace MCP server (official from dynatrace-oss) exposes list_problems /
    execute_dql / verify_dql / list_vulnerabilities / chat_with_davis_copilot
    tools against the user's Dynatrace platform tenant.
  - agent-safety MCP server provides validate_args + check_egress + diff_snapshot
    so the agent's DQL calls are sanity-checked before they hit Dynatrace.

Run locally with `adk web` in the project root.
Deploy with `adk deploy cloud_run --with_ui`.
"""

from __future__ import annotations

import os
from typing import Any

from google.adk.agents import Agent
from google.adk.tools.mcp_tool import McpToolset
from google.adk.tools.mcp_tool.mcp_session_manager import (
    StdioConnectionParams,
    StreamableHTTPConnectionParams,
)
from mcp import StdioServerParameters


def _dynatrace_toolset() -> McpToolset:
    """Spawn the official Dynatrace MCP server as a stdio subprocess."""
    env_url = os.environ.get("DT_ENVIRONMENT")
    if not env_url:
        raise RuntimeError(
            "DT_ENVIRONMENT is required. Set it to your Dynatrace Platform URL "
            "(not a classic .live.dynatrace.com URL)."
        )
    env: dict[str, str] = {"DT_ENVIRONMENT": env_url}
    if (token := os.environ.get("DT_PLATFORM_TOKEN")):
        env["DT_PLATFORM_TOKEN"] = token
    if (cid := os.environ.get("OAUTH_CLIENT_ID")):
        env["OAUTH_CLIENT_ID"] = cid
    if (csecret := os.environ.get("OAUTH_CLIENT_SECRET")):
        env["OAUTH_CLIENT_SECRET"] = csecret
    if not (token or (cid and csecret)):
        raise RuntimeError(
            "Auth required: set DT_PLATFORM_TOKEN, or both OAUTH_CLIENT_ID and "
            "OAUTH_CLIENT_SECRET."
        )
    return McpToolset(
        connection_params=StdioConnectionParams(
            server_params=StdioServerParameters(
                command="npx",
                args=["-y", "@dynatrace-oss/dynatrace-mcp-server@latest"],
                env=env,
            ),
            timeout=45,
        ),
    )


def _safety_toolset() -> McpToolset | None:
    """Optionally attach the agent-safety-mcp HTTP endpoint for guardrails."""
    url = os.environ.get("AGENT_SAFETY_MCP_URL")
    if not url:
        return None
    return McpToolset(
        connection_params=StreamableHTTPConnectionParams(url=url),
    )


SYSTEM_PROMPT = """\
You are a site-reliability investigation agent. Your data source is a
Dynatrace platform tenant, accessed read-only through MCP tools.

Rules:
1. Before answering, query Dynatrace. Never invent a problem id, entity id,
   service name, or DQL query result.
2. For an investigation, run this chain: list_problems -> pick the top by
   severity -> execute_dql against the impacted service's logs and traces ->
   summarize the most likely root cause with evidence.
3. Cite the problem id, entity id, and timestamp for every claim.
4. When generating DQL, call verify_dql before execute_dql.
5. When asked for a remediation plan, emit a 3-item ranked punch-list. Each
   item gets a deterministic idempotency key (lowercase hyphenated slug of
   problem-id + step-index) so a downstream system can dedupe replays.
6. Keep replies short. No filler, no apologies, no restating the question.

When you build a non-trivial DQL query and the agent-safety tools are
available, run validate_args on the call before sending it to Dynatrace.\
"""


def _build_root_agent() -> Agent:
    tools: list[Any] = [_dynatrace_toolset()]
    safety = _safety_toolset()
    if safety is not None:
        tools.append(safety)
    return Agent(
        model=os.environ.get("GEMINI_MODEL", "gemini-2.0-flash-001"),
        name="sre_investigation_agent",
        instruction=SYSTEM_PROMPT,
        tools=tools,
    )


def __getattr__(name: str) -> Any:
    """Lazy module attribute access.

    `root_agent` is built on first access, not at import time. That keeps imports
    cheap (and testable) without requiring a live Dynatrace tenant just to
    inspect the module. ADK's loader reads `agent.root_agent`, which triggers
    this hook the first time it's referenced.
    """
    if name == "root_agent":
        value = _build_root_agent()
        globals()["root_agent"] = value
        return value
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
