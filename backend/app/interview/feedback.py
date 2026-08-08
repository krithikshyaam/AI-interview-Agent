"""Final feedback generation.

Internally we hold rich state (evidence, competency means, unresolved
claims). Publicly we must emit exactly:

    summary: str, strengths: str[], gaps: str[], next: str[]

The transform lives here and nowhere else, so the public contract cannot
drift.
"""

from __future__ import annotations

from ..curriculum.loader import get_curriculum
from ..llm.provider import LLMError, LLMProvider
from ..llm.schemas import FeedbackDraft
from ..logging_utils import log_event
from ..models.api import Feedback
from ..models.interview import Competency, InterviewState
from ..prompts.feedback import build_feedback_messages
from .competency import weakest_competencies

_COMPETENCY_ADVICE = {
    Competency.CONCEPTUAL: "Practise explaining each component in plain language before adding detail.",
    Competency.IMPLEMENTATION: "Rehearse walking through your build end to end, naming each component you wrote.",
    Competency.DEBUGGING: "Practise diagnosing a bad answer by isolating chunking, embeddings, retrieval and generation separately.",
    Competency.ARCHITECTURE: "Sketch how you would redesign your project for enterprise traffic and be able to defend each boundary.",
    Competency.TRADE_OFF: "For each tool you used, be ready to say when you would NOT use it.",
    Competency.PRODUCTION: "Work through timeouts, retries, fallbacks and monitoring for one external call in your system.",
    Competency.COMMUNICATION: "Practise answering in a claim-then-evidence structure so the reasoning is easy to follow.",
}


def _deterministic_feedback(state: InterviewState) -> Feedback:
    """Evidence-backed feedback with no model call.

    Used when the LLM is unavailable. Still specific, because it is built from
    evidence captured during the interview rather than from templates about
    the curriculum in general.
    """
    index = get_curriculum()

    strengths = [e.evidence for e in state.evidence if e.type == "strength"][:4]
    gaps = [e.evidence for e in state.evidence if e.type in ("gap", "misconception")][:4]

    covered = sorted(set(state.coveredDays))
    covered_titles = ", ".join(f"{index.title(d)} (Day {d})" for d in covered)

    if not strengths:
        strengths = [
            f"Engaged with every topic raised, across {len(covered)} areas of the cohort."
        ]
    if not gaps:
        gaps = [
            "Answers stayed close to the surface; more concrete specifics would strengthen them."
        ]

    next_steps: list[str] = []
    for competency in weakest_competencies(state.assessment, limit=2):
        advice = _COMPETENCY_ADVICE.get(competency)
        if advice:
            next_steps.append(advice)
    for claim in state.claims:
        if claim.status == "needs_probe" and index.get(claim.day):
            next_steps.append(
                f"Revisit Day {claim.day} ({index.title(claim.day)}) and test the "
                "assumption you made there against a counter-example."
            )
            break
    while len(next_steps) < 3:
        fallback = [
            "Re-read the objectives for the days covered here and answer each one out loud.",
            "Build a small evaluation set so you can measure retrieval quality separately from answer quality.",
            "Practise explaining one architectural trade-off from your capstone in under two minutes.",
        ]
        for item in fallback:
            if item not in next_steps and len(next_steps) < 3:
                next_steps.append(item)

    summary = (
        f"Across {state.substantiveQuestionCount} questions we covered {covered_titles}. "
        f"Your clearest answers came where you could describe what you actually built; "
        f"the thinner areas were where the discussion moved to measurement, trade-offs "
        f"and production behaviour."
    )

    return Feedback(
        summary=summary,
        strengths=strengths,
        gaps=gaps,
        next=next_steps[:3],
    )


def _clean_list(items: list[str], limit: int) -> list[str]:
    seen: list[str] = []
    for item in items:
        text = (item or "").strip()
        if text and text not in seen:
            seen.append(text[:400])
        if len(seen) >= limit:
            break
    return seen


def generate_feedback(state: InterviewState, provider: LLMProvider) -> Feedback:
    if provider.available:
        try:
            draft = provider.generate_structured(
                build_feedback_messages(state),
                FeedbackDraft,
                temperature=0.4,
                max_tokens=900,
            )
            summary = draft.summary.strip()
            strengths = _clean_list(draft.strengths, 4)
            gaps = _clean_list(draft.gaps, 4)
            next_steps = _clean_list(draft.next, 3)

            if summary and strengths and gaps and next_steps:
                log_event(
                    "feedback_generated", sessionId=state.sessionId, source="llm"
                )
                return Feedback(
                    summary=summary,
                    strengths=strengths,
                    gaps=gaps,
                    next=next_steps,
                )
        except LLMError as exc:
            log_event(
                "llm_error",
                sessionId=state.sessionId,
                stage="feedback",
                error=str(exc)[:200],
            )

    log_event("feedback_generated", sessionId=state.sessionId, source="deterministic")
    return _deterministic_feedback(state)
