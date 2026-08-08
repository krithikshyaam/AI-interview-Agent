"""End-to-end simulated interviews against the deterministic mock provider.

This is the test that proves the headline guarantees:
  >= 8 substantive questions, >= 4 distinct curriculum days, done=true,
  and feedback in exactly the required shape.
"""

from __future__ import annotations

import pytest

from tests.answers import ANSWERS

MAX_TURNS = 30


def run_interview(client, candidate: dict, session_id: str) -> dict:
    """Drive a whole interview through the public HTTP API."""
    res = client.post(
        "/api/interview", json={"sessionId": session_id, "candidate": candidate}
    )
    assert res.status_code == 200
    body = res.json()

    replies = [body["reply"]]
    turns = 0

    while not body["done"]:
        assert turns < MAX_TURNS, "interview did not terminate"
        answer = ANSWERS[turns % len(ANSWERS)]
        res = client.post(
            "/api/interview", json={"sessionId": session_id, "message": answer}
        )
        assert res.status_code == 200
        body = res.json()
        replies.append(body["reply"])
        turns += 1

    return {"final": body, "replies": replies, "turns": turns}


class TestFullInterview:
    def test_reaches_minimums_and_returns_feedback(self, client, candidate_by_id):
        result = run_interview(client, candidate_by_id("CAND-001"), "full-1")
        final = result["final"]

        assert final["done"] is True
        assert final["reply"] == "Interview completed."
        assert "feedback" in final

        from app.interview.store import sessions

        state = sessions.get("full-1")
        assert state.substantiveQuestionCount >= 8
        assert len(set(state.coveredDays)) >= 4
        assert state.status == "completed"

    def test_feedback_uses_the_exact_public_schema(self, client, candidate_by_id):
        feedback = run_interview(client, candidate_by_id("CAND-001"), "full-2")["final"][
            "feedback"
        ]

        assert set(feedback) == {"summary", "strengths", "gaps", "next"}
        assert isinstance(feedback["summary"], str) and feedback["summary"].strip()
        for key in ("strengths", "gaps", "next"):
            assert isinstance(feedback[key], list)
            assert feedback[key], f"{key} must not be empty"
            assert all(isinstance(item, str) and item.strip() for item in feedback[key])

        # Forbidden alternative names must never appear.
        for wrong in ("overallAssessment", "improvementAreas", "recommendations",
                      "nextSteps", "topicScores"):
            assert wrong not in feedback

    def test_feedback_is_absent_until_the_interview_ends(self, client, candidate_by_id):
        client.post(
            "/api/interview",
            json={"sessionId": "full-3", "candidate": candidate_by_id("CAND-001")},
        )
        for _ in range(3):
            body = client.post(
                "/api/interview", json={"sessionId": "full-3", "message": ANSWERS[0]}
            ).json()
            assert body["done"] is False
            assert "feedback" not in body

    def test_interview_cannot_finish_early(self, client, candidate_by_id):
        """Even if the candidate answers perfectly, code enforces the minimum."""
        client.post(
            "/api/interview",
            json={"sessionId": "early-1", "candidate": candidate_by_id("CAND-003")},
        )
        for i in range(6):
            body = client.post(
                "/api/interview",
                json={"sessionId": "early-1", "message": ANSWERS[i % len(ANSWERS)]},
            ).json()
            assert body["done"] is False, f"finished early at answer {i + 1}"

    def test_context_survives_many_turns(self, client, candidate_by_id):
        run_interview(client, candidate_by_id("CAND-001"), "ctx-1")

        from app.interview.store import sessions

        state = sessions.get("ctx-1")
        # One turn per question plus one per answer, plus the closing line.
        assert len(state.transcript) >= state.substantiveQuestionCount * 2
        assert state.candidateProfile.candidateId == "CAND-001"
        assert state.startedAt

    def test_completed_session_replays_its_result(self, client, candidate_by_id):
        result = run_interview(client, candidate_by_id("CAND-001"), "replay-1")
        again = client.post(
            "/api/interview", json={"sessionId": "replay-1", "message": "anything"}
        ).json()

        assert again["done"] is True
        assert again["feedback"] == result["final"]["feedback"]

    @pytest.mark.parametrize(
        "candidate_id",
        ["CAND-001", "CAND-003", "CAND-005", "CAND-008", "CAND-010", "CAND-011",
         "CAND-014", "CAND-016", "CAND-018", "CAND-020"],
    )
    def test_every_candidate_profile_completes(self, client, candidate_by_id, candidate_id):
        """Includes the hardest cases: mostly-skipped, failed-mission and
        non-technical candidates."""
        result = run_interview(client, candidate_by_id(candidate_id), f"all-{candidate_id}")
        assert result["final"]["done"] is True

        from app.interview.store import sessions

        state = sessions.get(f"all-{candidate_id}")
        assert state.substantiveQuestionCount >= 8
        assert len(set(state.coveredDays)) >= 4
        # A skipped day must never be interviewed on.
        assert not (set(state.coveredDays) & set(state.candidateProfile.skippedDays))

    def test_questions_are_not_repeated_verbatim(self, client, candidate_by_id):
        result = run_interview(client, candidate_by_id("CAND-005"), "uniq-1")
        questions = [r for r in result["replies"] if r != "Interview completed."]
        assert len(set(questions)) == len(questions), "a question was asked twice"

    def test_coverage_spans_multiple_modules(self, client, candidate_by_id):
        run_interview(client, candidate_by_id("CAND-001"), "mod-1")

        from app.curriculum.loader import get_curriculum
        from app.interview.store import sessions

        index = get_curriculum()
        state = sessions.get("mod-1")
        modules = {index.module_title(d) for d in set(state.coveredDays)}
        assert len(modules) >= 3, f"interview stayed too narrow: {modules}"


