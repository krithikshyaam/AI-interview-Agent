"""Internal competency map (differentiator).

Seven dimensions are tracked across the interview. They are never shown to
the candidate and never appear in the API response; they exist to diversify
questioning and to make the final feedback evidence-backed.
"""

from __future__ import annotations

from ..models.interview import (
    AnswerEvaluation,
    Competency,
    InternalAssessment,
    QuestionType,
)

# Which competency a question type primarily exercises.
TYPE_TO_COMPETENCY: dict[QuestionType, Competency] = {
    QuestionType.CONCEPTUAL: Competency.CONCEPTUAL,
    QuestionType.IMPLEMENTATION: Competency.IMPLEMENTATION,
    QuestionType.DEBUGGING: Competency.DEBUGGING,
    QuestionType.ARCHITECTURE: Competency.ARCHITECTURE,
    QuestionType.TRADE_OFF: Competency.TRADE_OFF,
    QuestionType.SCENARIO: Competency.PRODUCTION,
    QuestionType.REFLECTION: Competency.TRADE_OFF,
}


def update_competencies(
    assessment: InternalAssessment,
    evaluation: AnswerEvaluation,
    question_type: QuestionType | None,
) -> None:
    primary = TYPE_TO_COMPETENCY.get(question_type or QuestionType.CONCEPTUAL)
    if primary is not None:
        assessment.record(primary, evaluation.correctness)

    # Clarity always speaks to technical communication; practical
    # understanding always speaks to production awareness.
    assessment.record(Competency.COMMUNICATION, evaluation.clarity)
    assessment.record(Competency.PRODUCTION, evaluation.practicalUnderstanding)


def weakest_competencies(
    assessment: InternalAssessment, limit: int = 2
) -> list[Competency]:
    scored = [
        (competency, assessment.mean(competency))
        for competency in Competency
        if assessment.mean(competency) is not None
    ]
    scored.sort(key=lambda pair: pair[1])  # type: ignore[arg-type,return-value]
    return [competency for competency, _ in scored[:limit]]


def untested_competencies(assessment: InternalAssessment) -> list[Competency]:
    return [c for c in Competency if assessment.mean(c) is None]
