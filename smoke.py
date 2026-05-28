"""End-to-end smoke test for gemini-dynatrace-agent in stub mode.

Runs the deterministic tool chain (list_problems -> get_problem_details
-> find_entity -> get_logs_for_entity -> execute_dql -> rendered
5-section RCA) on the canned demo problem and asserts every load-bearing
string is present.

Usage:
    GEMINI_DYNATRACE_STUB=1 .venv/bin/python smoke.py
"""

from __future__ import annotations

import os
import sys

# Stub mode by default.
os.environ.setdefault("GEMINI_DYNATRACE_STUB", "1")

from gemini_dynatrace_agent.runner import ask  # noqa: E402


QUESTION = "What is the root cause of problem P-2401?"


def main() -> int:
    print("== gemini-dynatrace-agent smoke ==")
    print(f"stub_mode={os.environ.get('GEMINI_DYNATRACE_STUB')}")
    print()
    print(f"> {QUESTION}")
    print()
    resp = ask(QUESTION, use_llm=False)
    print("--- FINAL TEXT ---")
    print(resp.final_text)
    print("--- END FINAL TEXT ---")
    print()
    text = resp.final_text or ""
    upper = text.upper()
    checks = {
        "has ROOT CAUSE section":          "ROOT CAUSE" in upper,
        "has EVIDENCE section":            "EVIDENCE" in upper,
        "has IMPACT section":              "IMPACT" in upper,
        "has DQL section":                 "DQL" in upper,
        "has NEXT STEP section":           "NEXT STEP" in upper,
        "names P-2401":                    "P-2401" in text,
        "names checkout-service":          "checkout-service" in text,
        "names SERVICE-CHECKOUT":          "SERVICE-CHECKOUT" in text,
        "quotes problem title":            "High CPU saturation on checkout-service" in text,
        "quotes severityLevel":            "RESOURCE_CONTENTION" in text,
        "quotes log line":                 "GC overhead limit exceeded; CPU at 98% for 120s" in text,
        "quotes log timestamp":            "2026-05-28T05:42:11Z" in text,
        "emits verbatim DQL":              'fetch logs | filter dt.entity.service == "SERVICE-CHECKOUT"' in text,
        "quotes DQL count 143":            "143" in text,
        "quotes startTime":                "2026-05-28T05:40:00Z" in text,
        "states read-only":                "read-only" in text,
    }
    print("--- CHECKS ---")
    for label, ok in checks.items():
        print(f"  [{'PASS' if ok else 'FAIL'}] {label}")
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
