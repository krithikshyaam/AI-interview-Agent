"""Interview planning.

Produces TARGETS, not questions. Actual questions are generated at the moment
they are asked, so they can react to what the candidate just said.

Eligibility ladder - guarantees we can always reach the 4-distinct-day
requirement even for a candidate who skipped most of the cohort:

  tier 1  passed days (strong / completed / needs_probe)
  tier 2  failed days          (foundational probing only, never "you built")
  tier 3  other days in modules the candidate actually touched
  tier 4  core AI days from the curriculum

Only tier 1 is ever treated as "you built this". Tiers 2-4 are asked as
conceptual questions.
"""

from __future__ import annotations

from ..candidates.roles import get_archetype
from ..curriculum.loader import CurriculumIndex
from ..logging_utils import log_event
from ..models.interview import (
    CandidateKnowledgeProfile,
    Difficulty,
    InterviewTarget,
    TopicStatus,
)

# Days that carry the most AI-engineering signal, weighted for question value.
CORE_AI_DAYS: dict[int, int] = {
    7: 5, 8: 4, 9: 4, 10: 6, 11: 6, 12: 5, 13: 5,
    14: 3, 15: 3, 20: 5, 21: 5, 22: 5, 23: 5, 24: 5,
    25: 5, 26: 4, 27: 4, 28: 3, 29: 3, 30: 3, 31: 4,
}

STATUS_WEIGHT: dict[TopicStatus, int] = {
    TopicStatus.STRONG: 6,        # they know it - push hard, best signal
    TopicStatus.COMPLETED: 5,
    TopicStatus.NEEDS_PROBE: 7,   # passed late: worth verifying, silently
    TopicStatus.FAILED: 2,        # cautious foundational probing
    TopicStatus.SKIPPED: -100,    # never expected knowledge
}


def _target_depth(
    profile: CandidateKnowledgeProfile, status: TopicStatus, base: Difficulty
) -> Difficulty:
    if status is TopicStatus.STRONG:
        return base.step(+1)
    if status in (TopicStatus.NEEDS_PROBE, TopicStatus.FAILED):
        return base.step(-1)
    return base


def starting_difficulty(profile: CandidateKnowledgeProfile) -> Difficulty:
    """Opening difficulty from experience, role and cohort signals."""
    archetype = get_archetype(profile.roleArchetype)

    score = 0
    if profile.yearsExperience >= 12:
        score += 2
    elif profile.yearsExperience >= 6:
        score += 1
    elif profile.yearsExperience <= 1:
        score -= 1

    if profile.firstTryRatio >= 0.75:
        score += 2
    elif profile.firstTryRatio >= 0.45:
        score += 1
    elif profile.firstTryRatio <= 0.15:
        score -= 1

    if profile.engagement >= 0.85:
        score += 1

    if profile.failedDays:
        score -= 1
    if len(profile.skippedDays) >= 4:
        score -= 1

    score += archetype.depthBias

    if score >= 4:
        return Difficulty.ADVANCED
    if score >= 1:
        return Difficulty.INTERMEDIATE
    return Difficulty.FOUNDATION


def eligible_days(
    profile: CandidateKnowledgeProfile, index: CurriculumIndex, minimum: int
) -> list[int]:
    """Days we are allowed to ask about, widened until we have enough."""
    skipped = set(profile.skippedDays)

    tier1 = [
        t.day
        for t in profile.topics
        if t.status in (TopicStatus.STRONG, TopicStatus.COMPLETED, TopicStatus.NEEDS_PROBE)
        and index.get(t.day) is not None
    ]
    if len(tier1) >= minimum:
        return tier1

    days = list(tier1)

    tier2 = [d for d in profile.failedDays if index.get(d) and d not in days]
    days.extend(tier2)
    if len(days) >= minimum:
        return days

    touched_modules = {index.module_title(d) for d in days} - {""}
    tier3 = [
        d
        for d in index.all_days
        if index.module_title(d) in touched_modules and d not in days and d not in skipped
    ]
    days.extend(sorted(tier3, key=lambda d: -CORE_AI_DAYS.get(d, 0)))
    if len(days) >= minimum:
        return days

    tier4 = [
        d
        for d in sorted(CORE_AI_DAYS, key=lambda d: -CORE_AI_DAYS[d])
        if index.get(d) and d not in days and d not in skipped
    ]
    days.extend(tier4)
    return days


def score_day(
    day: int, profile: CandidateKnowledgeProfile, index: CurriculumIndex
) -> int:
    """Higher score = better interview material for THIS candidate."""
    archetype = get_archetype(profile.roleArchetype)
    topic = profile.topic_for_day(day)

    score = STATUS_WEIGHT[topic.status] if topic else 1
    score += CORE_AI_DAYS.get(day, 0)

    if day in archetype.priorityDays:
        score += 4

    entry = index.get(day)
    if entry and entry.type.upper() in ("SHIP_IT", "AI_CORE"):
        score += 2
    if entry and entry.type.upper() == "CAPSTONE":
        score += 1  # good closer, not a good opener
    if entry and entry.type.upper() == "SETUP":
        score -= 8  # environment setup is thin interview material: last resort

    return score


def build_plan(
    profile: CandidateKnowledgeProfile,
    index: CurriculumIndex,
    *,
    min_days: int,
    target_count: int = 6,
) -> list[InterviewTarget]:
    """Ordered curriculum targets covering breadth across modules."""
    base = starting_difficulty(profile)
    # Ask for more days than we strictly need: slack gives the planner room to
    # avoid thin material (SETUP days) and leaves headroom for topic switches
    # late in the interview.
    candidates = eligible_days(profile, index, minimum=min_days + 3)

    ranked = sorted(candidates, key=lambda d: (-score_day(d, profile, index), d))

    # Environment-setup days make weak interview material. Drop them entirely
    # unless we would fall below the required day coverage without them.
    def is_setup(d: int) -> bool:
        entry = index.get(d)
        return bool(entry and entry.type.upper() == "SETUP")

    non_setup = [d for d in ranked if not is_setup(d)]
    if len(non_setup) >= min_days:
        ranked = non_setup

    # Spread across modules so the interview does not sit in one area.
    chosen: list[int] = []
    used_modules: set[str] = set()
    for day in ranked:
        module = index.module_title(day)
        if module and module in used_modules:
            continue
        chosen.append(day)
        used_modules.add(module)
        if len(chosen) >= target_count:
            break
    for day in ranked:  # top up if module spreading was too strict
        if len(chosen) >= target_count:
            break
        if day not in chosen:
            chosen.append(day)

    # Capstone-type days make better closers than openers.
    def is_capstone(d: int) -> bool:
        entry = index.get(d)
        return bool(entry and entry.type.upper() == "CAPSTONE")

    chosen.sort(key=is_capstone)

    targets: list[InterviewTarget] = []
    for day in chosen:
        topic = profile.topic_for_day(day)
        status = topic.status if topic else TopicStatus.COMPLETED
        entry = index.get(day)
        targets.append(
            InterviewTarget(
                day=day,
                topic=entry.title if entry else f"Day {day}",
                targetDepth=_target_depth(profile, status, base),
                rationale=(
                    f"status={status.value}; module={index.module_title(day)}; "
                    f"score={score_day(day, profile, index)}"
                ),
            )
        )

    log_event(
        "interview_plan_created",
        candidateId=profile.candidateId,
        roleArchetype=profile.roleArchetype,
        startingDifficulty=base.value,
        targets=[{"day": t.day, "depth": t.targetDepth.value} for t in targets],
    )
    return targets
