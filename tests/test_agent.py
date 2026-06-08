"""Smoke tests for agent build + end-to-end deterministic RCA.

The ADK-construction test is skipped when google-adk is not installed so
the core verbatim-contract tests stay green in a minimal venv. CI
installs the full deps and exercises the ADK path.
"""

try:
    import pytest
except ImportError:  # pragma: no cover - keeps `unittest discover` importable
    # The stdlib-only test path (python -m unittest discover -s tests) runs
    # without pytest installed. Provide a tiny shim so importing this module
    # never fails; pytest itself still drives these functions when present.
    class _PytestShim:
        class mark:  # noqa: N801 - mirror the pytest.mark namespace
            @staticmethod
            def skipif(condition, reason=""):
                def _decorator(func):
                    return func

                return _decorator

    pytest = _PytestShim()  # type: ignore[assignment]

from gemini_dynatrace_agent.agent import build_agent, _ADK_AVAILABLE
from gemini_dynatrace_agent.runner import ask


adk_required = pytest.mark.skipif(
    not _ADK_AVAILABLE, reason="google-adk not installed"
)


@adk_required
def test_agent_constructs_with_five_tools():
    agent = build_agent()
    assert agent is not None
    assert agent.name == "gemini_dynatrace_agent"
    tools = list(getattr(agent, "tools", []) or [])
    # Five FunctionTool wrappers in stub mode.
    assert len(tools) == 5


def test_rca_quotes_verbatim_evidence():
    """The killer test: analyzing P-2401 must name checkout-service as the
    root cause and quote the title, the log line, the timestamp, the DQL
    query, and the confirming count byte-for-byte."""
    resp = ask("What is the root cause of problem P-2401?")
    text = resp.final_text or ""
    upper = text.upper()
    for section in ("ROOT CAUSE", "EVIDENCE", "IMPACT", "DQL", "NEXT STEP"):
        assert section in upper, f"missing section: {section}"
    assert "P-2401" in text
    assert "checkout-service" in text
    assert "SERVICE-CHECKOUT" in text
    assert "High CPU saturation on checkout-service" in text
    assert "RESOURCE_CONTENTION" in text
    # Verbatim log evidence + timestamp.
    assert "GC overhead limit exceeded; CPU at 98% for 120s" in text
    assert "2026-05-28T05:42:11Z" in text
    # Verbatim DQL + confirming count.
    assert 'fetch logs | filter dt.entity.service == "SERVICE-CHECKOUT"' in text
    assert "143" in text
    # Impact + start time.
    assert "web-frontend" in text
    assert "2026-05-28T05:40:00Z" in text
    # Read-only discipline.
    assert "read-only" in text


def test_rca_for_error_spike_problem():
    resp = ask("root cause of P-2402?")
    text = resp.final_text or ""
    assert "P-2402" in text
    assert "payment-gateway" in text
    assert "SERVICE-PAYMENT" in text
    assert "Upstream connect error: connection refused to bank-api:8443" in text
    assert "ERROR" in text
    # Must not drag in the CPU problem's evidence.
    assert "GC overhead limit exceeded" not in text


def test_no_hallucination_for_unknown_problem():
    """Negative test: a problem that does not exist must not get a root
    cause or invented evidence."""
    resp = ask("what is the root cause of P-9999?")
    text = resp.final_text or ""
    assert "UNKNOWN" in text.upper()
    assert "P-9999" in text
    # Must not invent the canned evidence.
    assert "GC overhead limit exceeded" not in text
    assert "checkout-service" not in text
    assert "SERVICE-CHECKOUT" not in text


def test_fleet_summary_names_most_severe():
    resp = ask("which problems are open?")
    text = resp.final_text or ""
    upper = text.upper()
    for section in ("ROOT CAUSE", "EVIDENCE", "IMPACT", "DQL", "NEXT STEP"):
        assert section in upper
    assert "P-2401" in text
    assert "P-2402" in text
    # ERROR outranks RESOURCE_CONTENTION, so P-2402 is the most severe.
    assert "The most severe is P-2402" in text
