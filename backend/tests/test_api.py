"""HTTP contract and robustness."""

from __future__ import annotations


def test_start_returns_reply_and_done_false(client, candidate_by_id):
    res = client.post(
        "/api/interview",
        json={"sessionId": "test-1", "candidate": candidate_by_id("CAND-001")},
    )
    assert res.status_code == 200

    body = res.json()
    assert set(body) == {"reply", "done"}
    assert isinstance(body["reply"], str) and body["reply"].strip()
    assert body["done"] is False
    # Personalised: the opening greets the candidate by name.
    assert "Sarah" in body["reply"]


def test_conversation_turn_uses_only_session_id(client, candidate_by_id):
    client.post(
        "/api/interview",
        json={"sessionId": "test-2", "candidate": candidate_by_id("CAND-001")},
    )
    res = client.post(
        "/api/interview",
        json={"sessionId": "test-2", "message": "We used Chroma with metadata filters."},
    )
    assert res.status_code == 200
    body = res.json()
    assert set(body) == {"reply", "done"}
    assert body["done"] is False


def test_session_state_is_isolated_per_session_id(client, candidate_by_id):
    client.post(
        "/api/interview",
        json={"sessionId": "sess-a", "candidate": candidate_by_id("CAND-001")},
    )
    client.post(
        "/api/interview",
        json={"sessionId": "sess-b", "candidate": candidate_by_id("CAND-005")},
    )

    from app.interview.store import sessions

    assert sessions.get("sess-a").candidateProfile.candidateId == "CAND-001"
    assert sessions.get("sess-b").candidateProfile.candidateId == "CAND-005"
    # The supplied id is used verbatim - we never mint a replacement.
    assert sessions.get("sess-a").sessionId == "sess-a"


def test_unknown_session_returns_404(client):
    res = client.post("/api/interview", json={"sessionId": "nope", "message": "hello"})
    assert res.status_code == 404
    assert "traceback" not in res.text.lower()


def test_missing_session_id_is_rejected(client):
    assert client.post("/api/interview", json={"message": "hi"}).status_code == 400


def test_empty_session_id_is_rejected(client, candidate_by_id):
    res = client.post(
        "/api/interview",
        json={"sessionId": "", "candidate": candidate_by_id("CAND-001")},
    )
    assert res.status_code == 400


def test_request_without_candidate_or_message_is_rejected(client):
    assert client.post("/api/interview", json={"sessionId": "x"}).status_code == 400


def test_malformed_candidate_is_rejected(client):
    res = client.post(
        "/api/interview",
        json={"sessionId": "bad-1", "candidate": {"member": "not-an-object"}},
    )
    assert res.status_code == 400


def test_candidate_with_no_missions_still_starts(client):
    res = client.post(
        "/api/interview",
        json={
            "sessionId": "empty-1",
            "candidate": {
                "member": {
                    "id": "CAND-X", "name": "Nia", "jobRole": "AI Engineer",
                    "yearsExperience": 2, "education": "BS",
                },
                "missions": [],
                "signals": {},
            },
        },
    )
    assert res.status_code == 200
    assert res.json()["done"] is False


def test_empty_answer_does_not_break_the_interview(client, candidate_by_id):
    client.post(
        "/api/interview",
        json={"sessionId": "empty-2", "candidate": candidate_by_id("CAND-001")},
    )
    res = client.post("/api/interview", json={"sessionId": "empty-2", "message": "   "})
    assert res.status_code == 200
    assert res.json()["done"] is False


def test_very_long_answer_is_rejected_cleanly(client, candidate_by_id):
    client.post(
        "/api/interview",
        json={"sessionId": "long-1", "candidate": candidate_by_id("CAND-001")},
    )
    res = client.post(
        "/api/interview", json={"sessionId": "long-1", "message": "x" * 25_000}
    )
    assert res.status_code == 400
    assert "maximum length" in res.json()["detail"]


def test_long_but_acceptable_answer_is_handled(client, candidate_by_id):
    client.post(
        "/api/interview",
        json={"sessionId": "long-2", "candidate": candidate_by_id("CAND-001")},
    )
    res = client.post(
        "/api/interview", json={"sessionId": "long-2", "message": "chunking. " * 800}
    )
    assert res.status_code == 200


def test_repeated_start_replays_opening_without_resetting(client, candidate_by_id):
    payload = {"sessionId": "dup-1", "candidate": candidate_by_id("CAND-001")}
    first = client.post("/api/interview", json=payload).json()
    client.post("/api/interview", json={"sessionId": "dup-1", "message": "an answer"})
    replay = client.post("/api/interview", json=payload).json()

    assert replay["reply"] == first["reply"]

    from app.interview.store import sessions

    # The in-flight interview was not thrown away.
    assert sessions.get("dup-1").substantiveQuestionCount >= 2


def test_response_never_leaks_internal_state(client, candidate_by_id):
    client.post(
        "/api/interview",
        json={"sessionId": "leak-1", "candidate": candidate_by_id("CAND-001")},
    )
    res = client.post(
        "/api/interview", json={"sessionId": "leak-1", "message": "We used Chroma."}
    ).json()

    assert set(res) == {"reply", "done"}
    lowered = res["reply"].lower()
    for forbidden in ("attempt", "correctness", "difficulty", "score", "skipped", "probe"):
        assert forbidden not in lowered


def test_health_endpoint(client):
    body = client.get("/health").json()
    assert body["status"] == "ok"
    assert body["curriculumDays"] == 31


def test_candidates_endpoint_serves_the_roster(client):
    body = client.get("/api/candidates").json()
    assert len(body["candidates"]) == 20
    assert body["candidates"][0]["member"]["id"] == "CAND-001"
