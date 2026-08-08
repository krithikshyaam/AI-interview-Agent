"""Loads curriculum.json once and exposes a deterministic day lookup.

The curriculum is 31 structured records. A direct `dict[int, CurriculumDay]`
lookup is the correct tool here - adding embeddings or a vector store to
retrieve 31 rows would add operational complexity without solving a problem.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from ..config import get_settings
from ..logging_utils import log_event
from ..models.curriculum import Curriculum, CurriculumDay


class CurriculumIndex:
    """Day-number keyed index over the cohort curriculum."""

    def __init__(self, curriculum: Curriculum) -> None:
        self.curriculum = curriculum
        self.by_day: dict[int, CurriculumDay] = {d.day: d for d in curriculum.days}

        # modules[].days is an inclusive [start, end] range in the supplied
        # file, so expand it rather than treating it as an enumeration.
        self.module_of_day: dict[int, str] = {}
        for module in curriculum.modules:
            for day in module.day_range:
                self.module_of_day[day] = module.title

    @property
    def cohort(self) -> str:
        return self.curriculum.cohort

    @property
    def all_days(self) -> list[int]:
        return sorted(self.by_day)

    def get(self, day: int) -> CurriculumDay | None:
        return self.by_day.get(day)

    def title(self, day: int) -> str:
        entry = self.by_day.get(day)
        return entry.title if entry else f"Day {day}"

    def module_title(self, day: int) -> str:
        return self.module_of_day.get(day, "")

    def days_of_type(self, *types: str) -> list[int]:
        wanted = {t.upper() for t in types}
        return [d.day for d in self.curriculum.days if d.type.upper() in wanted]


def load_curriculum(path: Path | None = None) -> CurriculumIndex:
    settings = get_settings()
    target = path or settings.curriculum_path
    with open(target, "r", encoding="utf-8") as handle:
        raw = json.load(handle)
    index = CurriculumIndex(Curriculum.model_validate(raw))
    log_event(
        "curriculum_loaded",
        path=str(target),
        days=len(index.by_day),
        modules=len(index.curriculum.modules),
    )
    return index


@lru_cache
def get_curriculum() -> CurriculumIndex:
    return load_curriculum()
