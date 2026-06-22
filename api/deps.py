"""FastAPI 依赖注入"""
import uuid
from typing import Optional

from engine.interview_engine import InterviewEngine

_session_manager: "SessionManager | None" = None


class SessionManager:
    """管理 InterviewEngine 实例的生命周期"""

    def __init__(self):
        self._sessions: dict[str, InterviewEngine] = {}

    def create(self) -> str:
        session_id = str(uuid.uuid4())
        from api.app import _app_config, _app_llm
        self._sessions[session_id] = InterviewEngine(_app_config, _app_llm)
        return session_id

    def get(self, session_id: str) -> Optional[InterviewEngine]:
        return self._sessions.get(session_id)

    def delete(self, session_id: str) -> bool:
        if session_id in self._sessions:
            del self._sessions[session_id]
            return True
        return False

    def list_sessions(self) -> list[str]:
        return list(self._sessions.keys())


def get_session_manager() -> SessionManager:
    global _session_manager
    if _session_manager is None:
        _session_manager = SessionManager()
    return _session_manager
