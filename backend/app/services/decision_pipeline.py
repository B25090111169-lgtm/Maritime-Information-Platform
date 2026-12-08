"""Public facade over the single-shot decision pipeline.

The agent loop reuses Stage 1 (extraction), Stage 4 (prompt + model call) and
Stage 5 (validation / degradation) verbatim: it only decides *which* candidates
go in. Wrapping the private entry points here keeps ``decision_assistant.py``
untouched, so the existing guardrail tests keep covering the exact code the
agent runs.

Wrapper functions are used instead of ``name = _name`` aliases for callables:
an alias binds at import time, while a wrapper resolves the current
implementation on every call. Exception classes are re-exported directly
because ``except`` clauses need the identical class object.
"""

from __future__ import annotations

from typing import Any

from .decision_assistant import (
    _build_deterministic_single_or_checklist,
    _CitationValidationError,
    _InvalidModelOutputError,
    _LLMDecisionOutput,
    _parse_llm_output,
    _run_needs_clarification_single,
    _run_realtime_boundary,
    _validate_and_backfill_single_or_checklist,
)

#: Stage 5 schema/JSON/HTML rejection.
InvalidModelOutputError = _InvalidModelOutputError
#: Stage 5 citation ownership / compliance rejection.
CitationValidationError = _CitationValidationError

__all__ = [
    "CitationValidationError",
    "InvalidModelOutputError",
    "degrade_single_or_checklist",
    "needs_clarification",
    "parse_llm_output",
    "realtime_boundary",
    "validate_single_or_checklist",
]


def parse_llm_output(
    raw_output: str, *, mode: str, target_countries: list[str]
) -> _LLMDecisionOutput:
    return _parse_llm_output(raw_output, mode=mode, target_countries=target_countries)


def validate_single_or_checklist(**kwargs: Any) -> Any:
    return _validate_and_backfill_single_or_checklist(**kwargs)


def degrade_single_or_checklist(**kwargs: Any) -> Any:
    return _build_deterministic_single_or_checklist(**kwargs)


def needs_clarification(extraction: Any, request_id: str) -> Any:
    return _run_needs_clarification_single(extraction, request_id)


def realtime_boundary(extraction: Any, request_id: str) -> Any:
    return _run_realtime_boundary(extraction, request_id)
