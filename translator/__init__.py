"""Translator: converts raw syslog / IDS alerts into the 5-dimensional
state vector consumed by the decision engine.

The translation is performed by an LLM (default: Qwen3.5-35B-A3B served on
the campus OpenAI-compatible gateway aigw.dlut.edu.cn). A deterministic
regex-based fallback is also provided for offline / smoke-test runs.
"""

__version__ = "0.1.0"