"""Candidate signal interpretation."""

from __future__ import annotations

from app.candidates.profiler import build_profile, classify_mission
from app.candidates.roles import classify_role
from app.models.candidate import Candidate, Mission
from app.models.interview import TopicStatus


def test_first_attempt_pass_is_strong():
    assert classify_mission(Mission(day=7, passed=True, attempts=1)) is TopicStatus.STRONG


def test_pass_without_attempts_field_is_strong():
    # Not every mission carries `attempts`.
    assert classify_mission(Mission(day=7, passed=True)) is TopicStatus.STRONG


def test_two_or_three_attempts_is_completed():
    assert classify_mission(Mission(day=8, passed=True, attempts=2)) is TopicStatus.COMPLETED
    assert classify_mission(Mission(day=8, passed=True, attempts=3)) is TopicStatus.COMPLETED


def test_four_or_more_attempts_needs_probe():
    assert classify_mission(Mission(day=12, passed=True, attempts=4)) is TopicStatus.NEEDS_PROBE
    assert classify_mission(Mission(day=12, passed=True, attempts=5)) is TopicStatus.NEEDS_PROBE


def test_failed_mission():
    assert classify_mission(Mission(day=10, passed=False, attempts=3)) is TopicStatus.FAILED


def test_skipped_mission():
    # A skipped mission has no `attempts` key at all.
    assert classify_mission(Mission(day=29, skipped=True)) is TopicStatus.SKIPPED


def test_skipped_wins_over_everything():
    assert classify_mission(Mission(day=29, skipped=True, passed=True)) is TopicStatus.SKIPPED


def test_profile_buckets_days_correctly(sarah, curriculum):
    profile = build_profile(sarah, curriculum)

    assert profile.candidateId == "CAND-001"
    assert profile.roleArchetype == "data_engineer"
    # Day 7 / 8 / 16 / 31 were first-attempt passes.
    assert {7, 8, 16, 31}.issubset(set(profile.strongDays))
    # Day 12 took four attempts.
    assert 12 in profile.probeDays
    # Day 29 was skipped and must never be treated as known.
    assert profile.skippedDays == [29]
    assert 29 not in profile.strongDays + profile.completedDays + profile.probeDays


def test_profile_enriches_topics_from_curriculum(sarah, curriculum):
    profile = build_profile(sarah, curriculum)
    day10 = profile.topic_for_day(10)

    assert day10 is not None
    # candidates.json says "Retrieval & Matching Engine"; the curriculum is
    # authoritative and says "The Retrieval & Matching Engine".
    assert day10.title == "The Retrieval & Matching Engine"
    assert day10.objectives, "objectives must come from the curriculum record"
    assert "ChromaDB" in day10.tools


def test_first_try_ratio(sarah, curriculum):
    profile = build_profile(sarah, curriculum)
    # signals: missionsFirstTry 20 / missionsCompleted 30
    assert profile.firstTryRatio == round(20 / 30, 3)


def test_empty_candidate_does_not_crash(curriculum):
    profile = build_profile(Candidate(), curriculum)
    assert profile.topics == []
    assert profile.firstTryRatio == 0.0


class TestRoleClassification:
    def test_known_roles(self):
        assert classify_role("Senior Data Engineer").key == "data_engineer"
        assert classify_role("Backend Software Engineer").key == "backend"
        assert classify_role("AI Engineer").key == "ai_engineer"
        assert classify_role("DevOps Engineer").key == "devops"
        assert classify_role("Distinguished Engineer").key == "architect"
        assert classify_role("Principal Architect").key == "architect"
        assert classify_role("Business Analyst").key == "non_technical"
        assert classify_role("UX Researcher").key == "non_technical"
        assert classify_role("Marketing Manager").key == "non_technical"
        assert classify_role("Computer Science Intern").key == "junior_dev"

    def test_unknown_role_falls_back(self):
        assert classify_role("Chief Vibes Officer").key == "generalist"
        assert classify_role("").key == "generalist"
