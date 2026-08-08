"""Structured-output schemas the LLM is asked to fill.

Question and evaluation schemas live in `models/interview.py` because the
state machine consumes them directly; this module holds the ones that exist
purely as a model contract.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from ..models.interview import AnswerEvaluation, GeneratedQuestion  # re-export

__all__ = ["AnswerEvaluation", "GeneratedQuestion", "FeedbackDraft"]


class FeedbackDraft(BaseModel):
    """Internal draft of the final feedback.

    Deliberately mirrors the public schema field-for-field so the transform in
    `interview/feedback.py` stays trivial and auditable.
    """

    model_config = ConfigDict(extra="ignore")

    summary: str = ""
    strengths: list[str] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)
    next: list[str] = Field(default_factory=list)
