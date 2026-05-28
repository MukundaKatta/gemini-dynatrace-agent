"""Hand-written fixtures shaped like the Dynatrace MCP server's tool output.

The shapes mirror read-only Dynatrace operations: `list_problems`,
`get_problem_details`, `find_entity`, `get_logs_for_entity`, and
`execute_dql`. Fields follow the Dynatrace Problems v2 API
(`problemId`, `title`, `severityLevel`, `impactLevel`, `status`,
`rootCauseEntity`, `impactedEntities`, `startTime`) and the Grail log
record shape (`timestamp`, `level`, `content`). Keeping the shape
identical to the real MCP server lets the five agent tools (in tools.py)
hold a single code path for both stub and real modes.

Every problem id, entity id, entity name, log line, timestamp, and DQL
query the agent quotes back to the user MUST appear in this file
byte-for-byte.
"""

from __future__ import annotations

from typing import Any


# Three monitored services. Entity ids follow Dynatrace's SERVICE-XXXX shape.
_ENTITIES: dict[str, dict[str, Any]] = {
    "SERVICE-CHECKOUT": {
        "entityId":    "SERVICE-CHECKOUT",
        "displayName": "checkout-service",
        "type":        "SERVICE",
    },
    "SERVICE-PAYMENT": {
        "entityId":    "SERVICE-PAYMENT",
        "displayName": "payment-gateway",
        "type":        "SERVICE",
    },
    "SERVICE-FRONTEND": {
        "entityId":    "SERVICE-FRONTEND",
        "displayName": "web-frontend",
        "type":        "SERVICE",
    },
}


# Two open problems. P-2401 = CPU saturation on checkout-service (demo
# target); P-2402 = error-rate spike on payment-gateway.
_PROBLEMS: dict[str, dict[str, Any]] = {
    "P-2401": {
        "problemId":     "P-2401",
        "title":         "High CPU saturation on checkout-service",
        "severityLevel": "RESOURCE_CONTENTION",
        "impactLevel":   "SERVICES",
        "status":        "OPEN",
        "startTime":     "2026-05-28T05:40:00Z",
        "endTime":       None,
        "rootCauseEntity": {"entityId": "SERVICE-CHECKOUT", "name": "checkout-service"},
        "impactedEntities": [
            {"entityId": "SERVICE-CHECKOUT", "name": "checkout-service"},
            {"entityId": "SERVICE-FRONTEND", "name": "web-frontend"},
        ],
    },
    "P-2402": {
        "problemId":     "P-2402",
        "title":         "Error rate increase on payment-gateway",
        "severityLevel": "ERROR",
        "impactLevel":   "SERVICES",
        "status":        "OPEN",
        "startTime":     "2026-05-28T06:01:00Z",
        "endTime":       None,
        "rootCauseEntity": {"entityId": "SERVICE-PAYMENT", "name": "payment-gateway"},
        "impactedEntities": [
            {"entityId": "SERVICE-PAYMENT", "name": "payment-gateway"},
            {"entityId": "SERVICE-CHECKOUT", "name": "checkout-service"},
        ],
    },
}


# Recent log records per entity (newest first).
_LOGS: dict[str, list[dict[str, Any]]] = {
    "SERVICE-CHECKOUT": [
        {
            "timestamp": "2026-05-28T05:42:11Z",
            "level":     "ERROR",
            "content":   "GC overhead limit exceeded; CPU at 98% for 120s",
        },
        {
            "timestamp": "2026-05-28T05:41:50Z",
            "level":     "WARN",
            "content":   "Thread pool exhausted: 200/200 active, 412 queued",
        },
    ],
    "SERVICE-PAYMENT": [
        {
            "timestamp": "2026-05-28T06:02:33Z",
            "level":     "ERROR",
            "content":   "Upstream connect error: connection refused to bank-api:8443",
        },
        {
            "timestamp": "2026-05-28T06:02:30Z",
            "level":     "ERROR",
            "content":   "HTTP 500 returned for POST /charge (142 in last 60s)",
        },
    ],
    "SERVICE-FRONTEND": [],
}


# Canned DQL aggregation results, keyed by the root-cause entityId the
# query filters on. Mirrors a Grail `summarize count()` result.
_DQL_RESULTS: dict[str, dict[str, Any]] = {
    "SERVICE-CHECKOUT": {
        "rows":     [{"interval": "2026-05-28T05:42:00Z", "count": 143}],
        "scalar":   143,
    },
    "SERVICE-PAYMENT": {
        "rows":     [{"interval": "2026-05-28T06:02:00Z", "count": 142}],
        "scalar":   142,
    },
}


# ---------------------------------------------------------------------------
# Stub responses (Dynatrace-MCP-shaped envelopes)
# ---------------------------------------------------------------------------


def stub_list_problems(status: str = "OPEN") -> list[dict[str, Any]]:
    """Mirror of the MCP `list_problems` tool: problem summaries with
    problemId, title, severityLevel, status, and impacted entity count."""
    out: list[dict[str, Any]] = []
    for pid in sorted(_PROBLEMS):
        p = _PROBLEMS[pid]
        if status and p["status"] != status:
            continue
        out.append(
            {
                "problemId":           p["problemId"],
                "title":               p["title"],
                "severityLevel":       p["severityLevel"],
                "status":              p["status"],
                "impactedEntityCount": len(p["impactedEntities"]),
            }
        )
    return out


def stub_get_problem_details(problem_id: str) -> dict[str, Any]:
    """Mirror of the MCP `get_problem_details` tool: full problem detail
    or a found=False envelope when the id is unknown."""
    p = _PROBLEMS.get(problem_id)
    if p is None:
        return {"problemId": problem_id, "found": False}
    out: dict[str, Any] = {}
    for k, v in p.items():
        if isinstance(v, dict):
            out[k] = dict(v)
        elif isinstance(v, list):
            out[k] = [dict(e) for e in v]
        else:
            out[k] = v
    out["found"] = True
    return out


def stub_find_entity(name_or_id: str) -> dict[str, Any]:
    """Mirror of the MCP `find_entity` tool: resolve an entity by its
    entityId or its displayName."""
    if name_or_id in _ENTITIES:
        out = dict(_ENTITIES[name_or_id])
        out["found"] = True
        return out
    for ent in _ENTITIES.values():
        if ent["displayName"] == name_or_id:
            out = dict(ent)
            out["found"] = True
            return out
    return {"query": name_or_id, "found": False}


def stub_get_logs_for_entity(entity_id: str) -> dict[str, Any]:
    """Mirror of the MCP `get_logs_for_entity` tool."""
    if entity_id not in _ENTITIES:
        return {"entityId": entity_id, "found": False, "logs": []}
    return {
        "entityId": entity_id,
        "found":    True,
        "logs":     [dict(rec) for rec in _LOGS.get(entity_id, [])],
    }


def stub_execute_dql(query: str) -> dict[str, Any]:
    """Mirror of the MCP `execute_dql` tool: run a DQL query and return
    rows. The stub keys its canned result off the entityId the query
    filters on, so the confirming aggregation is deterministic."""
    for entity_id, result in _DQL_RESULTS.items():
        if entity_id in query:
            return {
                "query":     query,
                "executed":  True,
                "rows":      [dict(r) for r in result["rows"]],
                "scalar":    result["scalar"],
            }
    return {"query": query, "executed": True, "rows": [], "scalar": 0}
