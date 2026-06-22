"""追问判断数据模型"""
from pydantic import BaseModel


class FollowUpDecision(BaseModel):
    needs_follow_up: bool
    question: str = ""
