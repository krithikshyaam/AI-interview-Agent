"""Adaptive difficulty, action selection and delayed memory."""

from __future__ import annotations

from app.candidates.profiler import build_profile
from app.interview import memory, policy
from app.interview.planner import build_plan
from app.models.candidate import Candidate
from app.models.interview import (
    AnswerEvaluation,
    Difficulty,
    InterviewAction,
    InterviewState,
    QuestionType,
)


def make_state(sarah, curriculum, **overrides) -> InterviewState:
    profile = build_profile(sarah, curriculum)
    state = InterviewState(
        sessionId="s",
        candidate=sarah,
        candidateProfile=profile,
        plan=build_plan(profile, curriculum, min_days=4),
    )
    for key, value in overrides.items():
        setattr(state, key, value)
    return state


def evaluation(score: int, **kwargs) -> AnswerEvaluation:
    return AnswerEvaluation(
        correctness=score, depth=score, clarity=score, practicalUnderstanding=score,
        **kwargs,
    )


class TestDifficulty:
    def test_strong_answer_escalates(self):
        assert policy.adapt_difficulty(Difficulty.FOUNDATION, evaluation(5)) is Difficulty.INTERMEDIATE
        assert policy.adapt_difficulty(Difficulty.INTERMEDIATE, evaluation(5)) is Difficulty.ADVANCED

    def test_weak_answer_steps_down(self):
        assert policy.adapt_difficulty(Difficulty.ADVANCED, evaluation(1)) is Difficulty.INTERMEDIATE
        assert policy.adapt_difficulty(Difficulty.INTERMEDIATE, evaluation(1)) is Difficulty.FOUNDATION

    def test_middling_answer_holds(self):
        assert policy.adapt_difficulty(Difficulty.INTERMEDIATE, evaluation(3)) is Difficulty.INTERMEDIATE

    def test_difficulty_clamps_at_both_ends(self):
        assert policy.adapt_difficulty(Difficulty.ADVANCED, evaluation(5)) is Difficulty.ADVANCED
        assert policy.adapt_difficulty(Difficulty.FOUNDATION, evaluation(1)) is Difficulty.FOUNDATION


class TestActionSelection:
    def test_never_finishes_before_the_minimums(self, sarah, curriculum):
        state = make_state(sarah, curriculum, substantiveQuestionCount=3, coveredDays=[7, 8])
        action = policy.select_action(state, evaluation(5), curriculum)
        assert action is not InterviewAction.FINISH

    def test_finishes_once_minimums_are_met(self, sarah, curriculum):
        state = make_state(
            sarah, curriculum, substantiveQuestionCount=8, coveredDays=[7, 8, 10, 12]
        )
        assert policy.select_action(state, evaluation(4), curriculum) is InterviewAction.FINISH

    def test_weak_answer_triggers_clarify(self, sarah, curriculum):
        state = make_state(sarah, curriculum, substantiveQuestionCount=2, coveredDays=[7])
        assert policy.select_action(state, evaluation(1), curriculum) is InterviewAction.CLARIFY

    def test_repeated_weakness_moves_on_rather_than_grinding(self, sarah, curriculum):
        state = make_state(
            sarah, curriculum, substantiveQuestionCount=2, coveredDays=[7],
            lastAction=InterviewAction.CLARIFY,
        )
        assert policy.select_action(state, evaluation(1), curriculum) is InterviewAction.SWITCH_TOPIC

    def test_misconception_is_challenged(self, sarah, curriculum):
        state = make_state(sarah, curriculum, substantiveQuestionCount=2, coveredDays=[7])
        action = policy.select_action(
            state, evaluation(3, misconceptions=["More context always helps"]), curriculum
        )
        assert action is InterviewAction.CHALLENGE_ASSUMPTION

    def test_follow_up_depth_forces_a_topic_switch(self, sarah, curriculum):
        state = make_state(
            sarah, curriculum, substantiveQuestionCount=3, coveredDays=[7], followUpDepth=2
        )
        assert policy.select_action(state, evaluation(3), curriculum) is InterviewAction.SWITCH_TOPIC

    def test_coverage_pressure_forces_breadth(self, sarah, curriculum):
        # 6 questions asked, 2 to go, but 3 more days still needed.
        state = make_state(sarah, curriculum, substantiveQuestionCount=6, coveredDays=[7])
        assert policy.select_action(state, evaluation(5), curriculum) is InterviewAction.SWITCH_TOPIC

    def test_switch_topic_picks_an_uncovered_day(self, sarah, curriculum):
        state = make_state(sarah, curriculum, substantiveQuestionCount=4, coveredDays=[7, 12])
        day = policy.resolve_day(state, InterviewAction.SWITCH_TOPIC, curriculum)
        assert day not in state.coveredDays
        assert curriculum.get(day) is not None

    def test_probe_stays_on_the_current_day(self, sarah, curriculum):
        state = make_state(
            sarah, curriculum, substantiveQuestionCount=2, coveredDays=[10], currentDay=10
        )
        assert policy.resolve_day(state, InterviewAction.PROBE_DEEPER, curriculum) == 10


