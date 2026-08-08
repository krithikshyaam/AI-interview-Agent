"""Delayed interviewer memory (differentiator).

A real interviewer remembers a shaky claim from question 3 and comes back to
it at question 7. We store claims explicitly rather than hoping the model
notices them in the transcript.
"""

from __future__ import annotations

from ..logging_utils import log_event
from ..models.interview import (
    AnswerEvaluation,
    ClaimMemory,
    InterviewAction,
    InterviewState,
)

# Don't circle back immediately - it should feel like memory, not nagging.
MIN_TURNS_BEFORE_REVISIT = 2
MAX_TRACKED_CLAIMS = 8
# Two claims sharing this fraction of their significant words are treated as
# the same claim. The evaluator reliably re-emits paraphrases of a claim we are
# actively probing; without this the interview loops on one idea forever.
DUPLICATE_OVERLAP = 0.6

_STOPWORDS = frozenset(
    "a an and are as at be but by for from how if in into is it its of on or "
    "that the their they this to was were what when which will with would you "
    "your always never more most".split()
)


def _significant_words(text: str) -> set[str]:
    return {
        word.strip(".,;:!?\"'()").lower()
        for word in text.split()
        if len(word) > 2 and word.strip(".,;:!?\"'()").lower() not in _STOPWORDS
    }


def _is_duplicate(claim: str, existing: list[ClaimMemory]) -> bool:
    words = _significant_words(claim)
    if not words:
        return True
    for prior in existing:
        prior_words = _significant_words(prior.claim)
        if not prior_words:
            continue
        overlap = len(words & prior_words) / min(len(words), len(prior_words))
        if overlap >= DUPLICATE_OVERLAP:
            return True
    return False


def record_claims(state: InterviewState, evaluation: AnswerEvaluation) -> None:
    """Store over-general or questionable claims for later probing."""
    # If we just challenged or revisited a claim, anything the evaluator flags
    # now is almost certainly an echo of that same claim. Don't re-record it.
    if state.lastAction in (
        InterviewAction.REVISIT_EARLIER_CLAIM,
        InterviewAction.CHALLENGE_ASSUMPTION,
    ):
        return

    incoming = list(evaluation.claimsToProbe)
    # A stated misconception is by definition worth returning to.
    incoming.extend(evaluation.misconceptions)

    for raw in incoming:
        claim = (raw or "").strip()
        if not claim or len(claim) < 10:
            continue
        if _is_duplicate(claim, state.claims):
            continue
        state.claims.append(
            ClaimMemory(
                claim=claim[:300],
                sourceTurn=state.substantiveQuestionCount,
                day=state.currentDay or 0,
            )
        )
        log_event(
            "claim_recorded",
            sessionId=state.sessionId,
            turn=state.substantiveQuestionCount,
            day=state.currentDay,
        )

    if len(state.claims) > MAX_TRACKED_CLAIMS:
        del state.claims[:-MAX_TRACKED_CLAIMS]


def pending_claim(state: InterviewState) -> ClaimMemory | None:
    """Oldest unresolved claim that is old enough to be worth revisiting."""
    for claim in state.claims:
        if claim.status != "needs_probe":
            continue
        if state.substantiveQuestionCount - claim.sourceTurn >= MIN_TURNS_BEFORE_REVISIT:
            return claim
    return None


def mark_revisited(state: InterviewState, claim: ClaimMemory) -> None:
    claim.status = "revisited"
    log_event(
        "claim_revisited",
        sessionId=state.sessionId,
        sourceTurn=claim.sourceTurn,
        turn=state.substantiveQuestionCount,
    )


def update_context_summary(state: InterviewState, evaluation: AnswerEvaluation) -> None:
    """Compact evidence used to keep long interviews from drifting."""
    for signal in evaluation.strongSignals[:2]:
        if signal and signal not in state.demonstrated:
            state.demonstrated.append(signal)
    for missing in evaluation.missingConcepts[:2]:
        if missing and missing not in state.uncertain:
            state.uncertain.append(missing)

    del state.demonstrated[:-12]
    del state.uncertain[:-12]
