"""The interview state machine.

    start   -> profile -> plan -> opening question
    turn    -> evaluate -> evidence/memory/competency -> difficulty
            -> action -> next question   (or FINISH -> feedback)

Everything the spec guarantees is enforced here in ordinary Python. The LLM
is called only for semantic work: phrasing questions, judging answers and
wording feedback.
"""

from __future__ import annotations

from ..config import get_settings
from ..curriculum.loader import CurriculumIndex, get_curriculum
from ..llm.provider import LLMProvider, get_provider
from ..logging_utils import log_event
from ..models.api import Feedback, InterviewResponse
from ..models.candidate import Candidate
from ..models.interview import InterviewAction, InterviewState, InterviewTurn
from . import competency, coverage, evaluator, feedback as feedback_mod, memory, policy
from .planner import build_plan, starting_difficulty
from .question_generator import generate_question
from .store import SessionStore, sessions

CLOSING_LINE = "Interview completed."


class InterviewError(Exception):
    """Raised for client-visible, sanitised failures."""

    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.message = message


class InterviewService:
    def __init__(
        self,
        store: SessionStore | None = None,
        index: CurriculumIndex | None = None,
        provider: LLMProvider | None = None,
    ) -> None:
        self._store = store or sessions
        self._index = index or get_curriculum()
        self._provider_override = provider

    @property
    def provider(self) -> LLMProvider:
        return self._provider_override or get_provider()

    # -- entry point -----------------------------------------------------

    def handle(
        self,
        session_id: str,
        candidate: Candidate | None,
        message: str | None,
    ) -> InterviewResponse:
        settings = get_settings()

        if message is not None and len(message) > settings.max_message_chars:
            raise InterviewError(
                400,
                f"message exceeds the maximum length of {settings.max_message_chars} characters",
            )

        existing = self._store.get(session_id)

        if existing is None:
            if candidate is None:
                raise InterviewError(
                    404,
                    "unknown sessionId - send the candidate object to start an interview",
                )
            return self.start(session_id, candidate)

        # A repeated start request replays the opening question instead of
        # silently resetting an interview that is already underway.
        if message is None:
            if candidate is not None:
                return InterviewResponse(reply=existing.openingReply, done=False)
            raise InterviewError(400, "message is required for an active session")

        return self.turn(existing, message)

    # -- start -----------------------------------------------------------

    def start(self, session_id: str, candidate: Candidate) -> InterviewResponse:
        from ..candidates.profiler import build_profile

        settings = get_settings()
        profile = build_profile(candidate, self._index)
        plan = build_plan(profile, self._index, min_days=settings.min_curriculum_days)

        if not plan:
            raise InterviewError(400, "candidate has no interviewable curriculum history")

        state = InterviewState(
            sessionId=session_id,
            candidate=candidate,
            candidateProfile=profile,
            plan=plan,
            difficulty=starting_difficulty(profile),
        )

        first = plan[0]
        day_entry = self._index.get(first.day)
        if day_entry is None:  # pragma: no cover - planner only emits real days
            raise InterviewError(500, "interview planning failed")

        question = generate_question(
            state=state,
            day=day_entry,
            action=InterviewAction.SWITCH_TOPIC,
            difficulty=first.targetDepth,
            provider=self.provider,
            is_opening=True,
        )

        coverage.record_question(
            state,
            question=question.question,
            day=day_entry.day,
            concept_key=question.conceptKey,
            question_type=question.questionType,
        )
        state.difficulty = first.targetDepth
        state.openingReply = question.question
        state.lastAction = InterviewAction.SWITCH_TOPIC
        self._store.put(state)

        log_event(
            "interview_started",
            sessionId=session_id,
            candidateId=profile.candidateId,
            roleArchetype=profile.roleArchetype,
            difficulty=state.difficulty.value,
            curriculumDay=day_entry.day,
            plannedDays=[t.day for t in plan],
        )
        return InterviewResponse(reply=question.question, done=False)

    # -- conversation turn ------------------------------------------------

    def turn(self, state: InterviewState, message: str) -> InterviewResponse:
        # Completed sessions replay their final result: repeated or duplicated
        # requests must stay consistent for an automated evaluator.
        if state.status == "completed":
            return InterviewResponse(
                reply=CLOSING_LINE,
                done=True,
                feedback=Feedback.model_validate(state.finalFeedback or {}),
            )

        coverage.record_answer(state, message)

        asked = state.last_question()
        question_text = asked.content if asked else ""
        day_number = (asked.day if asked else None) or state.currentDay or state.plan[0].day
        day_entry = self._index.get(day_number) or self._index.get(state.plan[0].day)
        assert day_entry is not None  # planner only ever emits real curriculum days

        evaluation = evaluator.evaluate_answer(
            state=state,
            day=day_entry,
            question=question_text,
            answer=message,
            provider=self.provider,
        )

        evaluator.record_evidence(state, day_entry, evaluation)
        memory.record_claims(state, evaluation)
        memory.update_context_summary(state, evaluation)
        competency.update_competencies(
            state.assessment, evaluation, asked.questionType if asked else None
        )

        previous_difficulty = state.difficulty
        state.difficulty = policy.adapt_difficulty(state.difficulty, evaluation)

        action = policy.select_action(state, evaluation, self._index)

        if action is InterviewAction.FINISH:
            return self._finish(state)

        next_day_number = policy.resolve_day(state, action, self._index)
        next_day = self._index.get(next_day_number) or day_entry

        claim_text: str | None = None
        if action is InterviewAction.REVISIT_EARLIER_CLAIM:
            claim = memory.pending_claim(state)
            if claim is not None:
                claim_text = claim.claim
                memory.mark_revisited(state, claim)
                state.revisitCount += 1
            else:  # nothing to revisit after all
                action = InterviewAction.PROBE_DEEPER

        cross_day = None
        if (
            action is InterviewAction.SWITCH_TOPIC
            and not state.crossTopicAsked
            and state.substantiveQuestionCount >= 4
            and state.distinctDaysCovered >= 2
        ):
            partner = coverage.cross_topic_partner(state, next_day.day)
            if partner is not None:
                cross_day = self._index.get(partner)
                state.crossTopicAsked = cross_day is not None

        if action is InterviewAction.SWITCH_TOPIC and next_day.day != state.currentDay:
            log_event(
                "topic_switched",
                sessionId=state.sessionId,
                fromDay=state.currentDay,
                curriculumDay=next_day.day,
            )

        question = generate_question(
            state=state,
            day=next_day,
            action=action,
            difficulty=state.difficulty,
            provider=self.provider,
            claim=claim_text,
            cross_topic_day=cross_day,
        )

        coverage.record_question(
            state,
            question=question.question,
            day=next_day.day,
            concept_key=question.conceptKey,
            question_type=question.questionType,
        )
        policy.update_followup_depth(state, action)
        state.lastAction = action
        self._store.put(state)

        if state.difficulty is not previous_difficulty:
            log_event(
                "difficulty_adjusted",
                sessionId=state.sessionId,
                **{"from": previous_difficulty.value, "to": state.difficulty.value},
            )

        return InterviewResponse(reply=question.question, done=False)

    # -- completion -------------------------------------------------------

    def _finish(self, state: InterviewState) -> InterviewResponse:
        # Belt and braces: the gate is also checked at the point of finishing.
        if not coverage.minimums_met(state):  # pragma: no cover - policy prevents this
            raise InterviewError(500, "interview cannot complete before requirements are met")

        result = feedback_mod.generate_feedback(state, self.provider)
        state.finalFeedback = result.model_dump()
        state.status = "completed"

        state.transcript.append(
            InterviewTurn(
                index=len(state.transcript),
                role="interviewer",
                content=CLOSING_LINE,
                substantive=False,
            )
        )
        self._store.put(state)

        log_event(
            "interview_completed",
            sessionId=state.sessionId,
            candidateId=state.candidateProfile.candidateId,
            questionCount=state.substantiveQuestionCount,
            daysCovered=sorted(set(state.coveredDays)),
            competency=state.assessment.summary(),
        )
        return InterviewResponse(reply=CLOSING_LINE, done=True, feedback=result)


service = InterviewService()


# Convenience for tests: reset global state between cases.
def reset_state() -> None:
    sessions.clear()
