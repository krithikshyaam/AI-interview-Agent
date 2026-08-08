"""Answer evaluation.

Wraps the LLM rubric call with a safe neutral fallback: if evaluation fails
we record a neutral result and carry on rather than losing the session.
"""

from __future__ import annotations

from ..config import get_settings
from ..llm.provider import LLMError, LLMProvider
from ..logging_utils import log_event
from ..models.curriculum import CurriculumDay
from ..models.interview import (
    AnswerEvaluation,
    Difficulty,
    InterviewAction,
    InterviewEvidence,
    InterviewState,
)
from ..prompts.evaluator import build_evaluation_messages


def _heuristic_evaluation(answer: str) -> AnswerEvaluation:
    """Length/specificity heuristic used when the model is unavailable.

    Deliberately conservative: it never claims a misconception it cannot see,
    and it keeps the interview moving.
    """
    words = len(answer.split())
    if words == 0:
        score = 1
    elif words < 12:
        score = 2
    elif words < 40:
        score = 3
    else:
        score = 4

    return AnswerEvaluation(
        correctness=score,
        depth=max(1, score - 1),
        clarity=score,
        practicalUnderstanding=max(1, score - 1),
        followUpRecommended=score < 4,
        followUpReason="automatic neutral evaluation (model unavailable)",
        suggestedDifficulty=Difficulty.INTERMEDIATE,
        suggestedAction=(
            InterviewAction.CLARIFY if score <= 2 else InterviewAction.PROBE_DEEPER
        ),
    )


def evaluate_answer(
    *,
    state: InterviewState,
    day: CurriculumDay,
    question: str,
    answer: str,
    provider: LLMProvider,
) -> AnswerEvaluation:
    settings = get_settings()
    trimmed = answer[: settings.truncate_message_chars]

    evaluation: AnswerEvaluation | None = None
    if provider.available and trimmed.strip():
        try:
            messages = build_evaluation_messages(
                state=state, day=day, question=question, answer=trimmed
            )
            evaluation = provider.generate_structured(
                messages, AnswerEvaluation, temperature=0.15, max_tokens=700
            )
        except LLMError as exc:
            log_event(
                "llm_error",
                sessionId=state.sessionId,
                stage="answer_evaluation",
                error=str(exc)[:200],
            )

    if evaluation is None:
        evaluation = _heuristic_evaluation(trimmed)

    # Clamp to the 1-5 scale in case the model drifts.
    for field in ("correctness", "depth", "clarity", "practicalUnderstanding"):
        setattr(evaluation, field, max(1, min(5, int(getattr(evaluation, field)))))

    log_event(
        "answer_evaluated",
        sessionId=state.sessionId,
        curriculumDay=day.day,
        questionCount=state.substantiveQuestionCount,
        meanScore=round(evaluation.mean_score, 2),
        suggestedAction=evaluation.suggestedAction.value,
    )
    return evaluation


def record_evidence(
    state: InterviewState, day: CurriculumDay, evaluation: AnswerEvaluation
) -> None:
    """Turn the rubric into durable, quotable evidence for final feedback."""
    turn = state.substantiveQuestionCount

    for signal in evaluation.strongSignals[:2]:
        if signal.strip():
            state.evidence.append(
                InterviewEvidence(
                    turn=turn, day=day.day, topic=day.title,
                    type="strength", evidence=signal.strip()[:400],
                )
            )
    for missing in evaluation.missingConcepts[:2]:
        if missing.strip():
            state.evidence.append(
                InterviewEvidence(
                    turn=turn, day=day.day, topic=day.title,
                    type="gap", evidence=missing.strip()[:400],
                )
            )
    for misconception in evaluation.misconceptions[:2]:
        if misconception.strip():
            state.evidence.append(
                InterviewEvidence(
                    turn=turn, day=day.day, topic=day.title,
                    type="misconception", evidence=misconception.strip()[:400],
                )
            )
