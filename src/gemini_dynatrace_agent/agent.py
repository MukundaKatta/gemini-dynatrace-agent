"""ADK Gemini 2.5 Flash agent that performs root-cause analysis on
Dynatrace problems.

Two modes (toggled by env var GEMINI_DYNATRACE_STUB):
- "1" (default): the five tools return hand-written fixtures from
  `stubs.py`. Lets reviewers reproduce the demo with zero Dynatrace setup.
- "0": the agent is wired to the live Dynatrace MCP server
  (@dynatrace-oss/dynatrace-mcp-server) over stdio via an ADK McpToolset.

Either way the agent's job is identical: read a problem, its root-cause
entity, that entity's logs, and a confirming DQL aggregation, then report
the root cause with verbatim evidence.
"""

from __future__ import annotations

from typing import Any

from gemini_dynatrace_agent.prompt import SYSTEM_PROMPT
from gemini_dynatrace_agent.tools import build_tools


try:
    from google.adk.agents import LlmAgent
    _ADK_AVAILABLE = True
except ImportError:  # pragma: no cover
    _ADK_AVAILABLE = False


AGENT_NAME = "gemini_dynatrace_agent"


def build_agent(model: str = "gemini-2.5-flash") -> Any:
    """Build the ADK LlmAgent with the Dynatrace RCA tools attached."""
    if not _ADK_AVAILABLE:
        return None
    return LlmAgent(
        model=model,
        name=AGENT_NAME,
        instruction=SYSTEM_PROMPT,
        tools=build_tools(),
    )
