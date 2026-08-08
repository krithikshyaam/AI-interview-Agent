"""Maps a candidate mission onto its authoritative curriculum day.

Mission titles in candidates.json drift from the curriculum titles - e.g.
mission Day 21 is "LangChain Agents" while the curriculum calls Day 21
"Agentic Frameworks: LangChain Agents & Tool Use". The day NUMBER is
therefore the only reliable join key, and the curriculum record is the
authoritative source of title / type / tools / objectives.
"""

from __future__ import annotations

from ..models.candidate import Mission
from ..models.curriculum import CurriculumDay
from .loader import CurriculumIndex


def map_mission(mission: Mission, index: CurriculumIndex) -> CurriculumDay | None:
    """Resolve a mission to its curriculum day, or None if out of range."""
    return index.get(mission.day)


def resolved_title(mission: Mission, index: CurriculumIndex) -> str:
    """Curriculum title wins; fall back to the mission's own label."""
    entry = index.get(mission.day)
    if entry:
        return entry.title
    return mission.title or f"Day {mission.day}"


def objectives_for(day: int, index: CurriculumIndex) -> list[str]:
    entry = index.get(day)
    return list(entry.objectives) if entry else []


def tools_for(day: int, index: CurriculumIndex) -> list[str]:
    entry = index.get(day)
    return list(entry.tools) if entry else []
