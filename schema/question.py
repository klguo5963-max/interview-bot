"""题目数据模型"""
from pydantic import BaseModel


class QuestionItem(BaseModel):
    question: str
    answer: str
    topic: str = ""


class QuestionList(BaseModel):
    questions: list[QuestionItem]
