"""FastAPI application entry point."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .api.interview import router as interview_router
from .config import get_settings
from .logging_utils import log_event

settings = get_settings()

app = FastAPI(
    title="AI Interview Agent",
    version="1.0.0",
    description=(
        "Conducts adaptive, curriculum-grounded technical interviews for "
        "graduates of the 31-day AI Cohort."
    ),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

app.include_router(interview_router)


@app.exception_handler(RequestValidationError)
async def validation_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    """Return a sanitised 400 rather than FastAPI's verbose 422 body."""
    fields = sorted({".".join(str(p) for p in e.get("loc", [])[1:]) for e in exc.errors()})
    log_event("invalid_request", fields=fields)
    return JSONResponse(
        status_code=400,
        content={"detail": f"invalid request body; check: {', '.join(fields) or 'payload'}"},
    )


@app.on_event("startup")
def on_startup() -> None:
    from .curriculum.loader import get_curriculum
    from .llm.provider import get_provider

    index = get_curriculum()
    provider = get_provider()
    log_event(
        "service_started",
        cohort=index.cohort,
        curriculumDays=len(index.by_day),
        llmProvider=provider.name,
        llmAvailable=provider.available,
        minQuestions=settings.min_substantive_questions,
        minDays=settings.min_curriculum_days,
    )


if __name__ == "__main__":  # pragma: no cover
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        reload=False,
    )
