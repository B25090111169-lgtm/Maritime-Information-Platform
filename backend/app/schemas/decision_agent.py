"""Pydantic schemas for the conversational decision agent endpoint.

``data`` deliberately reuses ``DecisionAssistantData``: the agent changes how
candidates are chosen, not what an answer looks like, so every existing result
component keeps rendering it unchanged.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .decision_assistant import DecisionAssistantData, DecisionConditionsInput

#: Compare mode needs paired two-country candidates and is out of scope for v1.
AgentMode = Literal["single", "checklist"]
AgentTurnStatus = Literal["answered", "needs_input", "insufficient_evidence", "refused"]

_MAX_STATE_CHARS = 8192


class DecisionAgentRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    message: str
    state: str | None = None
    mode: AgentMode = "single"
    conditions: DecisionConditionsInput = Field(default_factory=DecisionConditionsInput)

    @field_validator("message", mode="before")
    @classmethod
    def _validate_message(cls, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("消息必须为字符串")
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("消息不能为空")
        return cleaned

    @field_validator("state", mode="before")
    @classmethod
    def _validate_state(cls, value: object) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("state 必须为字符串")
        cleaned = value.strip()
        if not cleaned:
            return None
        if len(cleaned) > _MAX_STATE_CHARS:
            raise ValueError("state 过长")
        return cleaned

    @field_validator("conditions", mode="before")
    @classmethod
    def _coerce_none_conditions(cls, value: object) -> object:
        return {} if value is None else value


class AgentStep(BaseModel):
    """One planner decision, surfaced to the user as a retrieval trace."""

    index: int
    tool: str
    added: int = 0
    total: int = 0
    note: str | None = None


class DecisionAgentTurn(BaseModel):
    status: AgentTurnStatus
    state: str | None = None
    steps: list[AgentStep] = Field(default_factory=list)
    data: DecisionAssistantData


DecisionAgentResponse = DecisionAgentTurn
