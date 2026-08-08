"""Public HTTP contract.

This file is the single source of truth for what `POST /api/interview`
accepts and returns. It follows technical-spec.md exactly:

  start        -> {"sessionId": "...", "candidate": {...}}
  conversation -> {"sessionId": "...", "message": "..."}
  response     -> {"reply": str, "done": bool, "feedback"?: {...}}

`feedback` uses exactly summary / strengths / gaps / next.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from .candidate import Candidate


class InterviewRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    sessionId: str = Field(min_length=1, max_length=200)
    candidate: Candidate | None = None
    message: str | None = None


class Feedback(BaseModel):
    """The exact public feedback schema required by the spec."""

    model_config = ConfigDict(extra="forbid")

    summary: str
    strengths: list[str] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)
    next: list[str] = Field(default_factory=list)


class InterviewResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reply: str
    done: bool
    feedback: Feedback | None = None

    def to_payload(self) -> dict:
        """Serialise, omitting `feedback` entirely while the interview runs."""
        data: dict = {"reply": self.reply, "done": self.done}
        if self.feedback is not None:
            data["feedback"] = self.feedback.model_dump()
        return data
