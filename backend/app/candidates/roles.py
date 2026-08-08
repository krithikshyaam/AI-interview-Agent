"""Professional-background archetypes.

Role affects the FRAMING and DEPTH of questions, never the curriculum
grounding: we still only ask about days the candidate actually completed.
Matching is keyword based and ordered - the first match wins.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class RoleArchetype:
    key: str
    label: str
    # Curriculum days this background makes especially worth probing.
    priorityDays: tuple[int, ...]
    # Short instruction injected into the question-generation prompt.
    framing: str
    # Baseline depth nudge applied on top of experience/signal heuristics.
    depthBias: int = 0
    keywords: tuple[str, ...] = field(default_factory=tuple)


ARCHETYPES: tuple[RoleArchetype, ...] = (
    RoleArchetype(
        key="architect",
        label="Architect / Distinguished Engineer",
        priorityDays=(10, 14, 22, 24, 26, 28, 30, 31),
        framing=(
            "This candidate is a senior architect. Favour architecture trade-offs, "
            "system boundaries, operational complexity, failure modes, build-vs-buy, "
            "and when NOT to use a technology. Avoid definitional questions entirely."
        ),
        depthBias=1,
        keywords=("architect", "distinguished", "principal", "staff engineer", "cto", "fellow"),
    ),
    RoleArchetype(
        key="devops",
        label="DevOps / Platform Engineer",
        priorityDays=(24, 26, 27, 28, 29, 30),
        framing=(
            "This candidate is an infrastructure/operations engineer. Favour containerisation, "
            "Kubernetes, health and readiness checks, observability, scaling, deployment, "
            "rate limits and failure recovery - but tie each one to the AI system specifically."
        ),
        depthBias=0,
        keywords=("devops", "sre", "site reliability", "platform engineer", "infrastructure", "it support", "systems administrator"),
    ),
    RoleArchetype(
        key="data_engineer",
        label="Data Engineer",
        priorityDays=(4, 5, 6, 7, 8, 9, 10, 20, 26),
        framing=(
            "This candidate is a data engineer. Favour ingestion and chunking pipelines, "
            "metadata design, indexing, SQL versus vector retrieval, data quality, "
            "freshness/reindexing, and behaviour at scale."
        ),
        depthBias=0,
        keywords=("data engineer", "data scientist", "analytics engineer", "database", "etl"),
    ),
    RoleArchetype(
        key="ai_engineer",
        label="AI / ML Engineer",
        priorityDays=(7, 10, 11, 12, 13, 21, 22, 23, 25),
        framing=(
            "This candidate is an AI engineer. Favour embeddings, retrieval quality, RAG "
            "failure modes, prompting strategy, agent design, MCP, and evaluation "
            "methodology. Push quickly past definitions into trade-offs."
        ),
        depthBias=1,
        keywords=("ai engineer", "ml engineer", "machine learning", "nlp", "research engineer", "llm"),
    ),
    RoleArchetype(
        key="backend",
        label="Backend / Software Engineer",
        priorityDays=(13, 16, 18, 20, 24, 26, 27),
        framing=(
            "This candidate is a backend engineer. Favour API design, session and state "
            "handling, structured outputs, function calling, orchestration, retries, "
            "timeouts, latency and reliability."
        ),
        depthBias=0,
        keywords=(
            "backend", "software engineer", "developer", "mobile", "full stack",
            "fullstack", "legacy systems", "programmer",
        ),
    ),
    RoleArchetype(
        key="junior_dev",
        label="Early-career Developer",
        priorityDays=(3, 7, 8, 12, 16, 22),
        framing=(
            "This candidate is early in their career. Favour concrete implementation walk-throughs "
            "and reasoning about what they built, rather than enterprise architecture. "
            "Still expect real technical substance."
        ),
        depthBias=-1,
        keywords=("intern", "junior", "trainee", "student", "graduate", "apprentice"),
    ),
    RoleArchetype(
        key="non_technical",
        label="Business / UX / Marketing / HR background",
        priorityDays=(7, 8, 12, 17, 19, 22),
        framing=(
            "This candidate comes from a non-engineering background. Start conceptually and "
            "use plain language, but still require real technical understanding - how the "
            "pieces fit together, why a choice was made, what breaks. Do not assume "
            "hands-on implementation experience or use unexplained jargon."
        ),
        depthBias=-1,
        keywords=(
            "analyst", "marketing", "hr ", "human resources", "ux", "researcher",
            "designer", "product manager", "business", "sales", "operations manager",
        ),
    ),
)

GENERALIST = RoleArchetype(
    key="generalist",
    label="Technology Professional",
    priorityDays=(7, 10, 12, 16, 22, 28),
    framing=(
        "Favour a balanced mix of implementation, trade-off and scenario questions "
        "grounded in what the candidate actually built."
    ),
    depthBias=0,
)


def classify_role(job_role: str) -> RoleArchetype:
    """Map a free-text job title onto an interview archetype."""
    text = f" {(job_role or '').lower().strip()} "
    for archetype in ARCHETYPES:
        for keyword in archetype.keywords:
            if keyword in text:
                return archetype
    return GENERALIST


def get_archetype(key: str) -> RoleArchetype:
    for archetype in ARCHETYPES:
        if archetype.key == key:
            return archetype
    return GENERALIST
