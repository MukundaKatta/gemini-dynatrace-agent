"""Standard-library ``unittest`` suite for gemini-dynatrace-agent.

These tests use only the Python standard library (no pytest, no
google-adk), so they run on a bare interpreter with::

    python -m unittest discover -s tests

They exercise the real code paths: the five tools (``tools.py`` over the
fixtures in ``stubs.py``) and the deterministic runner (``runner.py``)
that renders the 5-section ROOT CAUSE / EVIDENCE / IMPACT / DQL /
NEXT STEP report. The verbatim-citation contract -- every problem id,
title, severityLevel, entity name, log line, timestamp, and DQL query is
byte-for-byte from a tool result -- is asserted directly here.

The existing pytest suite (test_tools.py, test_agent.py) covers the same
ground for CI; this module keeps a zero-dependency safety net green.
"""

import os
import unittest

# Force stub mode before importing the package so the tools resolve to the
# deterministic fixtures regardless of the ambient environment.
os.environ.setdefault("GEMINI_DYNATRACE_STUB", "1")

from gemini_dynatrace_agent import runner, tools  # noqa: E402
from gemini_dynatrace_agent.runner import (  # noqa: E402
    AgentResponse,
    _build_dql,
    _extract_problem_id,
    _join,
    _severity_rank,
    ask,
)


class ToolsTest(unittest.TestCase):
    """The five read-only tools return Dynatrace-MCP-shaped envelopes."""

    def test_list_problems_returns_two_open_sorted(self):
        payload = tools.list_problems()
        ids = [p["problemId"] for p in payload["problems"]]
        self.assertEqual(ids, ["P-2401", "P-2402"])
        for p in payload["problems"]:
            self.assertEqual(p["status"], "OPEN")
            self.assertGreaterEqual(
                set(p.keys()),
                {"problemId", "title", "severityLevel", "status"},
            )

    def test_list_problems_filter_excludes_non_matching_status(self):
        # No problem is CLOSED in the fixtures, so a CLOSED filter is empty.
        self.assertEqual(tools.list_problems("CLOSED")["problems"], [])

    def test_get_problem_details_known(self):
        p = tools.get_problem_details("P-2401")
        self.assertTrue(p["found"])
        self.assertEqual(p["title"], "High CPU saturation on checkout-service")
        self.assertEqual(p["severityLevel"], "RESOURCE_CONTENTION")
        self.assertEqual(p["rootCauseEntity"]["entityId"], "SERVICE-CHECKOUT")
        self.assertEqual(p["startTime"], "2026-05-28T05:40:00Z")

    def test_get_problem_details_unknown_is_not_found(self):
        p = tools.get_problem_details("P-9999")
        self.assertFalse(p["found"])
        self.assertNotIn("title", p)

    def test_get_problem_details_returns_deep_copy(self):
        # Mutating the returned detail must not corrupt the shared fixture.
        first = tools.get_problem_details("P-2401")
        first["impactedEntities"].append({"entityId": "X", "name": "junk"})
        second = tools.get_problem_details("P-2401")
        self.assertEqual(len(second["impactedEntities"]), 2)

    def test_find_entity_by_id_and_by_display_name(self):
        by_id = tools.find_entity("SERVICE-CHECKOUT")
        self.assertTrue(by_id["found"])
        self.assertEqual(by_id["displayName"], "checkout-service")
        self.assertEqual(by_id["type"], "SERVICE")

        by_name = tools.find_entity("payment-gateway")
        self.assertTrue(by_name["found"])
        self.assertEqual(by_name["entityId"], "SERVICE-PAYMENT")

    def test_find_entity_unknown(self):
        self.assertFalse(tools.find_entity("SERVICE-NOPE")["found"])

    def test_get_logs_for_entity_newest_first(self):
        res = tools.get_logs_for_entity("SERVICE-CHECKOUT")
        self.assertTrue(res["found"])
        self.assertEqual(len(res["logs"]), 2)
        self.assertEqual(res["logs"][0]["level"], "ERROR")
        self.assertEqual(
            res["logs"][0]["content"],
            "GC overhead limit exceeded; CPU at 98% for 120s",
        )
        self.assertEqual(res["logs"][0]["timestamp"], "2026-05-28T05:42:11Z")

    def test_get_logs_for_known_entity_with_no_logs(self):
        res = tools.get_logs_for_entity("SERVICE-FRONTEND")
        self.assertTrue(res["found"])
        self.assertEqual(res["logs"], [])

    def test_get_logs_for_unknown_entity(self):
        res = tools.get_logs_for_entity("SERVICE-NOPE")
        self.assertFalse(res["found"])
        self.assertEqual(res["logs"], [])

    def test_execute_dql_keys_off_entity_in_query(self):
        res = tools.execute_dql(
            'fetch logs | filter dt.entity.service == "SERVICE-CHECKOUT"'
        )
        self.assertTrue(res["executed"])
        self.assertEqual(res["scalar"], 143)
        self.assertEqual(res["rows"][0]["count"], 143)

    def test_execute_dql_unknown_entity_returns_zero(self):
        res = tools.execute_dql('filter dt.entity.service == "SERVICE-NOPE"')
        self.assertTrue(res["executed"])
        self.assertEqual(res["scalar"], 0)
        self.assertEqual(res["rows"], [])


