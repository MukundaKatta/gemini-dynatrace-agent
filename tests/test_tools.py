"""Unit tests for the five agent tools, asserting Dynatrace-MCP-shaped fields.

Stub mode is forced by conftest.py so these run with zero Dynatrace setup.
"""

from gemini_dynatrace_agent.tools import (
    execute_dql,
    find_entity,
    get_logs_for_entity,
    get_problem_details,
    list_problems,
)


# ---------------------------------------------------------------------------
# Tool 1: list_problems
# ---------------------------------------------------------------------------


def test_list_problems_returns_two_open_problems():
    payload = list_problems()
    ids = [p["problemId"] for p in payload["problems"]]
    assert ids == ["P-2401", "P-2402"]
    for p in payload["problems"]:
        assert p["status"] == "OPEN"
        assert set(p.keys()) >= {"problemId", "title", "severityLevel", "status"}


# ---------------------------------------------------------------------------
# Tool 2: get_problem_details
# ---------------------------------------------------------------------------


def test_get_problem_details_2401_cpu_saturation():
    p = get_problem_details("P-2401")
    assert p["found"] is True
    assert p["title"] == "High CPU saturation on checkout-service"
    assert p["severityLevel"] == "RESOURCE_CONTENTION"
    assert p["status"] == "OPEN"
    assert p["rootCauseEntity"]["entityId"] == "SERVICE-CHECKOUT"
    assert p["startTime"] == "2026-05-28T05:40:00Z"


def test_get_problem_details_2402_error_spike():
    p = get_problem_details("P-2402")
    assert p["found"] is True
    assert p["severityLevel"] == "ERROR"
    assert p["rootCauseEntity"]["entityId"] == "SERVICE-PAYMENT"


def test_get_problem_details_missing_returns_not_found():
    p = get_problem_details("P-9999")
    assert p["found"] is False
    assert "title" not in p


# ---------------------------------------------------------------------------
# Tool 3: find_entity
# ---------------------------------------------------------------------------


def test_find_entity_by_id():
    e = find_entity("SERVICE-CHECKOUT")
    assert e["found"] is True
    assert e["displayName"] == "checkout-service"
    assert e["type"] == "SERVICE"


def test_find_entity_by_display_name():
    e = find_entity("payment-gateway")
    assert e["found"] is True
    assert e["entityId"] == "SERVICE-PAYMENT"


def test_find_entity_missing_returns_not_found():
    e = find_entity("SERVICE-NOPE")
    assert e["found"] is False


# ---------------------------------------------------------------------------
# Tool 4: get_logs_for_entity
# ---------------------------------------------------------------------------


def test_get_logs_for_entity_checkout_newest_first():
    res = get_logs_for_entity("SERVICE-CHECKOUT")
    assert res["found"] is True
    logs = res["logs"]
    assert len(logs) == 2
    assert logs[0]["level"] == "ERROR"
    assert logs[0]["content"] == "GC overhead limit exceeded; CPU at 98% for 120s"
    assert logs[0]["timestamp"] == "2026-05-28T05:42:11Z"


def test_get_logs_for_entity_with_no_logs_is_found_but_empty():
    res = get_logs_for_entity("SERVICE-FRONTEND")
    assert res["found"] is True
    assert res["logs"] == []


def test_get_logs_for_entity_missing_returns_not_found():
    res = get_logs_for_entity("SERVICE-NOPE")
    assert res["found"] is False
    assert res["logs"] == []


# ---------------------------------------------------------------------------
# Tool 5: execute_dql
# ---------------------------------------------------------------------------


def test_execute_dql_for_checkout_returns_canned_count():
    res = execute_dql('fetch logs | filter dt.entity.service == "SERVICE-CHECKOUT"')
    assert res["executed"] is True
    assert res["scalar"] == 143
    assert res["rows"][0]["count"] == 143


def test_execute_dql_unknown_query_returns_empty():
    res = execute_dql("fetch logs | filter dt.entity.service == \"SERVICE-NOPE\"")
    assert res["executed"] is True
    assert res["scalar"] == 0
    assert res["rows"] == []


# ---------------------------------------------------------------------------
# Cross-tool consistency
# ---------------------------------------------------------------------------


def test_root_cause_entity_resolves_to_checkout_service():
    """The rootCauseEntity of P-2401 must resolve via find_entity to the
    same checkout-service the agent quotes."""
    p = get_problem_details("P-2401")
    entity_id = p["rootCauseEntity"]["entityId"]
    e = find_entity(entity_id)
    assert e["found"] is True
    assert e["displayName"] == "checkout-service"
