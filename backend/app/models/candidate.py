"""Candidate schema - deliberately permissive.

The supplied candidate objects are not uniform: a mission may carry
`passed`+`attempts`, or `skipped` with no `attempts` at all, and mission
titles drift from the curriculum titles. We accept whatever arrives and
normalise later in `candidates/profiler.py`.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class Member(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str = "UNKNOWN"
    name: str = "Candidate"
    jobRole: str = ""
    yearsExperience: int = 0
    education: str = ""
    status: str = ""


class Mission(BaseModel):
    model_config = ConfigDict(extra="allow")

    day: int
    # Mission titles are advisory only - the curriculum day number is the
    # authoritative join key.
    title: str | None = None
    passed: bool | None = None
    skipped: bool | None = None
    attempts: int | None = None


class Signals(BaseModel):
    model_config = ConfigDict(extra="allow")

    commitDays: int | None = None
    missionsCompleted: int | None = None
    missionsFirstTry: int | None = None


class Candidate(BaseModel):
    model_config = ConfigDict(extra="allow")

    member: Member = Field(default_factory=Member)
    missions: list[Mission] = Field(default_factory=list)
    signals: Signals = Field(default_factory=Signals)
