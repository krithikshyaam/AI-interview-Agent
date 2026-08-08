"""Session storage.

In-memory, keyed by the sessionId the caller supplies. We never generate a
replacement id. Long-term persistence is out of scope for the hackathon; the
interface is small enough that swapping in Redis is a single class.
"""

from __future__ import annotations

import threading

from ..models.interview import InterviewState


class SessionStore:
    def __init__(self) -> None:
        self._sessions: dict[str, InterviewState] = {}
        self._lock = threading.Lock()

    def get(self, session_id: str) -> InterviewState | None:
        with self._lock:
            return self._sessions.get(session_id)

    def put(self, state: InterviewState) -> None:
        with self._lock:
            self._sessions[state.sessionId] = state

    def exists(self, session_id: str) -> bool:
        with self._lock:
            return session_id in self._sessions

    def delete(self, session_id: str) -> None:
        with self._lock:
            self._sessions.pop(session_id, None)

    def clear(self) -> None:
        with self._lock:
            self._sessions.clear()

    def __len__(self) -> int:
        with self._lock:
            return len(self._sessions)


sessions = SessionStore()
