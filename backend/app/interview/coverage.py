"""Coverage accounting and the completion gate.

THIS is where the hard requirements live. The model may suggest finishing;
only the code here can allow it.

    substantiveQuestionCount >= MIN_SUBSTANTIVE_QUESTIONS  (default 8)
    distinct curriculum days  >= MIN_CURRICULUM_DAYS       (default 4)

Greetings, clarifications-of-a-clarification and closing statements are never
counted - only questions that genuinely test technical understanding, which
is exactly what `record_question` is called with.
"""

from __future__ import annotations

from ..config import get_settings
from ..curriculum.loader import CurriculumIndex
from ..models.interview import InterviewState, QuestionType


def record_question(
    state: InterviewState,
    *,
    question: str,
    day: int,
    concept_key: str,
    question_type: QuestionType,
    substantive: bool = True,
) -> None:
    """Append an interviewer turn and update all coverage counters."""
    from ..models.interview import InterviewTurn

    state.transcript.append(
        InterviewTurn(
            index=len(state.transcript),
            role="interviewer",
            content=question,
            day=day if substantive else None,
            questionType=question_type if substantive else None,
            substantive=substantive,
        )
    )

    if not substantive:
        return

    state.substantiveQuestionCount += 1
    state.currentDay = day
    state.lastQuestionType = question_type

    if day not in state.coveredDays:
        state.coveredDays.append(day)
    if concept_key and concept_key not in state.askedConcepts:
        state.askedConcepts.append(concept_key)

    state.recentQuestionIntents.append(question_type.value)
    state.recentQuestionIntents = state.recentQuestionIntents[-6:]


def record_answer(state: InterviewState, answer: str) -> None:
    from ..models.interview import InterviewTurn

    state.transcript.append(
        InterviewTurn(
            index=len(state.transcript),
            role="candidate",
            content=answer,
            day=state.currentDay,
        )
    )


def minimums_met(state: InterviewState) -> bool:
    """The completion gate. Nothing else may authorise `done: true`."""
    settings = get_settings()
    return (
        state.substantiveQuestionCount >= settings.min_substantive_questions
        and state.distinctDaysCovered >= settings.min_curriculum_days
    )


def days_still_needed(state: InterviewState) -> int:
    settings = get_settings()
    return max(0, settings.min_curriculum_days - state.distinctDaysCovered)


def questions_still_needed(state: InterviewState) -> int:
    settings = get_settings()
    return max(0, settings.min_substantive_questions - state.substantiveQuestionCount)


def at_question_cap(state: InterviewState) -> bool:
    return state.substantiveQuestionCount >= get_settings().max_questions


def must_broaden(state: InterviewState) -> bool:
    """True when remaining questions are only just enough to hit day coverage.

    Prevents the interview from happily probing one topic and then discovering
    it can no longer reach four distinct days.
    """
    return days_still_needed(state) >= questions_still_needed(state) > 0


def next_uncovered_day(state: InterviewState, index: CurriculumIndex) -> int | None:
    """Next planned day not yet covered, else any eligible uncovered day."""
    covered = set(state.coveredDays)

    for target in state.plan:
        if target.day not in covered:
            return target.day

    from .planner import eligible_days, score_day

    settings = get_settings()
    pool = eligible_days(
        state.candidateProfile, index, minimum=settings.min_curriculum_days + 2
    )
    remaining = [d for d in pool if d not in covered]
    if not remaining:
        return None
    return max(remaining, key=lambda d: score_day(d, state.candidateProfile, index))


def cross_topic_partner(state: InterviewState, day: int) -> int | None:
    """A different already-covered day, for a cross-topic question."""
    others = [d for d in state.coveredDays if d != day]
    return others[0] if others else None
