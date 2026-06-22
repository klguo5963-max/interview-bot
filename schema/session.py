"""面试会话状态 — 用于 SSE 全流式编排"""
import asyncio
from typing import Optional

from pydantic import BaseModel, Field
from schema.question import QuestionItem
from schema.evaluation import QuestionEvaluation, InterviewEvaluation


class RoundRecord(BaseModel):
    """单轮问答记录（含多轮追问）"""
    question: QuestionItem
    answer: str = ""
    reference_answer: str = ""  # 本轮题目的参考答案（LLM 生成，前端可选查看）
    follow_ups: list[str] = []
    drill_answers: list[str] = []
    evaluation: Optional[QuestionEvaluation] = None


class InterviewSession:
    """面试会话，承载整个面试周期的状态

    所有 LLM 驱动的流程在 interview_flow() 中按序执行，
    遇到需要用户输入时，await _answer_event，由 POST /answer 触发。
    """

    def __init__(self, session_id: str = ""):
        self.session_id: str = session_id
        self.resume: str = ""
        self.jd: str = ""
        self.mode: str = "jd"
        self.category: str = ""
        self.stop_requested: bool = False
        self.num_questions: int = 5
        self.question_pool: list[QuestionItem] = []
        self.rounds: list[RoundRecord] = []
        self.current_index: int = -1
        self.final_report: Optional[InterviewEvaluation] = None

        # 等待用户回答的同步原语
        self._answer_event = asyncio.Event()
        self._pending_answer: str = ""

    def submit_answer(self, text: str):
        """由 POST /answer 调用，触发等待中的 SSE 流程"""
        self._pending_answer = text
        self._answer_event.set()

    async def wait_for_answer(self) -> str:
        """在 SSE 生成器中等待用户回答"""
        await self._answer_event.wait()
        self._answer_event.clear()
        text = self._pending_answer
        self._pending_answer = ""
        return text

    def to_dict(self) -> dict:
        """序列化为可 JSON 序列化的 dict（排除运行时异步原语）"""
        return {
            "session_id": self.session_id,
            "resume": self.resume,
            "jd": self.jd,
            "mode": self.mode,
            "category": self.category,
            "stop_requested": self.stop_requested,
            "num_questions": self.num_questions,
            "question_pool": [q.model_dump() for q in self.question_pool],
            "rounds": [r.model_dump() for r in self.rounds],
            "current_index": self.current_index,
            "final_report": self.final_report.model_dump() if self.final_report else None,
            "asked_qids": getattr(self, "_asked_qids", []),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "InterviewSession":
        """从 dict 恢复 InterviewSession（创建新的异步原语）"""
        session = cls(data.get("session_id", ""))
        session.resume = data.get("resume", "")
        session.jd = data.get("jd", "")
        session.mode = data.get("mode", "jd")
        session.category = data.get("category", "")
        session.stop_requested = data.get("stop_requested", False)
        session.num_questions = data.get("num_questions", 5)
        session.current_index = data.get("current_index", -1)
        # 恢复 question_pool
        for qd in data.get("question_pool", []):
            session.question_pool.append(QuestionItem(**qd))
        # 恢复 rounds
        for rd in data.get("rounds", []):
            # RoundRecord 的 evaluation 可能是 None 或 dict
            ev_data = rd.get("evaluation")
            if ev_data:
                rd["evaluation"] = QuestionEvaluation(**ev_data)
            session.rounds.append(RoundRecord(**rd))
        # 恢复 final_report
        fr_data = data.get("final_report")
        if fr_data:
            session.final_report = InterviewEvaluation(**fr_data)
        # 恢复 asked_qids（供 resume 流程用，持久化的 running session 中已有此字段）
        asked = data.get("asked_qids", [])
        if asked:
            session._asked_qids = list(asked)
        return session
