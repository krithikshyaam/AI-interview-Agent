"""Deterministic offline provider used by the test suite.

It reads the machine-readable markers the prompt builders emit
(`FOCUS: Day N | Title`, `CANDIDATE ANSWER:`) and produces plausible,
schema-valid output without any network call. This is what makes the full
simulated-interview integration test free and repeatable.
"""

from __future__ import annotations

import json
import re

from .provider import LLMError, LLMProvider, Message

FOCUS_RE = re.compile(r"FOCUS:\s*Day\s*(\d+)\s*\|\s*(.+)")
ANSWER_RE = re.compile(r"CANDIDATE ANSWER:\s*(.*?)(?:\n[A-Z_ ]{4,}:|\Z)", re.DOTALL)

_STRONG_MARKERS = (
    "because", "trade-off", "tradeoff", "latency", "metadata", "rerank",
    "evaluate", "timeout", "retry", "chunk", "precision", "recall", "index",
)


class MockProvider(LLMProvider):
    name = "mock"

    def _chat(
        self,
        messages: list[Message],
        *,
        temperature: float,
        max_tokens: int,
        json_mode: bool,
    ) -> str:
        blob = "\n".join(m.get("content", "") for m in messages)

        if not json_mode:
            return "Let's begin. Walk me through the system you built."

        if "AnswerEvaluation" in blob:
            return json.dumps(self._evaluation(blob))
        if "GeneratedQuestion" in blob:
            return json.dumps(self._question(blob))
        if "FeedbackDraft" in blob:
            return json.dumps(self._feedback(blob))
        raise LLMError("mock provider received an unrecognised schema")

    # -- helpers ---------------------------------------------------------

    @staticmethod
    def _focus(blob: str) -> tuple[int, str]:
        match = FOCUS_RE.search(blob)
        if match:
            return int(match.group(1)), match.group(2).strip()
        return 0, "the system you built"

    @staticmethod
    def _answer(blob: str) -> str:
        match = ANSWER_RE.search(blob)
        return (match.group(1) if match else "").strip()

    def _question(self, blob: str) -> dict:
        day, title = self._focus(blob)
        return {
            "question": (
                f"Staying with {title}: walk me through the specific engineering "
                "decision you made there, and what you would expect to break first "
                "under production load."
            ),
            "conceptKey": f"day{day}-probe",
            "questionType": "implementation",
        }

    def _evaluation(self, blob: str) -> dict:
        answer = self._answer(blob)
        words = len(answer.split())
        lowered = answer.lower()
        markers = sum(1 for m in _STRONG_MARKERS if m in lowered)

        if words < 8:
            score = 1
        elif words < 25:
            score = 2 + (1 if markers else 0)
        else:
            score = min(5, 3 + (1 if markers >= 2 else 0) + (1 if words > 60 else 0))

        return {
            "correctness": score,
            "depth": max(1, score - 1),
            "clarity": score,
            "practicalUnderstanding": max(1, score - 1),
            "strongSignals": [f"Described the mechanism in {words} words"] if score >= 3 else [],
            "missingConcepts": ["Did not discuss how quality would be measured"] if score < 5 else [],
            "misconceptions": [],
            "claimsToProbe": [answer[:120]] if "always" in lowered else [],
            "followUpRecommended": score < 4,
            "followUpReason": "mock evaluation",
            "suggestedDifficulty": (
                "advanced" if score >= 4 else "intermediate" if score >= 3 else "foundation"
            ),
            "suggestedAction": "PROBE_DEEPER" if score < 4 else "SWITCH_TOPIC",
        }

    def _feedback(self, _blob: str) -> dict:
        return {
            "summary": (
                "You showed practical familiarity with the systems you built during the "
                "cohort, with the clearest answers on implementation flow and weaker "
                "coverage of evaluation and production failure handling."
            ),
            "strengths": [
                "Explained the retrieval path from query to grounded answer.",
                "Connected component choices to concrete project requirements.",
            ],
            "gaps": [
                "Did not describe how retrieval quality would be measured separately from answer quality.",
                "Reliability answers omitted timeout, retry and fallback behaviour.",
            ],
            "next": [
                "Practise designing a retrieval evaluation set with labelled expected sources.",
                "Revisit failure handling for tool calls and external services.",
                "Rehearse explaining one architectural trade-off end to end.",
            ],
        }
