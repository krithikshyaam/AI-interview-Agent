"""HTTP layer.

Exactly one required endpoint, per technical-spec.md:

    POST /api/interview

`GET /health` and `GET /api/candidates` are additive conveniences for
deployment and for the demo UI. Neither changes the required contract.
"""

from __future__ import annotations

import json

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from ..config import get_settings
from ..logging_utils import log_event
from ..models.api import InterviewRequest
from ..interview.service import InterviewError, service

router = APIRouter()


@router.post("/api/interview")
def interview(request: InterviewRequest) -> JSONResponse:
    """Single endpoint driving the whole interview.

    start        {"sessionId": "...", "candidate": {...}}
    conversation {"sessionId": "...", "message": "..."}
    """
    if request.candidate is None and request.message is None:
        raise HTTPException(
            status_code=400,
            detail="request must include either `candidate` (to start) or `message`",
        )

    try:
        response = service.handle(
            session_id=request.sessionId,
            candidate=request.candidate,
            message=request.message,
        )
    except InterviewError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    except Exception as exc:  # noqa: BLE001 - never leak a stack trace
        log_event(
            "unhandled_error",
            sessionId=request.sessionId,
            error=type(exc).__name__,
            detail=str(exc)[:300],
        )
        raise HTTPException(
            status_code=500, detail="interview service error"
        ) from exc

    return JSONResponse(content=response.to_payload())


@router.get("/health")
def health() -> dict:
    from ..curriculum.loader import get_curriculum
    from ..interview.store import sessions
    from ..llm.provider import get_provider

    index = get_curriculum()
    provider = get_provider()
    return {
        "status": "ok",
        "cohort": index.cohort,
        "curriculumDays": len(index.by_day),
        "llmProvider": provider.name,
        "llmAvailable": provider.available,
        "activeSessions": len(sessions),
    }


@router.get("/api/candidates")
def candidates() -> JSONResponse:
    """Serves the supplied candidate roster to the demo UI.

    The interview endpoint never reads this - it always takes the candidate
    object from the request body, so automated evaluation is unaffected.
    """
    path = get_settings().candidates_path
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="candidates.json not found") from exc
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=500, detail="candidates.json is malformed") from exc
    return JSONResponse(content=data)
