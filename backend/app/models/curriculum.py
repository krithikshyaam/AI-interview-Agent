"""Curriculum schema - mirrors the supplied curriculum.json exactly."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class CurriculumDay(BaseModel):
    model_config = ConfigDict(extra="allow")

    day: int
    title: str
    type: str = "BUILD"
    tools: list[str] = Field(default_factory=list)
    objectives: list[str] = Field(default_factory=list)


class CurriculumModule(BaseModel):
    model_config = ConfigDict(extra="allow")

    n: int
    title: str
    # NOTE: in the supplied file this is an inclusive [start, end] RANGE,
    # not an enumeration of every day in the module.
    days: list[int] = Field(default_factory=list)

    @property
    def day_range(self) -> range:
        if not self.days:
            return range(0)
        start = self.days[0]
        end = self.days[-1]
        return range(start, end + 1)


class Curriculum(BaseModel):
    model_config = ConfigDict(extra="allow")

    cohort: str = ""
    modules: list[CurriculumModule] = Field(default_factory=list)
    days: list[CurriculumDay] = Field(default_factory=list)
