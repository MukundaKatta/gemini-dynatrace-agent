"""Programmatic runner for the gemini-dynatrace-agent.

Two paths:
- `ask(question, use_llm=True)`: full ADK Runner against Vertex AI
  Gemini 2.5 Flash. Requires GOOGLE_CLOUD_PROJECT and
  GOOGLE_GENAI_USE_VERTEXAI=true in the environment.
- `ask(question, use_llm=False)` (default for tests/smoke): a
  deterministic local tool-chain that walks list_problems ->
  get_problem_details -> find_entity -> get_logs_for_entity ->
  execute_dql and renders the same 5-section RCA the LLM would produce.
  Runs with zero Dynatrace credentials and gives tests a stable
  assertion target.
"""

from __future__ import annotations

import asyncio
import os
import re
from dataclasses import dataclass, field
from typing import Any

from gemini_dynatrace_agent.agent import AGENT_NAME, build_agent
from gemini_dynatrace_agent import tools as agent_tools


try:
    from google.adk.runners import Runner
    from google.adk.sessions import InMemorySessionService
    from google.genai import types
    _ADK_RUNNER_AVAILABLE = True
except ImportError:  # pragma: no cover
    _ADK_RUNNER_AVAILABLE = False


@dataclass
class AgentResponse:
    final_text: str
    events: list[dict[str, Any]] = field(default_factory=list)
    error: str | None = None


# A Dynatrace problem display id looks like "P-2401" (optionally "P2401").
_PID_RE = re.compile(r"\bp-?(\d{2,6})\b", re.IGNORECASE)

# Davis severity ordering: lower rank == more severe.
_SEVERITY_ORDER = {
    "AVAILABILITY":           0,
    "ERROR":                  1,
    "PERFORMANCE":            2,
    "RESOURCE_CONTENTION":    3,
    "CUSTOM_ALERT":           4,
    "MONITORING_UNAVAILABLE": 5,
}


def _severity_rank(level: str) -> int:
    return _SEVERITY_ORDER.get(level, 99)


def _extract_problem_id(question: str, known_ids: list[str]) -> tuple[str | None, bool]:
    """Return (problem_id, found).

    - A problem id that is in list_problems -> (id, True).
    - A problem-shaped id that is not known -> (id, False) so the caller
      can report "not found" instead of inventing a root cause.
    - No problem id at all -> (None, False) -> fleet summary.
    """
    m = _PID_RE.search(question or "")
    if not m:
        return None, False
    pid = f"P-{m.group(1)}"
    return pid, pid in known_ids


def _join(names: list[str]) -> str:
    names = [n for n in names if n]
    if not names:
        return "no entities"
    if len(names) == 1:
        return names[0]
    if len(names) == 2:
        return f"{names[0]} and {names[1]}"
    return ", ".join(names[:-1]) + f", and {names[-1]}"


def _build_dql(entity_id: str) -> str:
    """Build the confirming DQL query for a root-cause entity."""
    return (
        f'fetch logs | filter dt.entity.service == "{entity_id}" '
        f'| filter loglevel == "ERROR" | summarize count(), by:{{bin(timestamp, 1m)}}'
    )


# ---------------------------------------------------------------------------
# Deterministic local chain (no LLM). Also used as the no-LLM smoke path.
# ---------------------------------------------------------------------------


def _render_not_found(problem_id: str, known_ids: list[str]) -> str:
    known = ", ".join(known_ids) if known_ids else "no open problems"
    return (
        f"ROOT CAUSE: UNKNOWN {problem_id} - not found in this Dynatrace environment.\n"
        f"EVIDENCE: list_problems returned {known}; {problem_id} is not among the "
        "open problems, so there is no detail, entity, or log history to read.\n"
        "IMPACT: Not assessed; the problem does not exist or is not open.\n"
        "DQL: (none; no root-cause entity to query)\n"
        "NEXT STEP: Re-check the problem id, or call list_problems to see the open "
        "problems. This agent is read-only."
    )


