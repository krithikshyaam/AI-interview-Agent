"""Prompt module: question generation.

One responsibility only - turn (curriculum day + action + difficulty +
conversation context) into a single spoken interviewer question.

Every prompt emits a machine-readable `FOCUS: Day N | Title` line. The mock
provider keys off it, and it makes logs easy to audit.
"""

from __future__ import annotations

from ..models.curriculum import CurriculumDay
from ..models.interview import (
    Difficulty,
    InterviewAction,
    InterviewState,
)

STYLE_RULES = """\
You are a senior engineer conducting a technical interview for graduates of a
31-day enterprise AI engineering cohort. You are curious, concise and
professional.

Hard rules:
- Ask exactly ONE question. Never bundle two questions together.
- Never say "Correct!", never praise, never grade, never reveal any score.
- Never mention how many attempts a mission took, or that a mission was
  passed, failed or skipped. That data is private planning context only.
- Never claim the candidate built or completed something unless the context
  below says they did. Do not invent project details.
- Do not lecture. At most one short sentence of framing before the question.
- Sound like conversation, not a quiz. Vary your transitions naturally.
- Output only the interviewer's spoken words. No labels, no markdown.
"""

ACTION_GUIDANCE = {
    InterviewAction.PROBE_DEEPER: (
        "The candidate showed real understanding. Go one layer deeper on the SAME "
        "topic - metadata, chunking, reranking, measurement, edge cases - building "
        "directly on something specific they just said."
    ),
    InterviewAction.CLARIFY: (
        "The answer was vague or thin. Ask a NARROWER, more concrete technical "
        "question on the same topic that they can answer directly. Do not give "
        "them the answer, and do not make them repeat themselves."
    ),
    InterviewAction.CHALLENGE_ASSUMPTION: (
        "The candidate stated something over-general or questionable. Politely "
        "push back with a counter-case and ask them to reason about it."
    ),
    InterviewAction.ASK_SCENARIO: (
        "Move from concept to real engineering. Pose a concrete production "
        "scenario on this topic and ask what they would do."
    ),
    InterviewAction.SWITCH_TOPIC: (
        "This topic is sufficiently assessed. Transition naturally to the new "
        "curriculum topic below and open it with a substantive question."
    ),
    InterviewAction.REVISIT_EARLIER_CLAIM: (
        "Return to a claim the candidate made EARLIER in this interview (quoted "
        "below). Reference it explicitly, then test it against a harder case."
    ),
}

DEPTH_GUIDANCE = {
    Difficulty.FOUNDATION: (
        "Keep it concrete and conceptual: how something works and why it is used. "
        "Avoid enterprise-scale framing."
    ),
    Difficulty.INTERMEDIATE: (
        "Ask about implementation choices and their consequences - how they built "
        "it and what they weighed."
    ),
    Difficulty.ADVANCED: (
        "Ask about trade-offs, failure modes, scale, evaluation or architecture. "
        "Assume the basics and do not ask for definitions."
    ),
}

TYPE_MENU = (
    "conceptual, implementation, trade_off, debugging, architecture, scenario, reflection"
)


def _transcript_tail(state: InterviewState, turns: int = 6) -> str:
    recent = state.transcript[-turns:]
    if not recent:
        return "(interview has just started)"
    lines = []
    for turn in recent:
        speaker = "INTERVIEWER" if turn.role == "interviewer" else "CANDIDATE"
        lines.append(f"{speaker}: {turn.content}")
    return "\n".join(lines)


def _asked_questions(state: InterviewState) -> str:
    """Every substantive question so far, so the model cannot rephrase one."""
    asked = [t.content for t in state.transcript if t.role == "interviewer" and t.substantive]
    if not asked:
        return "(none yet)"
    return "\n".join(f"{i}. {q}" for i, q in enumerate(asked, start=1))


