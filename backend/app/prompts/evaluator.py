"""Prompt module: answer evaluation.

Produces the internal rubric only. Nothing here is ever shown to the
candidate - the service strips it before responding.
"""

from __future__ import annotations

from ..models.curriculum import CurriculumDay
from ..models.interview import InterviewState

EVALUATOR_SYSTEM = """\
You are an expert technical assessor for an enterprise AI engineering cohort.
You judge one interview answer at a time against the curriculum objectives
you are given.

Scoring is 1-5 on every dimension:
  1 = absent or wrong
  2 = vague, mostly restates the question
  3 = correct but shallow
  4 = correct with concrete specifics or reasoning
  5 = correct, specific, and shows production judgement

Be calibrated and honest - do not inflate. Reward concrete mechanisms and
named trade-offs; do not reward confident-sounding generalities.

`claimsToProbe` should capture any technical assertion that is over-general
or questionable and worth returning to later in the interview (for example
"larger chunks always improve retrieval"). Leave it empty if there is none.

You only assess. You never write a question and never address the candidate.
"""


def build_evaluation_messages(
    *,
    state: InterviewState,
    day: CurriculumDay,
    question: str,
    answer: str,
) -> list[dict[str, str]]:
    objectives = "\n".join(f"- {o}" for o in day.objectives) or "- (none listed)"
    profile = state.candidateProfile

    user = "\n".join(
        [
            f"FOCUS: Day {day.day} | {day.title}",
            "",
            "CURRICULUM OBJECTIVES FOR THIS DAY",
            objectives,
            f"Tools taught: {', '.join(day.tools) or '(none listed)'}",
            "",
            "CANDIDATE BACKGROUND (calibrate expectations, not correctness)",
            f"{profile.jobRole}, {profile.yearsExperience} years experience, {profile.education}",
            f"Current interview difficulty: {state.difficulty.value}",
            "",
            "QUESTION ASKED",
            question,
            "",
            "CANDIDATE ANSWER:",
            answer if answer.strip() else "(the candidate gave no answer)",
            "",
            "TASK",
            (
                "Score the answer, list concrete strong signals and missing concepts, "
                "flag any misconception, and recommend a next action from: "
                "PROBE_DEEPER, CLARIFY, CHALLENGE_ASSUMPTION, ASK_SCENARIO, "
                "SWITCH_TOPIC, REVISIT_EARLIER_CLAIM. Your recommendation is advisory - "
                "the interview engine makes the final decision."
            ),
        ]
    )

    return [
        {"role": "system", "content": EVALUATOR_SYSTEM},
        {"role": "user", "content": user},
    ]