class TestDelayedMemory:
    def test_claims_are_recorded_and_deduplicated(self, sarah, curriculum):
        state = make_state(sarah, curriculum, substantiveQuestionCount=3, currentDay=7)
        evaluation_with_claim = evaluation(
            3, claimsToProbe=["Larger chunks always improve retrieval"]
        )
        memory.record_claims(state, evaluation_with_claim)
        memory.record_claims(state, evaluation_with_claim)

        assert len(state.claims) == 1
        assert state.claims[0].sourceTurn == 3
        assert state.claims[0].day == 7

    def test_claim_is_not_revisited_immediately(self, sarah, curriculum):
        state = make_state(sarah, curriculum, substantiveQuestionCount=3, currentDay=7)
        memory.record_claims(state, evaluation(3, claimsToProbe=["Bigger is always better"]))

        assert memory.pending_claim(state) is None       # same turn: too soon

        state.substantiveQuestionCount = 5               # a few turns later
        claim = memory.pending_claim(state)
        assert claim is not None and claim.claim == "Bigger is always better"

    def test_revisited_claims_are_not_reused(self, sarah, curriculum):
        state = make_state(sarah, curriculum, substantiveQuestionCount=3, currentDay=7)
        memory.record_claims(state, evaluation(3, claimsToProbe=["Bigger is always better"]))
        state.substantiveQuestionCount = 6

        claim = memory.pending_claim(state)
        memory.mark_revisited(state, claim)
        assert memory.pending_claim(state) is None

    def test_policy_schedules_a_revisit(self, sarah, curriculum):
        # Coverage is comfortably on track, so the engine is free to circle back.
        state = make_state(
            sarah, curriculum, substantiveQuestionCount=3,
            coveredDays=[7, 8, 10], currentDay=7,
        )
        memory.record_claims(state, evaluation(3, claimsToProbe=["Bigger is always better"]))
        state.substantiveQuestionCount = 5

        action = policy.select_action(state, evaluation(3), curriculum)
        assert action is InterviewAction.REVISIT_EARLIER_CLAIM

    def test_coverage_pressure_outranks_a_pending_claim(self, sarah, curriculum):
        """Hitting the 4-day requirement matters more than interviewer flourish."""
        state = make_state(
            sarah, curriculum, substantiveQuestionCount=3, coveredDays=[7], currentDay=7
        )
        memory.record_claims(state, evaluation(3, claimsToProbe=["Bigger is always better"]))
        state.substantiveQuestionCount = 5

        assert policy.select_action(state, evaluation(3), curriculum) is InterviewAction.SWITCH_TOPIC

    def test_short_claims_are_ignored(self, sarah, curriculum):
        state = make_state(sarah, curriculum, substantiveQuestionCount=2)
        memory.record_claims(state, evaluation(3, claimsToProbe=["yes", ""]))
        assert state.claims == []

    # -- regression: the interview used to loop on a single claim ----------

    def test_paraphrased_claims_are_treated_as_duplicates(self, sarah, curriculum):
        """The evaluator re-emits the same claim in different words each turn.

        Recording each paraphrase as a new claim kept `pending_claim` non-empty
        forever, so every topic switch immediately triggered another revisit
        and the interview asked the same question five times.
        """
        state = make_state(sarah, curriculum, substantiveQuestionCount=2, currentDay=7)
        memory.record_claims(
            state, evaluation(3, claimsToProbe=["Larger chunks always improve retrieval"])
        )
        state.lastAction = None
        memory.record_claims(
            state,
            evaluation(3, claimsToProbe=["Bigger retrieval chunks improve results always"]),
        )
        assert len(state.claims) == 1

    def test_claims_are_not_recorded_while_already_probing_one(self, sarah, curriculum):
        state = make_state(
            sarah, curriculum, substantiveQuestionCount=4, currentDay=7,
            lastAction=InterviewAction.REVISIT_EARLIER_CLAIM,
        )
        memory.record_claims(state, evaluation(3, claimsToProbe=["Some fresh sounding claim here"]))
        assert state.claims == []

    def test_revisits_are_capped(self, sarah, curriculum):
        state = make_state(
            sarah, curriculum, substantiveQuestionCount=3,
            coveredDays=[7, 8, 10], currentDay=7,
        )
        memory.record_claims(state, evaluation(3, claimsToProbe=["Bigger is always better"]))
        state.substantiveQuestionCount = 5
        state.lastAction = None
        state.revisitCount = policy.MAX_REVISITS

        action = policy.select_action(state, evaluation(3), curriculum)
        assert action is not InterviewAction.REVISIT_EARLIER_CLAIM

    def test_weak_answer_outranks_a_claim_revisit(self, sarah, curriculum):
        """"Not really sure" needs a narrower question, not a callback."""
        state = make_state(
            sarah, curriculum, substantiveQuestionCount=3,
            coveredDays=[7, 8, 10], currentDay=7,
        )
        memory.record_claims(state, evaluation(3, claimsToProbe=["Bigger is always better"]))
        state.substantiveQuestionCount = 5
        state.lastAction = None

        assert policy.select_action(state, evaluation(1), curriculum) is InterviewAction.CLARIFY


class TestCompetencyMap:
    def test_question_type_maps_to_a_competency(self, sarah, curriculum):
        from app.interview.competency import update_competencies
        from app.models.interview import Competency

        state = make_state(sarah, curriculum)
        update_competencies(state.assessment, evaluation(4), QuestionType.ARCHITECTURE)

        assert state.assessment.mean(Competency.ARCHITECTURE) == 4
        assert state.assessment.mean(Competency.COMMUNICATION) == 4

    def test_weakest_competency_drives_advice(self, sarah, curriculum):
        from app.interview.competency import update_competencies, weakest_competencies
        from app.models.interview import Competency

        state = make_state(sarah, curriculum)
        update_competencies(state.assessment, evaluation(5), QuestionType.CONCEPTUAL)
        update_competencies(state.assessment, evaluation(1), QuestionType.DEBUGGING)

        assert Competency.DEBUGGING in weakest_competencies(state.assessment, limit=2)
