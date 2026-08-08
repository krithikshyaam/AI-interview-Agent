"""Prompt module: final feedback.

The model only writes wording. The evidence it writes from is collected
deterministically during the interview, so feedback cannot drift into
generic advice.
"""

from __future__ import annotations

from ..curriculum.loader import get_curriculum
from ..models.interview import InterviewState

FEEDBACK_SYSTEM = """\
You write closing feedback for a technical interview.

Rules:
- Reference what the candidate actually said in THIS interview. The evidence
  list is your only source of truth. Never invent performance.
- Be specific and actionable. "Improve your RAG skills" is unacceptable;
  "you explained retrieval clearly but did not separate retrieval quality
  from generation quality" is the standard.
- Never mention scores, numbers, attempt counts, or which cohort missions
  were passed, failed or skipped.
- Address the candidate as "you". Professional, direct, not effusive.
- summary: 2-3 sentences. strengths: 2-4 items. gaps: 2-4 items.
  next: 3 items, each a concrete practice step referencing a cohort topic.
- Each list item is one sentence.
"""


def build_feedback_messages(state: InterviewState) -> list[dict[str, str]]:
    profile = state.candidateProfile

    evidence_lines = [
        f"- [{e.type}] Day {e.day} ({e.topic}): {e.evidence}" for e in state.evidence
    ] or ["- (no evidence recorded)"]

    competency = state.assessment.summary()
    competency_lines = [
        f"- {name.replace('_', ' ')}: {value}/5" for name, value in sorted(competency.items())
    ] or ["- (none recorded)"]

    covered = sorted(set(state.coveredDays))

    user = "\n".join(
        [
            "CANDIDATE",
            f"{profile.name} - {profile.jobRole}, {profile.yearsExperience} years experience",
            "",
            "CURRICULUM DAYS COVERED IN THIS INTERVIEW",
            ", ".join(f"Day {d} ({t})" for d, t in zip(covered, _titles(covered)))
            or "(none)",
            "",
            f"SUBSTANTIVE QUESTIONS ASKED: {state.substantiveQuestionCount}",
            "",
            "EVIDENCE COLLECTED DURING THE INTERVIEW",
            *evidence_lines,
            "",
            "INTERNAL COMPETENCY MEANS (context only - never quote these numbers)",
            *competency_lines,
            "",
            "UNRESOLVED CLAIMS",
            *([f"- {c.claim}" for c in state.claims] or ["- (none)"]),
            "",
            "TASK",
            "Write the final feedback using only the evidence above.",
        ]
    )

    return [
        {"role": "system", "content": FEEDBACK_SYSTEM},
        {"role": "user", "content": user},
    ]


def _titles(days: list[int]) -> list[str]:
    """Curriculum is authoritative for titles; mission labels drift from it."""
    index = get_curriculum()
    return [index.title(d) for d in days]
