"""gemini-dynatrace-agent: ADK Gemini 2.5 Flash agent that performs
incident root-cause analysis on Dynatrace problems. It reads the open
problems, the problem's root-cause entity, that entity's recent logs,
and a confirming DQL aggregation, then reports ROOT CAUSE / EVIDENCE /
IMPACT / DQL / NEXT STEP with byte-for-byte verbatim evidence (problem
ids, entity names, log lines, timestamps, DQL queries)."""

__version__ = "0.1.0"