def _render_rca(
    problem_id: str,
    problem: dict[str, Any],
    root_entity: dict[str, Any],
    logs: list[dict[str, Any]],
    dql_res: dict[str, Any],
) -> str:
    title = problem.get("title", "")
    sev = problem.get("severityLevel", "")
    status = problem.get("status", "")
    start = problem.get("startTime", "")
    rce = problem.get("rootCauseEntity") or {}
    if root_entity.get("found"):
        entity_id = root_entity.get("entityId", "")
        entity_name = root_entity.get("displayName", "") or entity_id
    else:
        entity_id = rce.get("entityId", "")
        entity_name = rce.get("name", "") or entity_id
    impacted = [ie.get("name", "") for ie in problem.get("impactedEntities", [])]

    root_cause = (
        f"ROOT CAUSE: {entity_name} ({entity_id}) is the root cause of "
        f'{problem_id} - "{title}" (severityLevel {sev}, status {status}).'
    )

    if logs:
        e0 = logs[0]
        evidence = (
            f"EVIDENCE: The most recent log on {entity_name} is "
            f'[{e0["level"]}] "{e0["content"]}" at {e0["timestamp"]}'
        )
        if len(logs) > 1:
            e1 = logs[1]
            evidence += f', preceded by [{e1["level"]}] "{e1["content"]}" at {e1["timestamp"]}'
        evidence += (
            f". A confirming DQL aggregation returned {dql_res.get('scalar', 0)} "
            "ERROR records."
        )
    else:
        evidence = f"EVIDENCE: No log records were returned for {entity_name}."

    impact = f"IMPACT: {problem_id} has impacted {_join(impacted)} since {start}."

    dql = f"DQL: Run this in Grail to confirm: {dql_res.get('query', '')}"

    if sev == "RESOURCE_CONTENTION":
        action = f"Relieve the resource pressure on {entity_name} (scale out or shed load)"
    elif sev == "ERROR":
        action = f"Restore the failing dependency behind {entity_name}'s errors"
    elif sev == "PERFORMANCE":
        action = f"Profile and tune the slow path in {entity_name}"
    elif sev == "AVAILABILITY":
        action = f"Restore availability of {entity_name}"
    else:
        action = f"Investigate {entity_name}"
    next_step = (
        f"NEXT STEP: {action}, then watch {problem_id} close in Dynatrace. This "
        "agent is read-only: it diagnoses and does not restart services or change "
        "Dynatrace."
    )

    return "\n".join([root_cause, evidence, impact, dql, next_step])


def _render_fleet() -> str:
    problems = agent_tools.list_problems().get("problems", [])
    if not problems:
        return (
            "ROOT CAUSE: No open problems in this Dynatrace environment.\n"
            "EVIDENCE: list_problems returned no OPEN problems.\n"
            "IMPACT: None; nothing is currently impacted.\n"
            "DQL: (none)\n"
            "NEXT STEP: Nothing to investigate. This agent is read-only."
        )
    ranked = sorted(problems, key=lambda p: _severity_rank(p.get("severityLevel", "")))
    top = ranked[0]
    listing = ", ".join(
        f'{p["problemId"]} "{p["title"]}" (severityLevel {p["severityLevel"]})'
        for p in problems
    )
    root_cause = (
        f"ROOT CAUSE: {len(problems)} open problem(s): {listing}. The most severe "
        f'is {top["problemId"]} (severityLevel {top["severityLevel"]}).'
    )

    detail = agent_tools.get_problem_details(top["problemId"])
    rce = detail.get("rootCauseEntity") or {}
    entity_id = rce.get("entityId", "")
    entity_name = rce.get("name", "") or entity_id
    logs = agent_tools.get_logs_for_entity(entity_id).get("logs", [])
    if logs:
        e = logs[0]
        evidence = (
            f"EVIDENCE: The most recent log on {entity_name} is "
            f'[{e["level"]}] "{e["content"]}" at {e["timestamp"]}.'
        )
    else:
        evidence = f"EVIDENCE: No log records were returned for {entity_name}."

    impacted = [ie.get("name", "") for ie in detail.get("impactedEntities", [])]
    impact = (
        f'IMPACT: {top["problemId"]} has impacted {_join(impacted)} since '
        f'{detail.get("startTime", "")}.'
    )
    dql = f"DQL: {_build_dql(entity_id)}"
    next_step = (
        f'NEXT STEP: Ask "what is the root cause of {top["problemId"]}?" for the '
        "full ROOT CAUSE / EVIDENCE / IMPACT / DQL breakdown. This agent is "
        "read-only: it diagnoses and does not restart services or change Dynatrace."
    )
    return "\n".join([root_cause, evidence, impact, dql, next_step])