class TestPersonalisation:
    def test_different_roles_get_different_interviews(self, client, candidate_by_id):
        run_interview(client, candidate_by_id("CAND-005"), "p-devops")   # DevOps
        run_interview(client, candidate_by_id("CAND-003"), "p-ai")       # AI Engineer

        from app.interview.store import sessions

        devops = set(sessions.get("p-devops").coveredDays)
        ai = set(sessions.get("p-ai").coveredDays)
        assert devops != ai

    def test_skipped_topics_are_never_claimed_as_completed(self, client, candidate_by_id):
        # CAND-006 skipped Days 27 and 28.
        result = run_interview(client, candidate_by_id("CAND-006"), "skip-1")
        transcript = " ".join(result["replies"]).lower()
        for phrase in ("you completed", "you passed", "you skipped", "attempts"):
            assert phrase not in transcript


class TestModelFailureResilience:
    def test_interview_completes_with_no_llm_at_all(self, client, candidate_by_id, monkeypatch):
        """A total provider outage must degrade, not crash."""
        from app.llm.provider import NullProvider
        import app.llm.provider as provider_module

        monkeypatch.setattr(provider_module, "_provider", NullProvider())

        result = run_interview(client, candidate_by_id("CAND-001"), "null-1")
        final = result["final"]

        assert final["done"] is True
        assert set(final["feedback"]) == {"summary", "strengths", "gaps", "next"}

        from app.interview.store import sessions

        state = sessions.get("null-1")
        assert state.substantiveQuestionCount >= 8
        assert len(set(state.coveredDays)) >= 4

    def test_malformed_model_output_falls_back(self, client, candidate_by_id, monkeypatch):
        """Garbage from the model must not end the session."""
        import app.llm.provider as provider_module
        from app.llm.provider import LLMProvider

        class GarbageProvider(LLMProvider):
            name = "garbage"
            available = True

            def _chat(self, messages, **kwargs):  # noqa: ANN001
                return "I am not JSON at all."

        monkeypatch.setattr(provider_module, "_provider", GarbageProvider())

        result = run_interview(client, candidate_by_id("CAND-001"), "garbage-1")
        assert result["final"]["done"] is True

        from app.interview.store import sessions

        assert sessions.get("garbage-1").substantiveQuestionCount >= 8
