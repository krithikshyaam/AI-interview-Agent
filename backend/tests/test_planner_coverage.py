"""Planning, coverage accounting and the completion gate."""

from __future__ import annotations

import pytest

from app.candidates.profiler import build_profile
from app.config import get_settings
from app.interview import coverage
from app.interview.planner import build_plan, eligible_days, starting_difficulty
from app.models.candidate import Candidate
from app.models.interview import (
    CandidateKnowledgeProfile,
    Difficulty,
    InterviewState,
    QuestionType,
)


def _state(profile: CandidateKnowledgeProfile, curriculum) -> InterviewState:
    return InterviewState(
        sessionId="t",
        candidate=Candidate(),
        candidateProfile=profile,
        plan=build_plan(profile, curriculum, min_days=4),
    )


class TestPlanning:
    def test_plan_never_includes_a_skipped_day(self, raw_candidates, curriculum):
        for entry in raw_candidates:
            profile = build_profile(Candidate.model_validate(entry), curriculum)
            days = {t.day for t in build_plan(profile, curriculum, min_days=4)}
            assert not (days & set(profile.skippedDays)), profile.candidateId

    def test_every_candidate_can_reach_four_days(self, raw_candidates, curriculum):
        for entry in raw_candidates:
            profile = build_profile(Candidate.model_validate(entry), curriculum)
            plan = build_plan(profile, curriculum, min_days=4)
            assert len({t.day for t in plan}) >= 4, profile.candidateId

    def test_plan_days_all_exist_in_curriculum(self, raw_candidates, curriculum):
        for entry in raw_candidates:
            profile = build_profile(Candidate.model_validate(entry), curriculum)
            for target in build_plan(profile, curriculum, min_days=4):
                assert curriculum.get(target.day) is not None

    def test_low_coverage_candidate_still_plans(self, candidate_by_id, curriculum):
        # CAND-011 skipped 5 of 10 missions - only days 1,2,3,4,31 passed.
        profile = build_profile(
            Candidate.model_validate(candidate_by_id("CAND-011")), curriculum
        )
        plan = build_plan(profile, curriculum, min_days=4)
        assert len(plan) >= 4
        assert not ({t.day for t in plan} & set(profile.skippedDays))

    def test_role_affects_plan(self, candidate_by_id, curriculum):
        devops = build_profile(
            Candidate.model_validate(candidate_by_id("CAND-005")), curriculum
        )
        ai_eng = build_profile(
            Candidate.model_validate(candidate_by_id("CAND-003")), curriculum
        )
        devops_days = {t.day for t in build_plan(devops, curriculum, min_days=4)}
        ai_days = {t.day for t in build_plan(ai_eng, curriculum, min_days=4)}

        assert devops_days != ai_days
        # The DevOps engineer passed Day 28/29 - deployment/observability should feature.
        assert devops_days & {28, 29}

    def test_eligible_days_widen_when_history_is_thin(self, curriculum):
        thin = build_profile(
            Candidate.model_validate(
                {
                    "member": {"id": "X", "name": "Thin", "jobRole": "AI Engineer"},
                    "missions": [{"day": 7, "passed": True, "attempts": 1}],
                    "signals": {},
                }
            ),
            curriculum,
        )
        assert len(eligible_days(thin, curriculum, minimum=4)) >= 4


class TestStartingDifficulty:
    def test_strong_first_try_senior_starts_high(self, candidate_by_id, curriculum):
        # CAND-018: AI Engineer, 31/31 first try.
        profile = build_profile(
            Candidate.model_validate(candidate_by_id("CAND-018")), curriculum
        )
        assert starting_difficulty(profile) is Difficulty.ADVANCED

    def test_struggling_candidate_starts_low(self, candidate_by_id, curriculum):
        # CAND-010: three failed missions, 1/23 first try.
        profile = build_profile(
            Candidate.model_validate(candidate_by_id("CAND-010")), curriculum
        )
        assert starting_difficulty(profile) is Difficulty.FOUNDATION


class TestCoverageGate:
    def _ask(self, state, day, key):
        coverage.record_question(
            state, question="q?", day=day, concept_key=key,
            question_type=QuestionType.CONCEPTUAL,
        )

    def test_minimums_require_both_conditions(self, sarah, curriculum):
        state = _state(build_profile(sarah, curriculum), curriculum)

        # 8 questions but only 2 distinct days -> not allowed to finish.
        for i in range(8):
            self._ask(state, 7 if i % 2 == 0 else 10, f"k{i}")
        assert state.substantiveQuestionCount == 8
        assert state.distinctDaysCovered == 2
        assert coverage.minimums_met(state) is False

        # 4 distinct days but only 3 questions -> also not allowed.
        other = _state(build_profile(sarah, curriculum), curriculum)
        for i, day in enumerate([7, 8, 10]):
            self._ask(other, day, f"k{i}")
        assert coverage.minimums_met(other) is False

    def test_gate_opens_when_both_are_satisfied(self, sarah, curriculum):
        state = _state(build_profile(sarah, curriculum), curriculum)
        for i, day in enumerate([7, 7, 8, 8, 10, 10, 12, 12]):
            self._ask(state, day, f"k{i}")
        assert state.substantiveQuestionCount == 8
        assert state.distinctDaysCovered == 4
        assert coverage.minimums_met(state) is True

    def test_non_substantive_turns_are_not_counted(self, sarah, curriculum):
        state = _state(build_profile(sarah, curriculum), curriculum)
        coverage.record_question(
            state, question="Are you ready?", day=7, concept_key="",
            question_type=QuestionType.CONCEPTUAL, substantive=False,
        )
        assert state.substantiveQuestionCount == 0
        assert state.coveredDays == []
        assert len(state.transcript) == 1

    def test_must_broaden_triggers_before_it_is_too_late(self, sarah, curriculum):
        state = _state(build_profile(sarah, curriculum), curriculum)
        for i in range(6):  # 6 questions, all on one day
            self._ask(state, 7, f"k{i}")
        # 2 questions left, 3 more days needed -> we must broaden now.
        assert coverage.must_broaden(state) is True

    def test_repeated_concepts_are_tracked(self, sarah, curriculum):
        state = _state(build_profile(sarah, curriculum), curriculum)
        self._ask(state, 7, "embeddings-basics")
        self._ask(state, 7, "embeddings-basics")
        assert state.askedConcepts == ["embeddings-basics"]

    def test_settings_drive_the_gate(self, sarah, curriculum, monkeypatch):
        monkeypatch.setenv("MIN_SUBSTANTIVE_QUESTIONS", "3")
        monkeypatch.setenv("MIN_CURRICULUM_DAYS", "2")
        get_settings.cache_clear()
        try:
            state = _state(build_profile(sarah, curriculum), curriculum)
            for i, day in enumerate([7, 8, 10]):
                self._ask(state, day, f"k{i}")
            assert coverage.minimums_met(state) is True
        finally:
            get_settings.cache_clear()


@pytest.mark.parametrize("day", [7, 10, 22, 28])
def test_next_uncovered_day_avoids_repeats(sarah, curriculum, day):
    state = _state(build_profile(sarah, curriculum), curriculum)
    state.coveredDays = [day]
    nxt = coverage.next_uncovered_day(state, curriculum)
    assert nxt is not None and nxt != day
