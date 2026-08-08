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


def _mount_frontend() -> None:
    """Serve the built React app from the API process, if it has been built.

    This lets the whole project deploy to ONE URL: `/api/*` and `/health` are
    handled by the routes registered above (Starlette matches routes in
    registration order, so the API always wins), and everything else falls
    through to the SPA. Locally the Vite dev server is used instead and this
    mount simply does not exist, so nothing changes for development.
    """
    from fastapi.staticfiles import StaticFiles

    from .config import REPO_ROOT

    dist = REPO_ROOT / "frontend" / "dist"
    if not (dist / "index.html").exists():
        log_event("frontend_not_mounted", reason="no build found", path=str(dist))
        return

    app.mount("/", StaticFiles(directory=str(dist), html=True), name="frontend")
    log_event("frontend_mounted", path=str(dist))


_mount_frontend()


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