def _render_triage(question: str) -> str:
    listing = agent_tools.list_problems().get("problems", [])
    known_ids = [p["problemId"] for p in listing]
    pid, found = _extract_problem_id(question, known_ids)
    if pid is None:
        return _render_fleet()
    if not found:
        return _render_not_found(pid, known_ids)
    problem = agent_tools.get_problem_details(pid)
    if not problem.get("found"):
        return _render_not_found(pid, known_ids)
    rce = problem.get("rootCauseEntity") or {}
    entity_id = rce.get("entityId", "")
    root_entity = agent_tools.find_entity(entity_id)
    logs = agent_tools.get_logs_for_entity(entity_id).get("logs", [])
    dql_query = _build_dql(entity_id)
    dql_res = agent_tools.execute_dql(dql_query)
    return _render_rca(pid, problem, root_entity, logs, dql_res)


# ---------------------------------------------------------------------------
# Full ADK Runner path (real Vertex AI Gemini call)
# ---------------------------------------------------------------------------


async def _ainvoke_llm(question: str, *, model: str) -> AgentResponse:
    agent = build_agent(model=model)
    if agent is None or not _ADK_RUNNER_AVAILABLE:
        return AgentResponse(
            final_text="(offline) google-adk not installed; cannot run LLM path.",
            events=[],
            error="ADK not available",
        )
    session_service = InMemorySessionService()
    app_name = AGENT_NAME
    user_id = os.getenv("USER", "demo")
    session = await session_service.create_session(app_name=app_name, user_id=user_id)
    runner = Runner(agent=agent, app_name=app_name, session_service=session_service)
    content = types.Content(role="user", parts=[types.Part(text=question)])
    events: list[dict[str, Any]] = []
    final_text = ""
    async for event in runner.run_async(
        user_id=user_id, session_id=session.id, new_message=content
    ):
        ev = {
            "author":   getattr(event, "author", None),
            "is_final": event.is_final_response() if hasattr(event, "is_final_response") else False,
        }
        if hasattr(event, "content") and event.content is not None:
            parts = getattr(event.content, "parts", []) or []
            ev["text"] = "".join(getattr(p, "text", "") or "" for p in parts)
            if ev["is_final"]:
                final_text = ev["text"]
        events.append(ev)
    return AgentResponse(final_text=final_text, events=events)


def ask(
    question: str,
    *,
    use_llm: bool = False,
    model: str = "gemini-2.5-flash",
) -> AgentResponse:
    """Run the agent on a question.

    use_llm=False (default): deterministic local tool-chain. No cloud
    credentials needed. Used by tests and the smoke script.

    use_llm=True: full Vertex AI Gemini 2.5 Flash call via ADK Runner.
    Requires GOOGLE_CLOUD_PROJECT + GOOGLE_GENAI_USE_VERTEXAI=true.
    """
    if use_llm:
        return asyncio.run(_ainvoke_llm(question, model=model))
    return AgentResponse(final_text=_render_triage(question), events=[])