class HelperTest(unittest.TestCase):
    """Pure helpers in runner.py behave on edge cases."""

    def test_extract_problem_id_none_when_no_id(self):
        self.assertEqual(_extract_problem_id("which problems are open?", []), (None, False))

    def test_extract_problem_id_normalizes_to_canonical_form(self):
        # "p2401", "P-2401", "P2401" all normalize to "P-2401".
        for q in ("root cause of p2401", "P-2401?", "what about P2401"):
            pid, found = _extract_problem_id(q, ["P-2401"])
            self.assertEqual(pid, "P-2401", q)
            self.assertTrue(found, q)

    def test_extract_problem_id_unknown_is_not_found(self):
        pid, found = _extract_problem_id("root cause of P-9999", ["P-2401"])
        self.assertEqual(pid, "P-9999")
        self.assertFalse(found)

    def test_severity_rank_orders_error_above_resource_contention(self):
        # Lower rank == more severe; ERROR must outrank RESOURCE_CONTENTION.
        self.assertLess(_severity_rank("ERROR"), _severity_rank("RESOURCE_CONTENTION"))

    def test_severity_rank_unknown_is_least_severe(self):
        self.assertEqual(_severity_rank("MADE_UP_LEVEL"), 99)

    def test_join_zero_one_two_and_three(self):
        self.assertEqual(_join([]), "no entities")
        self.assertEqual(_join(["a"]), "a")
        self.assertEqual(_join(["a", "b"]), "a and b")
        self.assertEqual(_join(["a", "b", "c"]), "a, b, and c")

    def test_join_drops_empty_names(self):
        self.assertEqual(_join(["", "a", ""]), "a")

    def test_build_dql_embeds_entity_id(self):
        dql = _build_dql("SERVICE-CHECKOUT")
        self.assertIn('dt.entity.service == "SERVICE-CHECKOUT"', dql)
        self.assertIn("ERROR", dql)
        self.assertTrue(dql.startswith("fetch logs"))


class RcaRenderTest(unittest.TestCase):
    """The deterministic ask() renders the verbatim 5-section report."""

    SECTIONS = ("ROOT CAUSE", "EVIDENCE", "IMPACT", "DQL", "NEXT STEP")

    def test_ask_returns_agent_response(self):
        resp = ask("root cause of P-2401?")
        self.assertIsInstance(resp, AgentResponse)
        self.assertIsNone(resp.error)

    def _assert_all_sections(self, text):
        upper = text.upper()
        for section in self.SECTIONS:
            self.assertIn(section, upper, f"missing section {section}")

    def test_rca_for_cpu_problem_quotes_evidence_verbatim(self):
        text = ask("What is the root cause of problem P-2401?").final_text or ""
        self._assert_all_sections(text)
        for needle in (
            "P-2401",
            "checkout-service",
            "SERVICE-CHECKOUT",
            "High CPU saturation on checkout-service",
            "RESOURCE_CONTENTION",
            "GC overhead limit exceeded; CPU at 98% for 120s",
            "2026-05-28T05:42:11Z",
            'fetch logs | filter dt.entity.service == "SERVICE-CHECKOUT"',
            "143",
            "web-frontend",
            "2026-05-28T05:40:00Z",
            "read-only",
        ):
            self.assertIn(needle, text, f"missing verbatim: {needle!r}")

    def test_rca_for_error_problem_does_not_leak_other_evidence(self):
        text = ask("root cause of P-2402?").final_text or ""
        self.assertIn("P-2402", text)
        self.assertIn("payment-gateway", text)
        self.assertIn("SERVICE-PAYMENT", text)
        self.assertIn(
            "Upstream connect error: connection refused to bank-api:8443", text
        )
        # The CPU problem's evidence must not bleed into P-2402.
        self.assertNotIn("GC overhead limit exceeded", text)

    def test_unknown_problem_reports_unknown_without_inventing(self):
        text = ask("what is the root cause of P-9999?").final_text or ""
        self.assertIn("UNKNOWN", text.upper())
        self.assertIn("P-9999", text)
        self.assertNotIn("GC overhead limit exceeded", text)
        self.assertNotIn("checkout-service", text)
        self.assertNotIn("SERVICE-CHECKOUT", text)

    def test_fleet_summary_names_most_severe(self):
        text = ask("which problems are open?").final_text or ""
        self._assert_all_sections(text)
        self.assertIn("P-2401", text)
        self.assertIn("P-2402", text)
        # ERROR outranks RESOURCE_CONTENTION, so P-2402 is the most severe.
        self.assertIn("The most severe is P-2402", text)

    def test_next_step_action_tracks_severity(self):
        # RESOURCE_CONTENTION -> relieve pressure (scale out / shed load).
        cpu = ask("root cause of P-2401?").final_text or ""
        self.assertIn("scale out or shed load", cpu)
        # ERROR -> restore the failing dependency.
        err = ask("root cause of P-2402?").final_text or ""
        self.assertIn("Restore the failing dependency", err)


class StubModeDefaultTest(unittest.TestCase):
    """Stub mode is the default so the offline demo needs no credentials."""

    def test_is_stub_defaults_true(self):
        self.assertTrue(tools._is_stub())

    def test_runner_module_exposes_public_ask(self):
        self.assertTrue(callable(runner.ask))


if __name__ == "__main__":
    unittest.main()
