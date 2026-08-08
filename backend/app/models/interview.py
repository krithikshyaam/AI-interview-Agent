"""Internal interview state.

None of this is ever returned to the candidate. The public API only exposes
`reply`, `done` and the final `feedback`.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field

from .candidate import Candidate


# --------------------------------------------------------------------------
# Enumerations
# --------------------------------------------------------------------------

class TopicStatus(str, Enum):
    STRONG = "strong"
    COMPLETED = "completed"
    NEEDS_PROBE = "needs_probe"
    FAILED = "failed"
    SKIPPED = "skipped"


class Difficulty(str, Enum):
    FOUNDATION = "foundation"
    INTERMEDIATE = "intermediate"
    ADVANCED = "advanced"

    @property
    def rank(self) -> int:
        return {"foundation": 0, "intermediate": 1, "advanced": 2}[self.value]

    @classmethod
    def from_rank(cls, rank: int) -> "Difficulty":
        rank = max(0, min(2, rank))
        return [cls.FOUNDATION, cls.INTERMEDIATE, cls.ADVANCED][rank]

    def step(self, delta: int) -> "Difficulty":
        return Difficulty.from_rank(self.rank + delta)


class InterviewAction(str, Enum):
    PROBE_DEEPER = "PROBE_DEEPER"
    CLARIFY = "CLARIFY"
    CHALLENGE_ASSUMPTION = "CHALLENGE_ASSUMPTION"
    ASK_SCENARIO = "ASK_SCENARIO"
    SWITCH_TOPIC = "SWITCH_TOPIC"
    REVISIT_EARLIER_CLAIM = "REVISIT_EARLIER_CLAIM"
    FINISH = "FINISH"


class QuestionType(str, Enum):
    CONCEPTUAL = "conceptual"
    IMPLEMENTATION = "implementation"
    TRADE_OFF = "trade_off"
    DEBUGGING = "debugging"
    ARCHITECTURE = "architecture"
    SCENARIO = "scenario"
    REFLECTION = "reflection"


class Competency(str, Enum):
    CONCEPTUAL = "conceptual_understanding"
    IMPLEMENTATION = "implementation_ability"
    DEBUGGING = "debugging"
    ARCHITECTURE = "architecture"
    TRADE_OFF = "trade_off_reasoning"
    PRODUCTION = "production_awareness"
    COMMUNICATION = "technical_communication"


# --------------------------------------------------------------------------
# Candidate knowledge profile
# --------------------------------------------------------------------------

class CandidateTopic(BaseModel):
    day: int
    title: str
    curriculumType: str = ""
    tools: list[str] = Field(default_factory=list)
    objectives: list[str] = Field(default_factory=list)
    status: TopicStatus
    attempts: int | None = None


class CandidateKnowledgeProfile(BaseModel):
    candidateId: str
    name: str
    jobRole: str
    yearsExperience: int
    education: str
    roleArchetype: str

    topics: list[CandidateTopic] = Field(default_factory=list)

    strongDays: list[int] = Field(default_factory=list)
    completedDays: list[int] = Field(default_factory=list)
    probeDays: list[int] = Field(default_factory=list)
    failedDays: list[int] = Field(default_factory=list)
    skippedDays: list[int] = Field(default_factory=list)

    firstTryRatio: float = 0.0
    engagement: float = 0.0

    def topic_for_day(self, day: int) -> CandidateTopic | None:
        return next((t for t in self.topics if t.day == day), None)


# --------------------------------------------------------------------------
# Plan, transcript, evidence, memory
# --------------------------------------------------------------------------

class InterviewTarget(BaseModel):
    day: int
    topic: str
    targetDepth: Difficulty
    rationale: str = ""


class InterviewTurn(BaseModel):
    index: int
    role: str                      # "interviewer" | "candidate"
    content: str
    day: int | None = None
    questionType: QuestionType | None = None
    substantive: bool = False


class InterviewEvidence(BaseModel):
    turn: int
    day: int
    topic: str
    type: str                      # "strength" | "gap" | "misconception"
    evidence: str


class ClaimMemory(BaseModel):
    """Delayed memory: a technical claim worth returning to later."""

    claim: str
    sourceTurn: int
    day: int
    status: str = "needs_probe"    # needs_probe | revisited


class AnswerEvaluation(BaseModel):
    """Internal-only rubric. Never exposed to the candidate."""

    model_config = ConfigDict(extra="ignore")

    correctness: int = 3
    depth: int = 3
    clarity: int = 3
    practicalUnderstanding: int = 3

    strongSignals: list[str] = Field(default_factory=list)
    missingConcepts: list[str] = Field(default_factory=list)
    misconceptions: list[str] = Field(default_factory=list)
    claimsToProbe: list[str] = Field(default_factory=list)

    followUpRecommended: bool = True
    followUpReason: str = ""
    suggestedDifficulty: Difficulty = Difficulty.INTERMEDIATE
    suggestedAction: InterviewAction = InterviewAction.PROBE_DEEPER

    @property
    def mean_score(self) -> float:
        return (
            self.correctness
            + self.depth
            + self.clarity
            + self.practicalUnderstanding
        ) / 4.0


class GeneratedQuestion(BaseModel):
    model_config = ConfigDict(extra="ignore")

    question: str
    conceptKey: str = ""
    questionType: QuestionType = QuestionType.CONCEPTUAL


class InternalAssessment(BaseModel):
    """Running competency map. Values are means of 1-5 observations."""

    scores: dict[str, list[int]] = Field(default_factory=dict)

    def record(self, competency: Competency, value: int) -> None:
        self.scores.setdefault(competency.value, []).append(value)

    def mean(self, competency: Competency) -> float | None:
        values = self.scores.get(competency.value)
        if not values:
            return None
        return sum(values) / len(values)

    def summary(self) -> dict[str, float]:
        return {
            key: round(sum(vals) / len(vals), 2)
            for key, vals in self.scores.items()
            if vals
        }


class InterviewState(BaseModel):
    sessionId: str

    candidate: Candidate
    candidateProfile: CandidateKnowledgeProfile

    status: str = "active"          # active | completed

    transcript: list[InterviewTurn] = Field(default_factory=list)

    plan: list[InterviewTarget] = Field(default_factory=list)

    substantiveQuestionCount: int = 0
    coveredDays: list[int] = Field(default_factory=list)
    coveredTopics: list[str] = Field(default_factory=list)
    askedConcepts: list[str] = Field(default_factory=list)
    recentQuestionIntents: list[str] = Field(default_factory=list)

    currentDay: int | None = None
    currentTopic: str | None = None

    difficulty: Difficulty = Difficulty.INTERMEDIATE
    followUpDepth: int = 0

    evidence: list[InterviewEvidence] = Field(default_factory=list)
    claims: list[ClaimMemory] = Field(default_factory=list)
    demonstrated: list[str] = Field(default_factory=list)
    uncertain: list[str] = Field(default_factory=list)

    assessment: InternalAssessment = Field(default_factory=InternalAssessment)

    lastAction: InterviewAction | None = None
    lastQuestionType: QuestionType | None = None
    crossTopicAsked: bool = False
    revisitCount: int = 0
    openingReply: str = ""
    finalFeedback: dict | None = None

    startedAt: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    # -- helpers ---------------------------------------------------------

    @property
    def distinctDaysCovered(self) -> int:
        return len(set(self.coveredDays))

    def last_candidate_answer(self) -> str | None:
        for turn in reversed(self.transcript):
            if turn.role == "candidate":
                return turn.content
        return None

    def last_question(self) -> InterviewTurn | None:
        for turn in reversed(self.transcript):
            if turn.role == "interviewer" and turn.substantive:
                return turn
        return None
