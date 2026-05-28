"""The five agent tools: list_problems, get_problem_details, find_entity,
get_logs_for_entity, execute_dql.

These are the read-only operations the Dynatrace MCP server exposes. In
stub mode (GEMINI_DYNATRACE_STUB=1, the default) the five callables
return hand-written fixtures from `stubs.py` so reviewers can reproduce
the demo with zero Dynatrace credentials. In real mode
(GEMINI_DYNATRACE_STUB=0) `build_tools()` hands the agent an ADK
McpToolset wired to the live Dynatrace MCP server, so the LLM drives the
exact same operations against a real Dynatrace environment.

The five functions are plain callables (they work without ADK, for unit
tests and the deterministic runner). `build_tools()` wraps them for the
agent.
"""

from __future__ import annotations

import os
from typing import Any

from gemini_dynatrace_agent import stubs


def _is_stub() -> bool:
    return os.environ.get("GEMINI_DYNATRACE_STUB", "1") == "1"


# ---------------------------------------------------------------------------
# Tool 1: list_problems
# ---------------------------------------------------------------------------


def list_problems(status: str = "OPEN") -> dict[str, Any]:
    """List problems in the Dynatrace environment.

    Returns: {"problems": [{"problemId", "title", "severityLevel",
    "status", "impactedEntityCount"}, ...]}
    """
    return {"problems": stubs.stub_list_problems(status)}


# ---------------------------------------------------------------------------
# Tool 2: get_problem_details
# ---------------------------------------------------------------------------


def get_problem_details(problem_id: str = "") -> dict[str, Any]:
    """Fetch one problem's full detail.

    Returns the problem with `found: True` and fields title,
    severityLevel, impactLevel, status, startTime, rootCauseEntity, and
    impactedEntities; or `found: False` when the problem id is unknown.
    """
    return stubs.stub_get_problem_details(problem_id)


# ---------------------------------------------------------------------------
# Tool 3: find_entity
# ---------------------------------------------------------------------------


def find_entity(name_or_id: str = "") -> dict[str, Any]:
    """Resolve an entity by its entityId or displayName.

    Returns: {"entityId", "displayName", "type", "found"} or
    `found: False` when the entity cannot be resolved.
    """
    return stubs.stub_find_entity(name_or_id)


# ---------------------------------------------------------------------------
# Tool 4: get_logs_for_entity
# ---------------------------------------------------------------------------


def get_logs_for_entity(entity_id: str = "") -> dict[str, Any]:
    """List the most recent log records for an entity (newest first).

    Returns: {"entityId", "found", "logs": [{"timestamp","level",
    "content"}, ...]} with `found: False` when the entity is unknown.
    """
    return stubs.stub_get_logs_for_entity(entity_id)


# ---------------------------------------------------------------------------
# Tool 5: execute_dql
# ---------------------------------------------------------------------------


def execute_dql(query: str = "") -> dict[str, Any]:
    """Run a Dynatrace Query Language (DQL) statement over Grail.

    Returns: {"query", "executed", "rows": [...], "scalar"} where scalar
    is the headline aggregate (for example a log count).
    """
    return stubs.stub_execute_dql(query)


# ---------------------------------------------------------------------------
# ADK tool wiring
# ---------------------------------------------------------------------------


def _build_dynatrace_mcp_toolset() -> Any:
    """Real mode: connect ADK to the Dynatrace MCP server over stdio. The
    LLM then drives the same problems / entity / logs / DQL operations
    that the stub callables emulate.

    Dynatrace credentials are read from the environment by the server
    itself. The toolset is only built in real mode, so tests and the
    offline demo never reach this code.
    """
    from google.adk.tools.mcp_tool import McpToolset, StdioConnectionParams
    from mcp import StdioServerParameters

    server = StdioServerParameters(
        command="npx",
        args=["-y", "@dynatrace-oss/dynatrace-mcp-server"],
        env={
            "DT_ENVIRONMENT": os.environ.get("DT_ENVIRONMENT", ""),
            "DT_PLATFORM_TOKEN": os.environ.get("DT_PLATFORM_TOKEN", ""),
        },
    )
    return McpToolset(connection_params=StdioConnectionParams(server_params=server))


def build_tools() -> list[Any]:
    """Build the agent's tools.

    Stub mode (default): five ADK FunctionTools over the local callables,
    so the demo runs with zero Dynatrace credentials. Real mode: a single
    ADK McpToolset bound to the live Dynatrace MCP server.
    """
    if not _is_stub():
        return [_build_dynatrace_mcp_toolset()]
    from google.adk.tools import FunctionTool

    return [
        FunctionTool(func=list_problems),
        FunctionTool(func=get_problem_details),
        FunctionTool(func=find_entity),
        FunctionTool(func=get_logs_for_entity),
        FunctionTool(func=execute_dql),
    ]
