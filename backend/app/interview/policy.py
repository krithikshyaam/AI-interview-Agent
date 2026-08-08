"""Interview policy: what to do next, and how hard to push.

The model *suggests* an action; this module *decides*. Coverage requirements
always win over the model's preference, which is what makes the 8-question /
4-day guarantee hold even if the LLM misbehaves.

Live Steer note: this file plus `coverage.py` are where interview behaviour
is tuned. Neither one calls an LLM.
"""

from __future__ import annotations

from ..curriculum.loader import CurriculumIndex
from ..logging_utils import log_event
from ..models.interview import (
    AnswerEvaluation,
    Difficulty,
    InterviewAction,
    InterviewState,
)
from . import coverage, memory

# How many consecutive follow-ups on one topic before we move on.
MAX_FOLLOWUP_DEPTH = 2
# Circling back to an earlier claim is a flourish, not a strategy. Without a
# hard cap the evaluator keeps emitting fresh paraphrases of the same claim,
# every switch re-opens the rule, and the interview loops on one idea while
# day coverage starves.
MAX_REVISITS = 2
# Below this mean the answer counts as weak, above it as strong.
WEAK_THRESHOLD = 2.25
STRONG_THRESHOLD = 3.75


def adapt_difficulty(
    current: Difficulty, evaluation: AnswerEvaluation
) -> Difficulty:
    """Escalate on strength, step down on weakness, otherwise hold."""
    mean = evaluation.mean_score
    if mean >= STRONG_THRESHOLD:
        return current.step(+1)
    if mean <= WEAK_THRESHOLD:
        return current.step(-1)
    return current


def select_action(
    state: InterviewState,
    evaluation: AnswerEvaluation,
    index: CurriculumIndex,
) -> InterviewAction:
    """Decide the next interview move. Coverage rules take priority."""
    mean = evaluation.mean_score
    can_finish = coverage.minimums_met(state)
    at_cap = coverage.at_question_cap(state)

    # 1. Completion is gated by code, never by the model.
    if can_finish:
        if at_cap or not _may_revisit(state):
            return _log(state, InterviewAction.FINISH, "minimums_met")
        # One last loop back to an unresolved claim before closing.
        return _log(state, InterviewAction.REVISIT_EARLIER_CLAIM, "closing_claim_check")

    # 2. Out of budget but short on coverage: force breadth.
    if at_cap or coverage.must_broaden(state):
        if coverage.next_uncovered_day(state, index) is not None:
            return _log(state, InterviewAction.SWITCH_TOPIC, "coverage_pressure")

    # 3. Don't grind one topic forever.
    if state.followUpDepth >= MAX_FOLLOWUP_DEPTH:
        return _log(state, InterviewAction.SWITCH_TOPIC, "followup_depth_reached")

    # 4. A stated misconception is worth challenging immediately.
    if evaluation.misconceptions:
        return _log(state, InterviewAction.CHALLENGE_ASSUMPTION, "misconception")

    # 5. Weak answer: narrow the question rather than moving on. This has to
    #    outrank the memory flourish below - a candidate who just said "not
    #    really sure" needs a smaller question, not a callback.
    if mean <= WEAK_THRESHOLD:
        if state.lastAction is InterviewAction.CLARIFY:
            return _log(state, InterviewAction.SWITCH_TOPIC, "clarify_exhausted")
        return _log(state, InterviewAction.CLARIFY, "weak_answer")

    # 6. Delayed memory: circle back to an earlier shaky claim, at most twice.
    if state.followUpDepth == 0 and _may_revisit(state):
        return _log(state, InterviewAction.REVISIT_EARLIER_CLAIM, "pending_claim")

    # 7. Strong answer: escalate to a scenario, or move on if this topic is done.
    if mean >= STRONG_THRESHOLD:
        if state.difficulty is Difficulty.ADVANCED and state.followUpDepth >= 1:
            return _log(state, InterviewAction.SWITCH_TOPIC, "topic_assessed")
        if state.lastAction is not InterviewAction.ASK_SCENARIO:
            return _log(state, InterviewAction.ASK_SCENARIO, "strong_answer")
        return _log(state, InterviewAction.PROBE_DEEPER, "strong_answer_probe")

    # 8. Middling answer: honour the evaluator's suggestion when it is sane.
    suggested = evaluation.suggestedAction
    if suggested in (
        InterviewAction.PROBE_DEEPER,
        InterviewAction.ASK_SCENARIO,
        InterviewAction.CHALLENGE_ASSUMPTION,
        InterviewAction.SWITCH_TOPIC,
    ):
        return _log(state, suggested, "evaluator_suggestion")

    return _log(state, InterviewAction.PROBE_DEEPER, "default")


def resolve_day(
    state: InterviewState, action: InterviewAction, index: CurriculumIndex
) -> int:
    """Which curriculum day the next question should be grounded in."""
    if action is InterviewAction.SWITCH_TOPIC:
        nxt = coverage.next_uncovered_day(state, index)
        if nxt is not None:
            return nxt
        # Every planned day is covered: revisit the highest-value one.
        return state.plan[0].day if state.plan else (state.currentDay or 31)

    if action is InterviewAction.REVISIT_EARLIER_CLAIM:
        claim = memory.pending_claim(state)
        if claim and index.get(claim.day):
            return claim.day

    if state.currentDay is not None and index.get(state.currentDay):
        return state.currentDay

    return state.plan[0].day if state.plan else index.all_days[0]


def update_followup_depth(state: InterviewState, action: InterviewAction) -> None:
    if action is InterviewAction.SWITCH_TOPIC:
        state.followUpDepth = 0
    else:
        state.followUpDepth += 1


def _may_revisit(state: InterviewState) -> bool:
    return state.revisitCount < MAX_REVISITS and memory.pending_claim(state) is not None


def _log(state: InterviewState, action: InterviewAction, reason: str) -> InterviewAction:
    log_event(
        "followup_selected",
        sessionId=state.sessionId,
        action=action.value,
        reason=reason,
        questionCount=state.substantiveQuestionCount,
        daysCovered=state.distinctDaysCovered,
        difficulty=state.difficulty.value,
    )
    return action
