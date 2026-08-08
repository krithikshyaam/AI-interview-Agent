"""Question generation.

The LLM writes the wording; the state machine decides the day, the action and
the depth. If the model is unavailable or returns garbage we fall back to a
question SYNTHESISED FROM THE CURRICULUM OBJECTIVES for that day - so the
interview stays grounded and keeps moving instead of dying mid-demo.

The fallback is a template over live curriculum data, not a canned question
list: change curriculum.json and the fallback questions change with it.
"""

from __future__ import annotations

from ..candidates.roles import get_archetype
from ..llm.provider import LLMError, LLMProvider
from ..logging_utils import log_event
from ..models.curriculum import CurriculumDay
from ..models.interview import (
    Difficulty,
    GeneratedQuestion,
    InterviewAction,
    InterviewState,
    QuestionType,
)
from ..prompts.interviewer import build_question_messages

# ---------------------------------------------------------------------------
# Deterministic fallback
# ---------------------------------------------------------------------------

# Two variants per depth: one for days the candidate completed ("you built"),
# one for days they did not (concept only - we never imply they built it).
_CORE_BY_DEPTH = {
    Difficulty.FOUNDATION: (
        "One goal of {title} was to {objective}. How does that actually work, "
        "and why does the system need it?"
    ),
    Difficulty.INTERMEDIATE: (
        "In {title} you worked with {tools}. Walk me through how you would "
        "{objective}, and what you had to decide along the way."
    ),
    Difficulty.ADVANCED: (
        "Suppose you had to {objective} for a system under real production "
        "traffic. What would break first, and how would you detect it?"
    ),
}

_CORE_NOT_COMPLETED = {
    Difficulty.FOUNDATION: (
        "Thinking about {title}: what does it mean to {objective}, and why "
        "would a system like yours need that?"
    ),
    Difficulty.INTERMEDIATE: (
        "{title} is usually approached with {tools}. If you had to "
        "{objective}, how would you go about it?"
    ),
    Difficulty.ADVANCED: (
        "If your system had to {objective} under real production traffic, "
        "what would you put in place, and what would break first?"
    ),
}

_ACTION_FRAME = {
    InterviewAction.SWITCH_TOPIC: "Let's move on to {title}. {core}",
    InterviewAction.PROBE_DEEPER: "Let's stay with {title} for a moment. {core}",
    InterviewAction.CLARIFY: "Let me narrow that down. {core}",
    InterviewAction.CHALLENGE_ASSUMPTION: (
        "I want to push on that a little. {core}"
    ),
    InterviewAction.ASK_SCENARIO: "Here's a scenario for you. {core}",
    InterviewAction.REVISIT_EARLIER_CLAIM: (
        'Earlier you said: "{claim}". Let me come back to that. {core}'
    ),
}

_TYPE_BY_ACTION = {
    InterviewAction.SWITCH_TOPIC: QuestionType.CONCEPTUAL,
    InterviewAction.PROBE_DEEPER: QuestionType.IMPLEMENTATION,
    InterviewAction.CLARIFY: QuestionType.CONCEPTUAL,
    InterviewAction.CHALLENGE_ASSUMPTION: QuestionType.TRADE_OFF,
    InterviewAction.ASK_SCENARIO: QuestionType.SCENARIO,
    InterviewAction.REVISIT_EARLIER_CLAIM: QuestionType.DEBUGGING,
}


def _lower_first(text: str) -> str:
    return text[0].lower() + text[1:] if text else text


def candidate_completed(state: InterviewState, day: int) -> bool:
    """True only for days the candidate actually passed.

    Failed and skipped days, and days pulled in for breadth, are asked about
    conceptually - we never imply the candidate built something they didn't.
    """
    profile = state.candidateProfile
    return day in set(profile.strongDays) | set(profile.completedDays) | set(profile.probeDays)


def fallback_question(
    *,
    state: InterviewState,
    day: CurriculumDay,
    action: InterviewAction,
    difficulty: Difficulty,
    claim: str | None,
    is_opening: bool,
) -> GeneratedQuestion:
    """Curriculum-grounded question built without any model call."""
    used = sum(1 for c in state.askedConcepts if c.startswith(f"day{day.day}-"))
    objectives = day.objectives or [f"explain what Day {day.day} covered"]
    objective = _lower_first(objectives[used % len(objectives)].rstrip("."))
    tools = ", ".join(day.tools[:3]) or "the tools from that day"

    template = (
        _CORE_BY_DEPTH if candidate_completed(state, day.day) else _CORE_NOT_COMPLETED
    )
    core = template[difficulty].format(
        title=day.title, objective=objective, tools=tools
    )
    frame = _ACTION_FRAME.get(action, "{core}")
    text = frame.format(title=day.title, core=core, claim=(claim or "")[:160])

    if is_opening:
        text = (
            f"Welcome, {state.candidateProfile.name}. I'd like to talk through a few "
            f"of the systems you built during the cohort. {text}"
        )

    return GeneratedQuestion(
        question=text,
        conceptKey=f"day{day.day}-obj{used % len(objectives)}",
        questionType=_TYPE_BY_ACTION.get(action, QuestionType.CONCEPTUAL),
    )


# ---------------------------------------------------------------------------
# LLM-backed generation
# ---------------------------------------------------------------------------

def generate_question(
    *,
    state: InterviewState,
    day: CurriculumDay,
    action: InterviewAction,
    difficulty: Difficulty,
    provider: LLMProvider,
    claim: str | None = None,
    cross_topic_day: CurriculumDay | None = None,
    is_opening: bool = False,
) -> GeneratedQuestion:
    archetype = get_archetype(state.candidateProfile.roleArchetype)

    if provider.available:
        try:
            messages = build_question_messages(
                state=state,
                day=day,
                action=action,
                difficulty=difficulty,
                role_framing=archetype.framing,
                claim_to_revisit=claim,
                cross_topic_day=cross_topic_day,
                is_opening=is_opening,
                candidate_completed_day=candidate_completed(state, day.day),
            )
            result = provider.generate_structured(
                messages, GeneratedQuestion, temperature=0.75, max_tokens=400
            )
            if result.question.strip():
                if not result.conceptKey:
                    result.conceptKey = f"day{day.day}-{action.value.lower()}"
                log_event(
                    "question_generated",
                    sessionId=state.sessionId,
                    curriculumDay=day.day,
                    action=action.value,
                    difficulty=difficulty.value,
                    questionType=result.questionType.value,
                    source="llm",
                )
                return result
        except LLMError as exc:
            log_event(
                "llm_error",
                sessionId=state.sessionId,
                stage="question_generation",
                curriculumDay=day.day,
                error=str(exc)[:200],
            )

    question = fallback_question(
        state=state,
        day=day,
        action=action,
        difficulty=difficulty,
        claim=claim,
        is_opening=is_opening,
    )
    log_event(
        "question_generated",
        sessionId=state.sessionId,
        curriculumDay=day.day,
        action=action.value,
        difficulty=difficulty.value,
        questionType=question.questionType.value,
        source="fallback",
    )
    return question
