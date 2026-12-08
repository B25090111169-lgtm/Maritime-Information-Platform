"""Conversational decision agent: it only replaces Stage 2 (candidate selection).

The agent decides *which* knowledge-base entries enter the ledger through
bounded tool calls; the answer itself is still produced by the single-shot
pipeline (``decision_pipeline``), so every guardrail — banned phrasing,
grounded amounts, citation ownership, degradation — keeps applying unchanged.
"""

from __future__ import annotations
