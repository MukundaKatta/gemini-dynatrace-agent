"""Pytest config: force stub mode for every test."""

import os

os.environ.setdefault("GEMINI_DYNATRACE_STUB", "1")
