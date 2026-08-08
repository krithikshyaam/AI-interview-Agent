"""Turns a raw candidate object into a normalised knowledge profile.

This is deterministic on purpose: parsing candidate data is not a semantic
task, and the interview must not depend on a model to decide what the
candidate did or did not complete.

Signal interpretation (interview-planning heuristics, NOT grades):

    passed & attempts <= 1   -> strong        (probe hard, escalate fast)
    passed & attempts 2-3    -> completed     (normal depth)
    passed & attempts >= 4   -> needs_probe   (verify understanding gently)
    passed == false          -> failed        (foundational probing only)
    skipped                  -> skipped       (never treated as known)

Attempt counts influence strategy silently. They are never mentioned to the
candidate - see `prompts/interviewer.py`.
"""

from __future__ import annotations

from ..curriculum.loader import CurriculumIndex
from ..curriculum.mapper import resolved_title
from ..logging_utils import log_event
from ..models.candidate import Candidate, Mission
from ..models.interview import (
    CandidateKnowledgeProfile,
    CandidateTopic,
    TopicStatus,
)
from .roles import classify_role

STRONG_MAX_ATTEMPTS = 1
COMPLETED_MAX_ATTEMPTS = 3


def classify_mission(mission: Mission) -> TopicStatus:
    """Normalise one mission entry into a single status."""
    if mission.skipped is True:
        return TopicStatus.SKIPPED
    if mission.passed is False:
        return TopicStatus.FAILED
    if mission.passed is True:
        attempts = mission.attempts
        if attempts is None or attempts <= STRONG_MAX_ATTEMPTS:
            return TopicStatus.STRONG
        if attempts <= COMPLETED_MAX_ATTEMPTS:
            return TopicStatus.COMPLETED
        return TopicStatus.NEEDS_PROBE
    # Neither passed nor skipped stated: present but unverified.
    return TopicStatus.COMPLETED


def build_profile(
    candidate: Candidate, index: CurriculumIndex
) -> CandidateKnowledgeProfile:
    """Build the internal knowledge profile used for all interview planning."""
    member = candidate.member
    archetype = classify_role(member.jobRole)

    topics: list[CandidateTopic] = []
    seen_days: set[int] = set()

    for mission in candidate.missions:
        if mission.day in seen_days:
            continue  # defensive: ignore duplicate day entries
        seen_days.add(mission.day)

        entry = index.get(mission.day)
        topics.append(
            CandidateTopic(
                day=mission.day,
                title=resolved_title(mission, index),
                curriculumType=entry.type if entry else "",
                tools=list(entry.tools) if entry else [],
                objectives=list(entry.objectives) if entry else [],
                status=classify_mission(mission),
                attempts=mission.attempts,
            )
        )

    topics.sort(key=lambda t: t.day)

    def days_with(status: TopicStatus) -> list[int]:
        return [t.day for t in topics if t.status is status]

    signals = candidate.signals
    completed = signals.missionsCompleted or 0
    first_try = signals.missionsFirstTry or 0
    commit_days = signals.commitDays or 0

    profile = CandidateKnowledgeProfile(
        candidateId=member.id,
        name=member.name,
        jobRole=member.jobRole,
        yearsExperience=member.yearsExperience,
        education=member.education,
        roleArchetype=archetype.key,
        topics=topics,
        strongDays=days_with(TopicStatus.STRONG),
        completedDays=days_with(TopicStatus.COMPLETED),
        probeDays=days_with(TopicStatus.NEEDS_PROBE),
        failedDays=days_with(TopicStatus.FAILED),
        skippedDays=days_with(TopicStatus.SKIPPED),
        firstTryRatio=round(first_try / completed, 3) if completed else 0.0,
        engagement=round(min(commit_days / 31.0, 1.0), 3),
    )

    log_event(
        "candidate_profile_created",
        candidateId=profile.candidateId,
        roleArchetype=profile.roleArchetype,
        strongDays=profile.strongDays,
        probeDays=profile.probeDays,
        failedDays=profile.failedDays,
        skippedDays=profile.skippedDays,
        firstTryRatio=profile.firstTryRatio,
    )
    return profile
