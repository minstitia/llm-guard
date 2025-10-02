from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class Message(BaseModel):
    role: Literal["user", "assistant", "system"]
    content: str


class ChatRequest(BaseModel):
    conversation: list[Message] = Field(..., min_items=1)


class ChatResponse(BaseModel):
    reply: str
    usage: dict[str, int] | None = None
    issues: list[dict[str, str]] | None = None


class BlockedResponse(BaseModel):
    type: Literal["input_blocked", "output_blocked"]
    issues: list[dict[str, str]]