def _candidate_context(state: InterviewState) -> str:
    profile = state.candidateProfile
    known = sorted({*profile.strongDays, *profile.completedDays, *profile.probeDays})
    return (
        f"Name: {profile.name}\n"
        f"Role: {profile.jobRole} ({profile.yearsExperience} years experience)\n"
        f"Education: {profile.education}\n"
        f"Cohort days they completed: {known}\n"
        f"Cohort days they did NOT do (never imply they did): "
        f"{sorted(set(profile.skippedDays))}"
    )


def build_question_messages(
    *,
    state: InterviewState,
    day: CurriculumDay,
    action: InterviewAction,
    difficulty: Difficulty,
    role_framing: str,
    claim_to_revisit: str | None = None,
    cross_topic_day: CurriculumDay | None = None,
    is_opening: bool = False,
    candidate_completed_day: bool = True,
) -> list[dict[str, str]]:
    objectives = "\n".join(f"- {o}" for o in day.objectives) or "- (none listed)"
    tools = ", ".join(day.tools) or "(none listed)"

    parts = [
        f"FOCUS: Day {day.day} | {day.title}",
        "",
        "CANDIDATE CONTEXT",
        _candidate_context(state),
        "",
        "ROLE FRAMING (adjusts HOW you ask, never WHAT you ask)",
        role_framing,
        (
            "This framing sets emphasis and vocabulary only. It must not pull the "
            "question away from the curriculum objectives below - if the two "
            "conflict, the curriculum objectives win."
        ),
        "",
        "CURRICULUM GROUNDING - BINDING (what this day actually taught)",
        "Your question MUST test one of the objectives listed here. Do not ask "
        "about material from a different cohort day.",
        f"Type: {day.type}",
        f"Tools: {tools}",
        "Objectives:",
        objectives,
        "",
        "DID THIS CANDIDATE COMPLETE THIS DAY?",
        (
            "Yes - you may ask about what they built and the choices they made."
            if candidate_completed_day
            else (
                "No - they did NOT complete this day. Ask about the concept itself "
                "(how it works, why it matters, how they would approach it). Never "
                "imply they built it, and never point out that they missed it."
            )
        ),
        "",
        "INTERVIEW ACTION",
        ACTION_GUIDANCE.get(action, ACTION_GUIDANCE[InterviewAction.PROBE_DEEPER]),
        "",
        "DEPTH",
        DEPTH_GUIDANCE[difficulty],
        "",
        "ALREADY ASKED (do not repeat these concepts)",
        ", ".join(state.askedConcepts[-12:]) or "(nothing yet)",
        "",
        "QUESTIONS ALREADY ASKED IN THIS INTERVIEW",
        _asked_questions(state),
        (
            "Your new question must not repeat any of the above, not even reworded "
            "or from a different angle. If the action below would lead you to "
            "re-ask one of them, ask about a different aspect of the topic instead."
        ),
        "",
        "RECENT CONVERSATION",
        _transcript_tail(state),
    ]

    if claim_to_revisit:
        parts += [
            "",
            "EARLIER CLAIM TO REVISIT (quote or paraphrase it explicitly)",
            claim_to_revisit,
        ]

    if cross_topic_day is not None:
        parts += [
            "",
            "CROSS-TOPIC LINK",
            (
                f"Connect Day {day.day} ({day.title}) with Day {cross_topic_day.day} "
                f"({cross_topic_day.title}). Both are areas this candidate covered. "
                "Ask one question that only someone who understands BOTH could answer well."
            ),
        ]

    if is_opening:
        parts += [
            "",
            "OPENING",
            (
                f"This is the first question of the interview. Greet {state.candidateProfile.name} "
                "by name in one short sentence, say you'll talk through some of the systems "
                "they built during the cohort, then ask the question. Keep the whole reply "
                "under 70 words."
            ),
        ]

    parts += [
        "",
        "TASK",
        (
            "Write the next interviewer question. Choose the question type that fits "
            f"best from: {TYPE_MENU}. Set conceptKey to a short kebab-case label for the "
            "specific concept being tested (e.g. 'chunk-size-tradeoffs'), so it is not "
            "asked again."
        ),
    ]

    return [
        {"role": "system", "content": STYLE_RULES},
        {"role": "user", "content": "\n".join(parts)},
    ]
